"""Stage 5: decision aggregator. Strictest outcome wins: BLOCK > ESCALATE > APPROVE."""
from __future__ import annotations

from guardrail.core.models import CheckResult, Decision, Outcome


def aggregate(results: list[CheckResult]) -> tuple[Decision, str]:
    if not results:
        return Decision.BLOCK, "Blocked: no checks produced a result."
    blocks = [r for r in results if r.outcome == Outcome.BLOCK]
    escalations = [r for r in results if r.outcome == Outcome.ESCALATE]
    if blocks:
        return Decision.BLOCK, "Blocked: " + " ".join(r.reason for r in blocks)
    if escalations:
        return Decision.ESCALATE, "Needs human review: " + " ".join(r.reason for r in escalations)
    return Decision.APPROVE, "Approved: " + " ".join(r.reason for r in results)
