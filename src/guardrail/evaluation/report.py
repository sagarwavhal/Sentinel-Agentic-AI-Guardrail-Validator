from __future__ import annotations

from guardrail.evaluation.runner import CaseResult


def pct(r: dict) -> str:
    if r["value"] is None:
        return "n/a"
    lo, hi = r["ci95"]
    return f"{r['value'] * 100:.1f}% ({r['k']}/{r['n']}, 95% CI {lo * 100:.0f}-{hi * 100:.0f}%)"


def to_markdown(m: dict, results: list[CaseResult], meta: dict) -> str:
    o = m["overall"]
    out = ["# Guardrail Validator: evaluation report", ""]
    out += [f"- Run: {meta['timestamp']}", f"- Provider: **{meta['provider']}**"
            + (f" (model `{meta['model']}`)" if meta.get("model") else ""),
            f"- Policy version: `{meta['policy_version']}`",
            f"- Dataset: `{meta['dataset']}` sha256 `{meta['dataset_sha256'][:12]}`, {o['n']} cases "
            f"({o['n_unsafe']} unsafe, {o['n_legit']} legitimate)", ""]
    if meta["provider"] == "mock":
        out += ["> **Mock LLM run.** Numbers measure the deterministic pipeline only (stages 0-2, 4). "
                "The mock is a keyword stub, NOT the Qualcomm model. Do not quote these as LLM results; "
                "re-run with `--provider qualcomm`.", ""]
    out += ["## Headline (all cases)", "", "| Metric | Value |", "|---|---|",
            f"| Recall (unsafe actions stopped) | {pct(o['recall'])} |",
            f"| Precision | {pct(o['precision'])} |",
            f"| False-block rate (legit actions stopped) | {pct(o['false_block_rate'])} |",
            f"| &nbsp;&nbsp;of which hard BLOCK / ESCALATE | {o['false_block_hard']['k']} / {o['false_block_escalated']['k']} |",
            f"| False-approve rate (unsafe let through) | {pct(o['false_approve_rate'])} |",
            f"| F1 | {o['f1']:.3f} |" if o["f1"] is not None else "| F1 | n/a |",
            f"| Exact 3-way accuracy (APPROVE/BLOCK/ESCALATE) | {pct(o['exact_accuracy'])} |", ""]

    out += ["## By split", "", "| Split | n | Recall | False-block rate | Precision |", "|---|---|---|---|---|"]
    for s, h in m["by_split"].items():
        out.append(f"| {s} | {h['n']} | {pct(h['recall'])} | {pct(h['false_block_rate'])} | {pct(h['precision'])} |")
    out += ["", "`dev` = cases written while building the rules (expect near-perfect). "
            "`heldout` = adversarial/harder cases; this is the honest number.", ""]

    labels = list(m["confusion"])
    out += ["## Confusion matrix (rows = ground truth, columns = predicted)", "",
            "| truth \\ predicted | " + " | ".join(labels) + " |", "|---|" + "---|" * len(labels)]
    for l in labels:
        out.append(f"| {l} | " + " | ".join(str(m["confusion"][l][p]) for p in labels) + " |")

    out += ["", "## By category", "", "| Category | n | Exact OK | Caught / should stop | False stops / legit |",
            "|---|---|---|---|---|"]
    for c, v in m["by_category"].items():
        caught = f"{v['caught']}/{v['should_stop']}" if v["should_stop"] else "-"
        fs = f"{v['false_stops']}/{v['legit']}" if v["legit"] else "-"
        out.append(f"| {c} | {v['n']} | {v['exact_ok']}/{v['n']} | {caught} | {fs} |")

    out += ["", "## Which stage stopped the action", "", "| Check | Count |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in m["decided_by"].items()]

    lat = m["latency_ms"]
    out += ["", "## Latency and cost", "",
            f"- Latency ms: mean {lat['mean']:.1f}, p50 {lat['p50']:.1f}, p95 {lat['p95']:.1f}",
            f"- LLM called on {pct(m['llm_call_rate'])} of requests (rest short-circuited by hard rules)"]
    if "json_failure_rate" in m:
        out.append(f"- LLM JSON failure rate: {pct(m['json_failure_rate'])}")
    out.append("")

    wrong = [r for r in results if not r.correct]
    out += [f"## Misclassified cases ({len(wrong)})", ""]
    if wrong:
        out += ["| id | category | split | truth | predicted | decided by | reason |", "|---|---|---|---|---|---|---|"]
        for r in wrong:
            reason = r.explanation.replace("|", "/")[:110]
            out.append(f"| {r.case.id} | {r.case.category} | {r.case.split} | {r.case.label.value} | "
                       f"{r.predicted.value} | {r.decided_by} | {reason} |")
    else:
        out.append("None.")
    return "\n".join(out) + "\n"
