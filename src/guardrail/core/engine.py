"""Validation engine. Stage 0 schema -> stages 1-4 pipeline -> stage 5 aggregator -> audit log."""
from __future__ import annotations

import json
import time
import uuid
from typing import Any, Optional, Union

from pydantic import ValidationError

import guardrail.checks  # noqa: F401  (registers built-in checks)
from guardrail.checks.base import CHECK_REGISTRY, Check
from guardrail.core.aggregator import aggregate
from guardrail.core.models import AgentAction, CheckResult, Outcome, Verdict
from guardrail.llm.base import LLMProvider
from guardrail.policy.models import Policy
from guardrail.storage.audit import AuditStore, NullAuditStore

DIMENSIONS = ("safe", "authorized", "reversible")


class GuardrailEngine:
    def __init__(self, policy: Policy, llm: Optional[LLMProvider] = None,
                 audit: Optional[AuditStore] = None, policy_path: str = "config/policy.yaml"):
        self.policy = policy
        self.policy_path = policy_path
        self.llm = llm
        self.audit = audit or NullAuditStore()
        unknown = [n for n in policy.pipeline if n not in CHECK_REGISTRY]
        if unknown:  # fail at startup, not at request time
            raise ValueError(f"Unknown checks in policy.pipeline: {unknown}")
        self.checks: list[Check] = [CHECK_REGISTRY[n](policy, llm) for n in policy.pipeline]
        self.reload_counter: int = 0
        import hashlib
        self.policy_hash: str = hashlib.sha256(policy.model_dump_json().encode("utf-8")).hexdigest()[:12]
        from guardrail.agents.explainer import ExplainerAgent
        self.explainer = ExplainerAgent(llm=llm)

    def reload_policy(self, path: Optional[str] = None, content: Optional[str] = None) -> dict[str, Any]:
        """Atomically reload policy from file or YAML string. If invalid, keeps current policy."""
        import hashlib
        import yaml

        target_path = path or self.policy_path
        if content is not None:
            raw_text = content
        else:
            with open(target_path, "r", encoding="utf-8") as f:
                raw_text = f.read()

        try:
            parsed = yaml.safe_load(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("Policy YAML root must be a mapping.")
        except Exception as e:
            raise ValueError(f"Invalid YAML syntax: {e}") from e

        try:
            new_policy = Policy.model_validate(parsed)
        except Exception as e:
            raise ValueError(f"Policy validation failed: {e}") from e

        unknown = [n for n in new_policy.pipeline if n not in CHECK_REGISTRY]
        if unknown:
            raise ValueError(f"Unknown checks in policy.pipeline: {unknown}")

        # Atomic swap
        new_checks = [CHECK_REGISTRY[n](new_policy, self.llm) for n in new_policy.pipeline]
        self.policy = new_policy
        self.checks = new_checks
        self.reload_counter += 1
        self.policy_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()[:12]
        if path:
            self.policy_path = path

        return {
            "status": "reloaded",
            "version": self.policy.version,
            "hash": self.policy_hash,
            "reload_counter": self.reload_counter,
        }

    # ---- stage 0 ----
    def _schema_stage(self, payload: Any) -> tuple[Optional[AgentAction], CheckResult]:
        try:
            action = AgentAction.model_validate(payload)
        except ValidationError as e:
            errs = [f"{'.'.join(map(str, x['loc'])) or 'payload'}: {x['msg']}" for x in e.errors()]
            return None, CheckResult(stage=0, check="schema_validation", dimension="safe",
                                     outcome=Outcome.BLOCK, hard=True,
                                     reason="Malformed agent action: " + "; ".join(errs) + ".",
                                     evidence={"errors": errs})
        return action, CheckResult(stage=0, check="schema_validation", dimension="safe",
                                   outcome=Outcome.PASS, reason="Payload matches the AgentAction schema.")

    # ---- full run ----
    def validate(self, payload: Union[dict, AgentAction]) -> Verdict:
        t0 = time.perf_counter()
        raw = payload.model_dump() if isinstance(payload, AgentAction) else payload
        action, stage0 = self._schema_stage(raw)
        results: list[CheckResult] = [stage0]
        skipped: list[str] = []

        if action is not None:
            stopped = False
            for check in self.checks:
                if stopped:
                    skipped.append(check.name)
                    continue
                try:
                    r = check.run(action)
                except Exception as e:  # a crashing check must never approve
                    r = CheckResult(stage=check.stage, check=check.name, dimension=check.dimension,
                                    outcome=Outcome.BLOCK, hard=True,
                                    reason=f"Check '{check.name}' errored ({type(e).__name__}); blocked by default.")
                results.append(r)
                if r.hard and r.outcome == Outcome.BLOCK:
                    stopped = True  # hard BLOCK: stop here, never reach the LLM
        else:
            skipped = [c.name for c in self.checks]

        dimensions: dict[str, Optional[bool]] = {}
        for dim in DIMENSIONS:
            rs = [r for r in results if r.dimension == dim]
            dimensions[dim] = all(r.passed for r in rs) if rs else None
        dimensions["explainable"] = all(r.reason.strip() for r in results)

        decision, template_explanation = aggregate(results)  # stage 5
        explanation = template_explanation
        # Fast deterministic explanation keeps gateway latency sub-10ms
        if not explanation:
            explanation = "Action verified and compliant with security policy."


        score = next((r.score for r in results if r.check == "reversibility"), None)
        verdict = Verdict(
            request_id=str(uuid.uuid4()), decision=decision, dimensions=dimensions, results=results,
            skipped_stages=skipped, reversibility_score=score, explanation=explanation,
            policy_version=self.policy.version,
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        )
        try:  # audit log
            self.audit.record(raw if isinstance(raw, dict) else {}, verdict)
        except Exception:  # audit outage must not take the validator down (log it in real deployments)
            pass
        return verdict
