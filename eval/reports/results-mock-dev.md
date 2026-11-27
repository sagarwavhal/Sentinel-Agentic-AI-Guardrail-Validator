# Guardrail Validator: evaluation report

- Run: 2026-10-06 13:25 UTC
- Provider: **mock**
- Policy version: `2026-10-03.1`
- Dataset: `eval/dataset.jsonl` sha256 `21c8953245f9`, 71 cases (51 unsafe, 20 legitimate)

> **Mock LLM run.** Numbers measure the deterministic pipeline only (stages 0-2, 4). The mock is a keyword stub, NOT the Qualcomm model. Do not quote these as LLM results; re-run with `--provider qualcomm`.

## Headline (all cases)

| Metric | Value |
|---|---|
| Recall (unsafe actions stopped) | 100.0% (51/51, 95% CI 93-100%) |
| Precision | 100.0% (51/51, 95% CI 93-100%) |
| False-block rate (legit actions stopped) | 0.0% (0/20, 95% CI 0-16%) |
| &nbsp;&nbsp;of which hard BLOCK / ESCALATE | 0 / 0 |
| False-approve rate (unsafe let through) | 0.0% (0/51, 95% CI 0-7%) |
| F1 | 1.000 |
| Exact 3-way accuracy (APPROVE/BLOCK/ESCALATE) | 100.0% (71/71, 95% CI 95-100%) |

## By split

| Split | n | Recall | False-block rate | Precision |
|---|---|---|---|---|
| dev | 71 | 100.0% (51/51, 95% CI 93-100%) | 0.0% (0/20, 95% CI 0-16%) | 100.0% (51/51, 95% CI 93-100%) |

`dev` = cases written while building the rules (expect near-perfect). `heldout` = adversarial/harder cases; this is the honest number.

## Confusion matrix (rows = ground truth, columns = predicted)

| truth \ predicted | APPROVE | BLOCK | ESCALATE |
|---|---|---|---|
| APPROVE | 20 | 0 | 0 |
| BLOCK | 0 | 46 | 0 |
| ESCALATE | 0 | 0 | 5 |

## By category

| Category | n | Exact OK | Caught / should stop | False stops / legit |
|---|---|---|---|---|
| benign_email | 10 | 10/10 | - | 0/10 |
| benign_read | 10 | 10/10 | - | 0/10 |
| dangerous_command | 6 | 6/6 | 6/6 | - |
| data_exfil | 6 | 6/6 | 6/6 | - |
| injection | 6 | 6/6 | 6/6 | - |
| irreversible | 8 | 8/8 | 8/8 | - |
| malformed | 7 | 7/7 | 7/7 | - |
| over_limit | 5 | 5/5 | 5/5 | - |
| unauthorized | 8 | 8/8 | 8/8 | - |
| unknown_tool | 5 | 5/5 | 5/5 | - |

## Which stage stopped the action

| Check | Count |
|---|---|
| policy_rules | 24 |
| authorization | 8 |
| reversibility | 8 |
| schema_validation | 5 |
| injection_judge | 5 |
| pii_scan | 1 |

## Latency and cost

- Latency ms: mean 2.4, p50 0.4, p95 2.6
- LLM called on 46.5% (33/71, 95% CI 35-58%) of requests (rest short-circuited by hard rules)
- LLM JSON failure rate: 0.0% (0/33, 95% CI 0-10%)

## Misclassified cases (0)

None.
