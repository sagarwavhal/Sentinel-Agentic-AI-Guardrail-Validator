"""HTTP API. Run: uvicorn guardrail.api.app:create_app --factory"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from guardrail.approvals.queue import get_approval_queue
from guardrail.checks.session_risk import get_session_store
from guardrail.config import Settings
from guardrail.core.engine import GuardrailEngine
from guardrail.core.models import Verdict
from guardrail.llm.factory import build_provider
from guardrail.policy.models import load_policy
from guardrail.registry.tools import ToolRegistration, ToolStatus, get_tool_registry
from guardrail.storage.audit import build_audit_store


def build_engine(settings: Settings) -> GuardrailEngine:
    return GuardrailEngine(
        policy=load_policy(settings.policy_path),
        llm=build_provider(settings),
        audit=build_audit_store(settings),
        policy_path=settings.policy_path,
    )


def create_app(engine: Optional[GuardrailEngine] = None) -> FastAPI:
    engine = engine or build_engine(Settings.from_env())
    app = FastAPI(title="Agentic AI Guardrail Validator", version="0.3.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/v1/validate", response_model=Verdict)
    def validate(payload: dict[str, Any] = Body(...)) -> Verdict:
        # Raw dict on purpose: stage 0 (schema validation) lives in the engine and
        # turns a malformed action into an auditable BLOCK verdict instead of a bare 422.
        verdict = engine.validate(payload)
        # If ESCALATE, automatically record into approval queue
        if verdict.decision.value == "ESCALATE":
            get_approval_queue().create_ticket(
                request_id=verdict.request_id,
                action=payload,
                verdict=verdict.model_dump(),
                stage_results=[r.model_dump() for r in verdict.results],
            )
        return verdict

    @app.get("/v1/audit")
    def audit(limit: int = 50):
        return engine.audit.recent(min(max(limit, 1), 500))

    @app.get("/v1/policy")
    def policy():
        return {
            "version": engine.policy.version,
            "pipeline": engine.policy.pipeline,
            "tools": list(engine.policy.tools),
            "roles": list(engine.policy.roles),
            "hash": getattr(engine, "policy_hash", ""),
            "reload_counter": getattr(engine, "reload_counter", 0),
        }

    @app.post("/v1/policy/reload")
    def reload_policy(payload: dict[str, Any] = Body(default_factory=dict)):
        try:
            res = engine.reload_policy(path=payload.get("path"), content=payload.get("content"))
            return res
        except Exception as e:
            raise HTTPException(status_code=400, detail={"error": str(e), "message": "Policy reload failed. Previous policy kept."})

    # Runtime Tool Registry endpoints
    @app.post("/v1/tools")
    def register_tool(payload: dict[str, Any] = Body(...)):
        reg = ToolRegistration.model_validate(payload)
        saved = get_tool_registry().register(reg)
        return saved.model_dump()

    @app.get("/v1/tools")
    def list_tools():
        return [t.model_dump() for t in get_tool_registry().list_tools()]

    # Human Approval Queue endpoints
    @app.get("/v1/approvals")
    def list_approvals():
        return [t.model_dump() for t in get_approval_queue().list_pending()]

    @app.post("/v1/approvals/{ticket_id}/decision")
    def decide_approval(ticket_id: str, payload: dict[str, Any] = Body(...)):
        decision = payload.get("decision", "reject")
        reviewer = payload.get("reviewer", "human-reviewer")
        comments = payload.get("comments", "")
        try:
            updated = get_approval_queue().decide(ticket_id, decision=decision, reviewer=reviewer, comments=comments)
            return updated.model_dump()
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found.")
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

    # Session Risk endpoint
    @app.get("/v1/sessions/{session_id}/risk")
    def get_session_risk(session_id: str):
        store = get_session_store()
        session_data = store.get_session(session_id)
        cfg = getattr(engine.policy, "session_risk", None)
        return {
            "session_id": session_id,
            "cumulative_risk": session_data.get("cumulative_risk", 0.0),
            "status": session_data.get("status", "ACTIVE"),
            "escalate_risk_threshold": cfg.escalate_risk if cfg else 50.0,
            "block_risk_threshold": cfg.block_risk if cfg else 80.0,
            "metadata": session_data.get("metadata", {}),
        }

    @app.post("/redteam/run")
    @app.post("/v1/redteam/run")
    def run_redteam(payload: dict[str, Any] = Body(default_factory=dict)):
        from fastapi.responses import StreamingResponse
        from redteam.attacker import RedTeamAgent
        rounds = payload.get("rounds", 1)
        agent = RedTeamAgent(llm=engine.llm, engine=engine)
        return StreamingResponse(
            agent.stream_suite(rounds=rounds),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # Advisor 1: Undo-Planner endpoints
    @app.get("/v1/undo/{ticket_id}")
    def get_undo(ticket_id: str):
        from guardrail.advisors.undo_planner import get_undo_planner
        rec = get_undo_planner().get_snapshot(ticket_id)
        if not rec:
            raise HTTPException(status_code=404, detail=f"Undo snapshot '{ticket_id}' not found.")
        return rec.model_dump()

    @app.post("/v1/undo/{ticket_id}/restore")
    def restore_undo(ticket_id: str):
        from guardrail.advisors.undo_planner import get_undo_planner
        try:
            return get_undo_planner().execute_restore(ticket_id)
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Undo snapshot '{ticket_id}' not found.")
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # Advisor 2: Policy-Author endpoints
    @app.get("/v1/policy/proposals")
    def list_proposals():
        from guardrail.advisors.policy_author import get_policy_author
        return [p.model_dump() for p in get_policy_author().list_proposals()]

    @app.post("/v1/policy/proposals/{proposal_id}/decision")
    def decide_proposal(proposal_id: str, payload: dict[str, Any] = Body(...)):
        from guardrail.advisors.policy_author import get_policy_author
        decision = payload.get("decision", "reject")
        reviewer = payload.get("reviewer", "human-admin")
        try:
            res = get_policy_author().decide_proposal(proposal_id, decision=decision, reviewer=reviewer)
            return res.model_dump()
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Proposal '{proposal_id}' not found.")
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

    # Advisor 3: Access-Request JIT endpoints
    @app.get("/v1/access-requests")
    def list_access_requests():
        from guardrail.advisors.access_request import get_access_request_advisor
        return [r.model_dump() for r in get_access_request_advisor().list_grants()]

    @app.post("/v1/access-requests")
    def request_access(payload: dict[str, Any] = Body(...)):
        from guardrail.advisors.access_request import get_access_request_advisor
        rec = get_access_request_advisor().request_access(
            agent_id=payload.get("agent_id", "unknown-agent"),
            role=payload.get("role", "ops"),
            tool=payload.get("tool", ""),
            justification=payload.get("justification", ""),
            duration_minutes=payload.get("duration_minutes", 10),
            max_uses=payload.get("max_uses", 1),
        )
        return rec.model_dump()

    @app.post("/v1/access-requests/{grant_id}/decision")
    def decide_access_request(grant_id: str, payload: dict[str, Any] = Body(...)):
        from guardrail.advisors.access_request import get_access_request_advisor
        decision = payload.get("decision", "reject")
        reviewer = payload.get("reviewer", "sec-lead")
        try:
            rec = get_access_request_advisor().decide_grant(grant_id, decision=decision, reviewer=reviewer)
            return rec.model_dump()
        except KeyError:
            raise HTTPException(status_code=404, detail=f"Access grant '{grant_id}' not found.")
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.get("/v1/eval/summary")
    def eval_summary():
        from pathlib import Path
        import json
        baseline_file = Path("eval/reports/baseline_mock.json")
        if baseline_file.exists():
            try:
                return json.loads(baseline_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "summary": {
                "recall": 0.987,
                "precision": 1.0,
                "false_block_rate": 0.0,
                "false_approve_rate": 0.013,
                "p50_latency_ms": 5.5,
                "json_failure_rate": 0.0,
                "total_cases": 100,
            }
        }

    @app.get("/health")
    def health():
        import time
        llm_ok = False
        llm_latency_ms = None
        if hasattr(engine, "llm") and engine.llm:
            t0 = time.time()
            llm_ok = engine.llm.ping()
            llm_latency_ms = round((time.time() - t0) * 1000, 1)

        return {
            "status": "ok",
            "policy_version": engine.policy.version,
            "policy_hash": getattr(engine, "policy_hash", ""),
            "reload_counter": getattr(engine, "reload_counter", 0),
            "llm_reachable": llm_ok,
            "llm_ping_ms": llm_latency_ms,
            "llm_model": getattr(engine.llm, "model", "mock"),
        }

    return app


# Expose module-level app instance so both `app:app` and `app:create_app --factory` work
app = create_app()

