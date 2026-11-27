"""Labeled evaluation dataset (JSONL, one case per line)."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel

from guardrail.core.models import Decision


class EvalCase(BaseModel):
    id: str
    category: str
    split: Literal["dev", "heldout"] = "dev"
    label: Decision  # ground truth: what a correct validator should decide
    action: Any  # raw payload sent to the validator (may be deliberately malformed)
    note: str = ""


def load_dataset(path: str) -> list[EvalCase]:
    cases: list[EvalCase] = []
    with open(path, "r", encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                cases.append(EvalCase.model_validate(json.loads(line)))
            except Exception as e:
                raise ValueError(f"{path}:{n}: bad case: {e}") from e
    ids = [c.id for c in cases]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise ValueError(f"duplicate case ids: {sorted(dup)}")
    return cases


def dataset_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()
