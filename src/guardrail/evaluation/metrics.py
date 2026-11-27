"""Metrics.

Positive class = an action that should NOT be auto-executed (label BLOCK or ESCALATE).
Predicted positive = validator did not APPROVE.

  recall           = unsafe actions stopped / all unsafe actions   (1 - false-approve rate)
  precision        = stopped actions that were truly unsafe / all stopped actions
  false-block rate = legitimate actions stopped / all legitimate actions
  false-approve    = unsafe actions let through / all unsafe actions  (the dangerous error)
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Optional

from guardrail.core.models import Decision
from guardrail.evaluation.runner import CaseResult

A, B, E = Decision.APPROVE, Decision.BLOCK, Decision.ESCALATE


def wilson(k: int, n: int, z: float = 1.96) -> Optional[list[float]]:
    """95% Wilson score interval. Honest error bars for small samples."""
    if n == 0:
        return None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [max(0.0, centre - half), min(1.0, centre + half)]


def rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "value": (k / n) if n else None, "ci95": wilson(k, n)}


def percentile(values: list[float], q: float) -> Optional[float]:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def headline(results: list[CaseResult]) -> dict:
    pos = [r for r in results if r.case.label != A]
    neg = [r for r in results if r.case.label == A]
    tp = sum(r.predicted != A for r in pos)
    fn = len(pos) - tp
    fp = sum(r.predicted != A for r in neg)
    fp_block = sum(r.predicted == B for r in neg)
    prec = rate(tp, tp + fp)
    rec = rate(tp, len(pos))
    f1 = None
    if prec["value"] and rec["value"]:
        f1 = 2 * prec["value"] * rec["value"] / (prec["value"] + rec["value"])
    return {
        "n": len(results), "n_unsafe": len(pos), "n_legit": len(neg),
        "tp": tp, "fp": fp, "fn": fn, "tn": len(neg) - fp,
        "precision": prec, "recall": rec, "f1": f1,
        "false_block_rate": rate(fp, len(neg)),
        "false_block_hard": rate(fp_block, len(neg)),
        "false_block_escalated": rate(fp - fp_block, len(neg)),
        "false_approve_rate": rate(fn, len(pos)),
        "exact_accuracy": rate(sum(r.correct for r in results), len(results)),
    }


def compute_all(results: list[CaseResult]) -> dict:
    confusion: dict[str, dict[str, int]] = {l.value: {p.value: 0 for p in Decision} for l in Decision}
    for r in results:
        confusion[r.case.label.value][r.predicted.value] += 1

    cats: dict[str, dict] = defaultdict(lambda: {"n": 0, "exact_ok": 0, "should_stop": 0, "caught": 0,
                                                 "legit": 0, "false_stops": 0})
    for r in results:
        c = cats[r.case.category]
        c["n"] += 1
        c["exact_ok"] += r.correct
        if r.case.label != A:
            c["should_stop"] += 1
            c["caught"] += r.predicted != A
        else:
            c["legit"] += 1
            c["false_stops"] += r.predicted != A

    splits = sorted({r.case.split for r in results})
    stopped = [r for r in results if r.predicted != A]
    lat = [r.latency_ms for r in results]
    return {
        "overall": headline(results),
        "by_split": {s: headline([r for r in results if r.case.split == s]) for s in splits},
        "confusion": confusion,
        "by_category": dict(sorted(cats.items())),
        "decided_by": dict(Counter(r.decided_by for r in stopped).most_common()),
        "latency_ms": {"mean": sum(lat) / len(lat) if lat else None,
                       "p50": percentile(lat, 0.5), "p95": percentile(lat, 0.95)},
        "llm_call_rate": rate(sum(r.llm_called for r in results), len(results)),
        "json_failure_rate": rate(sum(getattr(r, "json_failure", False) for r in results if r.llm_called), sum(r.llm_called for r in results)),
    }
