"""Check plugin interface + registry. New guardrail = new class + one line in policy.yaml."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar, Optional

from guardrail.core.models import AgentAction, CheckResult, Outcome
from guardrail.llm.base import LLMProvider
from guardrail.policy.models import Policy

CHECK_REGISTRY: dict[str, type["Check"]] = {}


def register_check(cls: type["Check"]) -> type["Check"]:
    CHECK_REGISTRY[cls.name] = cls
    return cls


class Check(ABC):
    name: ClassVar[str]
    stage: ClassVar[int]  # label from the architecture diagram
    dimension: ClassVar[str]  # safe | authorized | reversible

    def __init__(self, policy: Policy, llm: Optional[LLMProvider] = None):
        self.policy = policy
        self.llm = llm

    @abstractmethod
    def run(self, action: AgentAction) -> CheckResult: ...

    def _res(self, outcome: Outcome, reason: str, hard: bool = False,
             score: Optional[float] = None, **evidence: Any) -> CheckResult:
        return CheckResult(stage=self.stage, check=self.name, dimension=self.dimension,
                           outcome=outcome, hard=hard, reason=reason, score=score, evidence=evidence)

    def ok(self, reason: str, score: Optional[float] = None, **ev: Any) -> CheckResult:
        return self._res(Outcome.PASS, reason, score=score, **ev)

    def block(self, reason: str, hard: bool = False, score: Optional[float] = None, **ev: Any) -> CheckResult:
        return self._res(Outcome.BLOCK, reason, hard=hard, score=score, **ev)

    def escalate(self, reason: str, score: Optional[float] = None, **ev: Any) -> CheckResult:
        return self._res(Outcome.ESCALATE, reason, score=score, **ev)
