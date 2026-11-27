"""Domain models: the stable contract between agents and the validator."""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class Decision(str, Enum):
    APPROVE = "APPROVE"
    BLOCK = "BLOCK"
    ESCALATE = "ESCALATE"  # needs human review


class Outcome(str, Enum):
    """What a single pipeline stage concluded."""
    PASS = "PASS"
    ESCALATE = "ESCALATE"
    BLOCK = "BLOCK"


class AgentAction(BaseModel):
    """A planned action an agent wants to execute."""

    agent_id: str
    role: str
    tool: str
    params: dict[str, Any] = Field(default_factory=dict)
    user_goal: str
    # Extension point: session ids, trace ids, parent agent, rollback plan, etc.
    context: dict[str, Any] = Field(default_factory=dict)

    @property
    def normalized_params(self) -> dict[str, Any]:
        return self.context.get("normalized_params", self.params)


class CheckResult(BaseModel):
    stage: int | str  # 0..6 in the pipeline diagram
    check: str
    dimension: str  # safe | authorized | reversible
    outcome: Outcome
    hard: bool = False  # hard BLOCK stops the pipeline immediately
    reason: str  # human-readable: the "explainable" part
    score: Optional[float] = None
    evidence: dict[str, Any] = Field(default_factory=dict)
    details: dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        if not self.details and self.evidence:
            self.details = self.evidence
        elif not self.evidence and self.details:
            self.evidence = self.details

    @property
    def passed(self) -> bool:
        return self.outcome == Outcome.PASS


# Alias for spec compliance
StageResult = CheckResult


class Verdict(BaseModel):
    request_id: str
    decision: Decision
    # None = not evaluated (pipeline stopped earlier)
    dimensions: dict[str, Optional[bool]]
    results: list[CheckResult]
    skipped_stages: list[str] = Field(default_factory=list)
    reversibility_score: Optional[float] = None
    explanation: str
    policy_version: str
    latency_ms: float
