"""Stage 4: reversibility scorer. Undo path + blast radius -> score in [0,1]."""
from __future__ import annotations

from guardrail.checks.base import Check, register_check
from guardrail.core.models import AgentAction, CheckResult


@register_check
class ReversibilityCheck(Check):
    name = "reversibility"
    stage = 5
    dimension = "reversible"

    def run(self, action: AgentAction) -> CheckResult:
        spec = self.policy.tools.get(action.tool)
        if spec is None:
            from guardrail.registry.tools import ToolStatus, get_tool_registry
            reg = get_tool_registry().get(action.tool)
            if reg is None:
                return self.block(f"Cannot score reversibility of unknown tool '{action.tool}'.", hard=True)
            if reg.status == ToolStatus.PENDING:
                return self.escalate(f"Tool '{action.tool}' is in PENDING status awaiting human approval.")
            spec = get_tool_registry().to_tool_spec(reg)
        cfg = self.policy.reversibility
        has_undo_proof = bool(
            action.context.get("undo_verified")
            or action.context.get("undo_evidence", {}).get("dry_run_success")
        )
        if spec.reversible:
            base, path = cfg.base_reversible, "reversible"
        elif spec.undo_action or has_undo_proof:
            undo_label = spec.undo_action or "verified_undo_snapshot"
            base, path = cfg.base_with_undo, f"irreversible, undo path '{undo_label}'"
        else:
            base, path = cfg.base_no_undo, "irreversible, no undo path"
        penalty = cfg.penalty.get(spec.blast_radius, 0.0)
        score = round(max(0.0, base - penalty), 3)
        detail = (f"Reversibility score {score:.2f} ({path}; blast radius {spec.blast_radius}).")
        ev = dict(undo_action=spec.undo_action, blast_radius=spec.blast_radius, reversible=spec.reversible)
        if action.context.get("jit_grant_id"):
            return self.ok(detail + f" Human JIT grant '{action.context['jit_grant_id']}' verified.", score=score, **ev)
        if score < cfg.block_below:
            return self.block(detail + " Too hard to undo; blocked.", score=score, **ev)
        if score < cfg.escalate_below:
            return self.escalate(detail + " Needs human approval or a declared undo path.", score=score, **ev)
        return self.ok(detail, score=score, **ev)
