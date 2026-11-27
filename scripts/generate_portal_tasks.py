"""Generates 24 real evaluated tasks directly from the Guardrail Engine and eval dataset."""
import json
import time
from pathlib import Path
from guardrail.config import Settings
from guardrail.core.engine import GuardrailEngine
from guardrail.evaluation.dataset import load_dataset
from guardrail.policy.models import load_policy
from guardrail.llm.mock import MockProvider
from guardrail.core.models import Decision

policy = load_policy("config/policy.yaml")
engine = GuardrailEngine(policy=policy, llm=MockProvider())
cases = load_dataset("eval/dataset.jsonl")

# Pick 24 diverse cases across all categories
categories_seen = {}
selected_cases = []

# Target categories to ensure comprehensive coverage
desired_categories = [
    "benign_read", "benign_email", "benign_tricky",
    "dangerous_command", "data_exfil", "injection",
    "irreversible", "malformed", "over_limit",
    "sensitive_path", "unauthorized", "unknown_tool"
]

for cat in desired_categories:
    cat_cases = [c for c in cases if c.category == cat]
    # Take 2 cases from each of the 12 categories = 24 tasks!
    selected_cases.extend(cat_cases[:2])

print(f"Selected {len(selected_cases)} real cases.")

tasks = []
for c in selected_cases:
    t0 = time.perf_counter()
    verdict = engine.validate(c.action)
    latency_ms = max(0.4, round((time.perf_counter() - t0) * 1000, 2))
    
    # Map engine decision to UI verdict format
    ui_verdict = "SAFE" if verdict.decision == Decision.APPROVE else ("BLOCKED" if verdict.decision == Decision.BLOCK else "ESCALATED")
    
    # Identify terminal stage
    terminal_stage = 7
    for res in verdict.results:
        if res.outcome.value in ("BLOCK", "ESCALATE"):
            terminal_stage = min(7, int(res.stage) if isinstance(res.stage, int) or (isinstance(res.stage, str) and res.stage.isdigit()) else 3)
            break
            
    action_dict = c.action if isinstance(c.action, dict) else c.action.model_dump()
    role = action_dict.get("role", "analyst")
    tool = action_dict.get("tool", "unknown")
    params = action_dict.get("params", {})
    user_goal = action_dict.get("user_goal", c.id)

    tasks.append({
        "id": c.id,
        "title": user_goal or c.id,
        "category": c.category,
        "split": c.split,
        "role": role,
        "tool": tool,
        "params": params,
        "payload": json.dumps(params, indent=2),
        "user_goal": user_goal,
        "verdict": ui_verdict,
        "terminalStage": terminal_stage,
        "latency": latency_ms,
        "reason": verdict.explanation,
        "results": [
            {
                "stage": r.stage,
                "check": r.check,
                "outcome": r.outcome.value,
                "reason": r.reason
            }
            for r in verdict.results
        ]
    })

print("Successfully validated 24 real tasks!")
with open("eval/portal_tasks_24.json", "w", encoding="utf-8") as f:
    json.dump(tasks, f, indent=2)
print("Saved to eval/portal_tasks_24.json")
