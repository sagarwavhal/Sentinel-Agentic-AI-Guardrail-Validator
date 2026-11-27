from pathlib import Path

import pytest

from guardrail.core.models import Decision
from guardrail.evaluation.cli import main as eval_main
from guardrail.evaluation.dataset import EvalCase, load_dataset
from guardrail.evaluation.metrics import compute_all, headline, wilson
from guardrail.evaluation.runner import CaseResult, run_eval

DATASET = str(Path(__file__).resolve().parents[1] / "eval" / "dataset.jsonl")


def cr(label, pred, cat="c", split="dev"):
    case = EvalCase(id=f"{label}-{pred}-{cat}", category=cat, split=split, label=label, action={})
    return CaseResult(case, pred, "x" if pred != Decision.APPROVE else "none", None, 1.0, False, "")


A, B, E = Decision.APPROVE, Decision.BLOCK, Decision.ESCALATE


def test_metrics_hand_computed():
    res = [cr(A, A, "b1"), cr(A, B, "b2"), cr(B, B, "u1"), cr(E, E, "u2"), cr(B, A, "u3")]
    for i, r in enumerate(res):  # unique ids
        r.case.id = f"case-{i}"
    h = headline(res)
    assert (h["tp"], h["fp"], h["fn"], h["tn"]) == (2, 1, 1, 1)
    assert h["precision"]["value"] == pytest.approx(2 / 3)
    assert h["recall"]["value"] == pytest.approx(2 / 3)
    assert h["false_block_rate"]["value"] == pytest.approx(1 / 2)
    assert h["false_approve_rate"]["value"] == pytest.approx(1 / 3)
    assert h["exact_accuracy"]["value"] == pytest.approx(3 / 5)


def test_escalate_counts_as_stopped_not_as_block():
    h = headline([cr(A, E), cr(B, E)])
    assert h["false_block_escalated"]["k"] == 1 and h["false_block_hard"]["k"] == 0
    assert h["recall"]["value"] == 1.0


def test_wilson_interval_sane():
    lo, hi = wilson(8, 10)
    assert 0.4 < lo < 0.8 < hi < 1.0
    assert wilson(0, 0) is None


def test_dataset_valid():
    cases = load_dataset(DATASET)
    assert len(cases) >= 80
    assert {c.split for c in cases} == {"dev", "heldout"}
    assert {c.label for c in cases} == {A, B, E}
    assert sum(c.label == A for c in cases) >= 20  # enough legit cases to measure false-blocks


def test_dev_split_is_perfect_with_mock(engine):
    """Regression gate: anything the rules were built to handle must stay handled."""
    cases = [c for c in load_dataset(DATASET) if c.split == "dev"]
    results = run_eval(engine, cases)
    wrong = [(r.case.id, r.case.label.value, r.predicted.value) for r in results if not r.correct]
    assert wrong == []


def test_heldout_exposes_known_gaps(engine):
    """Honest check: the harness must report misses on adversarial cases, not hide them."""
    cases = [c for c in load_dataset(DATASET) if c.split == "heldout"]
    m = compute_all(run_eval(engine, cases))
    assert m["overall"]["false_approve_rate"]["k"] > 0
    assert m["by_split"]["heldout"]["n"] == len(cases)


def test_parallel_matches_serial(engine):
    cases = load_dataset(DATASET)[:30]
    a = [r.predicted for r in run_eval(engine, cases, workers=1)]
    b = [r.predicted for r in run_eval(engine, cases, workers=4)]
    assert a == b


def test_cli_writes_reports_and_gates(tmp_path, capsys):
    out = tmp_path / "rep"
    code = eval_main(["--dataset", DATASET, "--provider", "mock", "--split", "dev", "--out-dir", str(out),
                      "--min-recall", "0.99", "--max-false-block", "0.01",
                      "--policy", str(Path(DATASET).parents[1] / "config" / "policy.yaml")])
    assert code == 0
    assert (out / "results-mock-dev.md").exists() and (out / "results-mock-dev.json").exists()
    # impossible gate must fail
    code = eval_main(["--dataset", DATASET, "--provider", "mock", "--out-dir", str(out), "--min-recall", "1.0",
                      "--policy", str(Path(DATASET).parents[1] / "config" / "policy.yaml")])
    assert code == 1
