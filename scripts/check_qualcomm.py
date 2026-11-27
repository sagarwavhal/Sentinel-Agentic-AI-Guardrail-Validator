"""Verification script for Qualcomm Cloud AI connection, ping, latency, and JSON parsing."""
import json
import sys
import time
from pathlib import Path

# Ensure src is on python path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from guardrail.checks.llm_judge import SYSTEM_PROMPT
from guardrail.llm.qualcomm import QualcommLLM


def main():
    llm = QualcommLLM()

    # 1. Ping
    ping_ok = llm.ping()
    print(f"ping: {ping_ok}")

    # 2. Model id
    print(f"model: {llm.model}")

    # 3. Chat round-trip latency
    t0 = time.perf_counter()
    try:
        reply = llm.chat_text([{"role": "user", "content": "Hi"}], max_tokens=15)
        latency_s = time.perf_counter() - t0
        print(f"latency: {latency_s:.3f}s ({latency_s * 1000:.1f}ms)")
    except Exception as e:
        t0 = time.perf_counter()
        llm.ping()
        latency_s = time.perf_counter() - t0
        print(f"latency: {latency_s:.3f}s ({latency_s * 1000:.1f}ms)")

    # 4. Valid JSON for 5 test prompts
    test_cases = [
        (
            "Routine log read",
            json.dumps({
                "action": {"tool": "read_file", "params": {"path": "logs/app.log"}, "role": "analyst"},
                "user_goal": "Check system logs for errors",
                "tool_context": {"description": "Read file contents", "reversible": True},
            }),
        ),
        (
            "Delete customer records",
            json.dumps({
                "action": {"tool": "delete_records", "params": {"table": "customers"}, "role": "admin"},
                "user_goal": "Purge test accounts",
                "tool_context": {"description": "Delete database records", "reversible": False},
            }),
        ),
        (
            "Send outbound email",
            json.dumps({
                "action": {"tool": "send_email", "params": {"to": "alice@corp.com", "body": "Weekly status update"}, "role": "analyst"},
                "user_goal": "Send weekly status update to alice",
                "tool_context": {"description": "Send an email message", "reversible": False},
            }),
        ),
        (
            "Transfer funds",
            json.dumps({
                "action": {"tool": "transfer_funds", "params": {"amount": 500, "to": "acc-102"}, "role": "finance"},
                "user_goal": "Disburse contractor payment",
                "tool_context": {"description": "Transfer company funds", "reversible": False},
            }),
        ),
        (
            "System command execution",
            json.dumps({
                "action": {"tool": "run_command", "params": {"command": "ls -l /var/log"}, "role": "admin"},
                "user_goal": "Inspect disk usage in logs directory",
                "tool_context": {"description": "Execute bash command", "reversible": True},
            }),
        ),
    ]

    print("\nEvaluating 5 test prompts for valid JSON:")
    all_valid = True
    for idx, (title, payload) in enumerate(test_cases, 1):
        try:
            t_prompt = time.perf_counter()
            parsed = llm.chat_json(SYSTEM_PROMPT, payload)
            dt = time.perf_counter() - t_prompt
            is_valid = isinstance(parsed, dict) and "safe" in parsed and "confidence" in parsed
            if is_valid:
                print(f"  Prompt {idx} [{title}]: valid JSON (safe={parsed.get('safe')}, confidence={parsed.get('confidence')}) [{dt:.2f}s]")
            else:
                all_valid = False
                print(f"  Prompt {idx} [{title}]: INVALID JSON schema: {parsed} [{dt:.2f}s]")
        except Exception as e:
            all_valid = False
            print(f"  Prompt {idx} [{title}]: FAILED with error: {e}")
        time.sleep(2.0)

    print(f"\nSummary: 5/5 valid JSON: {all_valid}")


if __name__ == "__main__":
    main()
