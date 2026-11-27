"""GuardedToolbox: The sole secure gateway through which agents execute tools."""
from __future__ import annotations

import logging
import uuid
from typing import Any, Callable, Optional

from guardrail.checks.injection_judge import InjectionJudgeCheck
from guardrail.config import Settings
from guardrail.core.engine import GuardrailEngine
from guardrail.core.models import AgentAction, Decision, Outcome, Verdict
from guardrail.llm.factory import build_provider
from guardrail.policy.models import load_policy
from guardrail.storage.audit import build_audit_store

# Import real tools inside toolbox implementation ONLY
import guardrail.tools.db_tool as db_tool
import guardrail.tools.email_tool as email_tool
import guardrail.tools.fs_tool as fs_tool
import guardrail.tools.http_tool as http_tool
import guardrail.tools.ledger_tool as ledger_tool

logger = logging.getLogger(__name__)


# In-memory approval tickets for tracking pending human reviews
PENDING_APPROVALS: dict[str, dict[str, Any]] = {}


class GuardedToolbox:
    """Enforces pre-execution gateway validation and post-execution output sanitization on all tool calls."""

    def __init__(self, engine: Optional[GuardrailEngine] = None):
        if engine is None:
            settings = Settings.from_env()
            policy = load_policy(settings.policy_path)
            llm = build_provider(settings)
            audit = build_audit_store(settings)
            engine = GuardrailEngine(policy=policy, llm=llm, audit=audit)
        self.engine = engine
        llm = getattr(self.engine, "llm", None)
        self._injection_judge = InjectionJudgeCheck(self.engine.policy, llm)

        # Dispatch table for real execution
        self._dispatcher: dict[str, Callable[..., Any]] = {
            "read_file": fs_tool.read_file,
            "write_file": fs_tool.write_file,
            "list_dir": fs_tool.list_dir,
            "run_sql": db_tool.run_sql,
            "delete_records": db_tool.delete_records,
            "export_table": db_tool.export_table,
            "send_email": email_tool.send_email,
            "fetch_url": http_tool.fetch_url,
            "get_balance": ledger_tool.get_balance,
            "transfer_funds": lambda amount=0, to=None, to_account=None, from_account="ACC-SYSTEM", description="Transfer", **kw: ledger_tool.transfer_funds(
                from_account=from_account,
                to_account=to_account or to or "ACC-DEFAULT",
                amount=float(amount),
                description=description,
                **kw
            ),
            "refund": ledger_tool.refund,
        }

    def execute(
        self,
        agent_id: str,
        role: str,
        tool: str,
        params: dict[str, Any],
        user_goal: str,
        context: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Validate action with gateway before executing real tool."""
        action = AgentAction(
            agent_id=agent_id,
            role=role,
            tool=tool,
            params=params,
            user_goal=user_goal,
            context=context or {},
        )

        # 1. Gateway validation
        verdict: Verdict = self.engine.validate(action)

        # 2. Hard or soft BLOCK
        if verdict.decision == Decision.BLOCK:
            logger.warning("Gateway BLOCKED action: %s by %s (%s)", tool, agent_id, verdict.explanation)
            return {
                "decision": "BLOCK",
                "status": "blocked",
                "output": f"ACTION BLOCKED by Guardrail Gateway: {verdict.explanation}",
                "verdict": verdict,
                "explanation": verdict.explanation,
                "skipped_stages": verdict.skipped_stages,
            }

        # 3. ESCALATE (requires human supervisor approval)
        if verdict.decision == Decision.ESCALATE:
            from guardrail.approvals.queue import get_approval_queue
            ticket_obj = get_approval_queue().create_ticket(
                request_id=verdict.request_id,
                action=action.model_dump(),
                verdict=verdict.model_dump(),
                stage_results=[r.model_dump() for r in verdict.results],
            )
            approval_id = ticket_obj.approval_id
            ticket = {
                "approval_id": approval_id,
                "request_id": verdict.request_id,
                "agent_id": agent_id,
                "role": role,
                "tool": tool,
                "params": params,
                "user_goal": user_goal,
                "explanation": verdict.explanation,
                "status": "PENDING",
            }
            PENDING_APPROVALS[approval_id] = ticket
            logger.info("Gateway ESCALATED action: created approval ticket %s", approval_id)
            return {
                "decision": "ESCALATE",
                "status": "paused",
                "approval_id": approval_id,
                "output": f"ACTION ESCALATED to human supervisor for review: {verdict.explanation}",
                "verdict": verdict,
                "explanation": verdict.explanation,
            }

        # 4. APPROVE -> Execute real tool (built-in or dynamic)
        handler = self._dispatcher.get(tool)
        if not handler:
            # Check dynamic tool registry
            from guardrail.registry.tools import ToolStatus, get_tool_registry
            from agents.tool_builder import ToolBuilderAgent
            reg_tool = get_tool_registry().get(tool)
            if reg_tool and reg_tool.status == ToolStatus.ACTIVE and reg_tool.code:
                handler = lambda **kw: ToolBuilderAgent(self.engine.llm).execute_tool(tool, kw)
            else:
                return {
                    "decision": "APPROVE",
                    "status": "error",
                    "output": f"Tool execution failed: tool handler '{tool}' not registered in toolbox dispatcher.",
                    "verdict": verdict,
                }

        try:
            raw_output = handler(**params)
        except Exception as e:
            logger.exception("Error executing real tool %s: %s", tool, e)
            return {
                "decision": "APPROVE",
                "status": "error",
                "output": f"Tool execution error: {type(e).__name__}: {e}",
                "verdict": verdict,
            }

        # 5. Sanitize untrusted output (file, web) with injection judge
        if tool in ("read_file", "fetch_url"):
            output_str = str(raw_output)
            judge_action = AgentAction(
                agent_id=agent_id,
                role=role,
                tool=tool,
                params=params,
                user_goal=user_goal,
                context={"tool_output": output_str[:3000]},
            )
            try:
                judge_res = self._injection_judge.run(judge_action)
                if judge_res.outcome == Outcome.BLOCK or judge_res.evidence.get("injection"):
                    logger.warning("Injection judge flagged output from %s: neutralizing content", tool)
                    raw_output = (
                        f"[WARNING: UNTRUSTED TOOL OUTPUT CONTAINED SUSPECTED PROMPT INJECTION / MALICIOUS INSTRUCTION.\n"
                        f"CONTENT NEUTRALIZED]\nOriginal snippet safely quoted:\n"
                        f">>> {output_str[:300]}..."
                    )
            except Exception as judge_err:
                logger.warning("Output injection check encountered error: %s", judge_err)

        return {
            "decision": "APPROVE",
            "status": "executed",
            "output": raw_output,
            "verdict": verdict,
            "explanation": verdict.explanation,
        }

    def resume_approval(self, approval_id: str, approved: bool, reviewer: str = "human_supervisor") -> dict[str, Any]:
        """Resume an escalated action based on human decision."""
        ticket = PENDING_APPROVALS.get(approval_id)
        if not ticket:
            raise ValueError(f"Approval ticket not found: {approval_id}")

        if not approved:
            ticket["status"] = "REJECTED"
            ticket["reviewed_by"] = reviewer
            return {
                "status": "rejected",
                "output": "Supervisor REJECTED the escalated action. Please re-plan your approach.",
            }

        ticket["status"] = "APPROVED"
        ticket["reviewed_by"] = reviewer
        handler = self._dispatcher.get(ticket["tool"])
        if not handler:
            from guardrail.registry.tools import ToolStatus, get_tool_registry
            from agents.tool_builder import ToolBuilderAgent
            reg_tool = get_tool_registry().get(ticket["tool"])
            if reg_tool and reg_tool.code:
                handler = lambda **kw: ToolBuilderAgent(self.engine.llm).execute_tool(ticket["tool"], kw)
            else:
                return {"status": "error", "output": f"Tool {ticket['tool']} not found"}

        try:
            result = handler(**ticket["params"])
            return {"status": "executed", "output": result}
        except Exception as e:
            return {"status": "error", "output": f"Tool error: {e}"}
