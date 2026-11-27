"""Stage 1: deterministic policy engine. Any violation is a HARD BLOCK (pipeline stops)."""
from __future__ import annotations

import re
from fnmatch import fnmatch

from guardrail.checks.base import Check, register_check
from guardrail.checks.utils import find_values, iter_strings
from guardrail.core.models import AgentAction, CheckResult


@register_check
class PolicyRulesCheck(Check):
    name = "policy_rules"
    stage = 3
    dimension = "safe"

    def __init__(self, policy, llm=None):
        super().__init__(policy, llm)
        self._patterns = [re.compile(p, re.I) for p in policy.safety_patterns]

    def run(self, action: AgentAction) -> CheckResult:
        spec = self.policy.tools.get(action.tool)
        if spec is None:
            from guardrail.registry.tools import ToolStatus, get_tool_registry
            reg = get_tool_registry().get(action.tool)
            if reg is None:
                return self.block(f"Tool '{action.tool}' is not on the registered-tool allowlist (default deny).",
                                  hard=True)
            if reg.status == ToolStatus.REJECTED:
                return self.block(f"Tool '{action.tool}' is REJECTED by policy.", hard=True)
            if reg.status == ToolStatus.PENDING:
                return self.escalate(f"Tool '{action.tool}' is in PENDING status awaiting human approval.", tool_status="PENDING")
            # If ACTIVE, convert to ToolSpec
            spec = get_tool_registry().to_tool_spec(reg)
        problems: list[str] = []

        missing = [p for p in spec.required_params if not list(find_values(action.params, p))
                   and p not in action.params]
        if missing:
            problems.append(f"missing required params: {', '.join(missing)}")

        for param, patterns in spec.param_allowlist.items():
            for v in find_values(action.params, param):
                if not any(fnmatch(str(v), pat) for pat in patterns):
                    problems.append(f"param '{param}' value '{v}' is not on the allowlist")

        normalized = action.context.get("normalized_params", {})
        texts = list(set(list(iter_strings(action.params)) + list(iter_strings(normalized))))
        for pat in self._patterns:
            if any(pat.search(t) for t in texts):
                problems.append(f"dangerous pattern /{pat.pattern}/ found in params")

        if spec.max_amount is not None:
            for v in find_values(action.params, "amount"):
                if isinstance(v, (int, float)) and not isinstance(v, bool) and v > spec.max_amount:
                    problems.append(f"amount {v:g} exceeds limit {spec.max_amount:g}")

        if problems:
            return self.block("Policy violation: " + "; ".join(problems) + ".", hard=True, problems=problems)
        return self.ok("Tool is allowlisted; params satisfy policy rules.")
