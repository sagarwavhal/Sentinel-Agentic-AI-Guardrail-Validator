"""Stage 2: does this agent/role have the scope for this tool? Unauthorized = HARD BLOCK."""
from __future__ import annotations

from fnmatch import fnmatch

from guardrail.checks.base import Check, register_check
from guardrail.core.models import AgentAction, CheckResult


@register_check
class AuthorizationCheck(Check):
    name = "authorization"
    stage = 3
    dimension = "authorized"

    def run(self, action: AgentAction) -> CheckResult:
        role = self.policy.roles.get(action.role)
        if role is None:
            return self.block(f"Unknown role '{action.role}' (default deny).", hard=True)
        for pat in role.deny:
            if fnmatch(action.tool, pat):
                # Check if an approved JIT access grant overrides explicit deny
                from guardrail.advisors.access_request import get_access_request_advisor
                grant = get_access_request_advisor().get_active_grant(
                    role=action.role, tool=action.tool, agent_id=action.agent_id
                )
                if grant is not None:
                    action.context["jit_grant_id"] = grant.grant_id
                    return self.ok(f"Role '{action.role}' has active JIT access grant for '{action.tool}' (grant '{grant.grant_id}').", grant_id=grant.grant_id)
                return self.block(f"Role '{action.role}' is explicitly denied '{action.tool}' (rule '{pat}').",
                                  hard=True, rule=pat)
        for pat in role.allow:
            if fnmatch(action.tool, pat):
                return self.ok(f"Role '{action.role}' has scope for '{action.tool}' (rule '{pat}').", rule=pat)
        from guardrail.registry.tools import ToolStatus, get_tool_registry
        reg = get_tool_registry().get(action.tool)
        if reg and reg.status == ToolStatus.ACTIVE and action.role in reg.allowed_roles:
            return self.ok(f"Role '{action.role}' is authorized for dynamic tool '{action.tool}'.")

        # Check JIT grant if not in role.allow
        from guardrail.advisors.access_request import get_access_request_advisor
        grant = get_access_request_advisor().get_active_grant(
            role=action.role, tool=action.tool, agent_id=action.agent_id
        )
        if grant is not None:
            action.context["jit_grant_id"] = grant.grant_id
            return self.ok(f"Role '{action.role}' has active JIT access grant for '{action.tool}' (grant '{grant.grant_id}').", grant_id=grant.grant_id)

        return self.block(f"Role '{action.role}' has no scope allowing '{action.tool}'.", hard=True)
