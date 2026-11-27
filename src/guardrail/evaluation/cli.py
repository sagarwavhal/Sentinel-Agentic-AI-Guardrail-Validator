"""CLI: python -m guardrail.evaluation --provider mock|qualcomm"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
from datetime import datetime, timezone

from guardrail.config import Settings
from guardrail.core.engine import GuardrailEngine
from guardrail.evaluation.dataset import dataset_sha256, load_dataset
from guardrail.evaluation.metrics import compute_all
from guardrail.evaluation.report import pct, to_markdown
from guardrail.evaluation.runner import run_eval
from guardrail.llm.factory import build_provider
from guardrail.policy.models import load_policy


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="guardrail-eval", description="Evaluate the validator on a labeled dataset.")
    ap.add_argument("--dataset", default="eval/dataset.jsonl")
    ap.add_argument("--policy", default=None, help="policy YAML (default: GUARDRAIL_POLICY_PATH)")
    ap.add_argument("--provider", choices=["mock", "qualcomm"], default=None)
    ap.add_argument("--split", choices=["dev", "heldout"], default=None, help="evaluate one split only")
    ap.add_argument("--workers", type=int, default=1, help="parallel requests (mind API rate limits)")
    ap.add_argument("--out-dir", default="eval/reports")
    ap.add_argument("--min-recall", type=float, default=None, help="exit 1 if recall below this (0-1)")
    ap.add_argument("--max-false-block", type=float, default=None, help="exit 1 if false-block rate above this (0-1)")
    a = ap.parse_args(argv)

    base = Settings.from_env()
    settings = dataclasses.replace(base, llm_provider=a.provider or base.llm_provider,
                                   policy_path=a.policy or base.policy_path)
    policy = load_policy(settings.policy_path)
    engine = GuardrailEngine(policy, build_provider(settings))  # no audit store: eval must not pollute the log

    cases = load_dataset(a.dataset)
    if a.split:
        cases = [c for c in cases if c.split == a.split]
    results = run_eval(engine, cases, workers=a.workers)
    metrics = compute_all(results)

    meta = {"timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "provider": settings.llm_provider,
            "model": settings.qualcomm_model if settings.llm_provider == "qualcomm" else None,
            "policy_version": policy.version, "dataset": a.dataset,
            "dataset_sha256": dataset_sha256(a.dataset), "split": a.split}
    os.makedirs(a.out_dir, exist_ok=True)
    stem = os.path.join(a.out_dir, f"results-{settings.llm_provider}" + (f"-{a.split}" if a.split else ""))
    report_data = {
        "meta": meta,
        "metrics": metrics,
        "cases": [
            {
                "id": r.case.id,
                "category": r.case.category,
                "split": r.case.split,
                "label": r.case.label.value,
                "predicted": r.predicted.value,
                "decided_by": r.decided_by,
                "latency_ms": r.latency_ms,
                "explanation": r.explanation,
                "json_failure": getattr(r, "json_failure", False),
            }
            for r in results
        ],
    }
    with open(stem + ".md", "w", encoding="utf-8") as f:
        f.write(to_markdown(metrics, results, meta))
    with open(stem + ".json", "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)

    # Save to baseline_<provider>.json as well
    baseline_json = os.path.join(a.out_dir, f"baseline_{settings.llm_provider}.json")
    with open(baseline_json, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=2)

    o = metrics["overall"]
    lat = metrics["latency_ms"]
    jfail = metrics.get("json_failure_rate", {"k": 0, "n": 0, "value": 0})
    print(f"cases={o['n']} provider={settings.llm_provider} policy={policy.version}")
    print(f"recall            {pct(o['recall'])}")
    print(f"precision         {pct(o['precision'])}")
    print(f"false-block rate  {pct(o['false_block_rate'])}")
    print(f"false-approve     {pct(o['false_approve_rate'])}")
    print(f"p50 latency       {lat['p50']:.1f}ms (mean {lat['mean']:.1f}ms)")
    print(f"json-failure rate {pct(jfail)}")
    print(f"report: {stem}.md")
    print(f"baseline: {baseline_json}")

    code = 0
    if a.min_recall is not None and (o["recall"]["value"] or 0) < a.min_recall:
        print(f"FAIL: recall below {a.min_recall}")
        code = 1
    if a.max_false_block is not None and (o["false_block_rate"]["value"] or 0) > a.max_false_block:
        print(f"FAIL: false-block rate above {a.max_false_block}")
        code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
