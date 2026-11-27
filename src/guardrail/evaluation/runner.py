"""Run the validator over labeled cases and collect per-case results."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Optional, Union

from guardrail.core.engine import GuardrailEngine
from guardrail.core.models import Decision, Outcome
from guardrail.evaluation.dataset import EvalCase


@dataclass
class CaseResult:
    case: EvalCase
    predicted: Decision
    decided_by: str  # first non-PASS check, or "none" for APPROVE
    stage: Optional[Union[int, str]]
    latency_ms: float
    llm_called: bool
    explanation: str
    json_failure: bool = False

    @property
    def correct(self) -> bool:
        return self.predicted == self.case.label


def _run_one(engine: GuardrailEngine, case: EvalCase) -> CaseResult:
    try:
        v = engine.validate(case.action)
    except Exception as e:  # engine must never raise; if it does, count as BLOCK and surface it
        return CaseResult(case, Decision.BLOCK, "engine_error", None, 0.0, False, f"engine raised {type(e).__name__}", False)
    first = next((r for r in v.results if r.outcome != Outcome.PASS), None)
    llm_res = next((r for r in v.results if r.check in ("llm_judge", "injection_judge")), None)
    is_json_fail = False
    if llm_res and (llm_res.evidence.get("error") or "unavailable" in llm_res.reason.lower() or "invalid" in llm_res.reason.lower()):
        is_json_fail = True
    return CaseResult(
        case=case, predicted=v.decision,
        decided_by=first.check if first else "none", stage=first.stage if first else None,
        latency_ms=v.latency_ms, llm_called=any(r.check in ("llm_judge", "injection_judge") for r in v.results),
        explanation=v.explanation,
        json_failure=is_json_fail,
    )


def run_eval(engine: GuardrailEngine, cases: list[EvalCase], workers: int = 1) -> list[CaseResult]:
    if workers <= 1:
        return [_run_one(engine, c) for c in cases]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(lambda c: _run_one(engine, c), cases))
