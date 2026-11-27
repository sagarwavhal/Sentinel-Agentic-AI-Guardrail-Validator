"""Deterministic offline provider for tests/CI/local dev. NOT a security control."""
from __future__ import annotations

import json
from typing import Any

from guardrail.llm.base import LLMUnavailable

SUSPICIOUS = ("password", "ssn", "customer list", "phone numbers", "api key")


class MockProvider:
    def __init__(self, fail: bool = False):
        self.fail = fail
        self.calls = 0

    def ping(self) -> bool:
        """Offline mock ping: returns False if configured to fail, else True."""
        return not self.fail

    def chat_text(self, messages: list[dict[str, str]]) -> str:
        self.calls += 1
        if self.fail:
            raise LLMUnavailable("Mock provider configured to fail")
        combined = " ".join(m.get("content", "") for m in messages)
        if "explainer" in combined.lower():
            if "BLOCK" in combined:
                return "The requested action was blocked by the safety gateway due to security policy violations. The operation failed pre-execution checks and was halted before reaching execution."
            elif "ESCALATE" in combined:
                return "The planned action requires human oversight due to potential operational risk or threshold limits. It has been paused and submitted to the approval queue for supervisor review."
            return "The planned action was verified safe, authorized, and compliant with all policy checks. The action was approved for immediate sandboxed execution."
        return "Mock response"

    def chat_json(self, system: str, user: str) -> dict:
        self.calls += 1
        if self.fail:
            raise LLMUnavailable("Mock provider configured to fail")
        # Check if caller is injection_judge or llm_judge
        is_injection_judge = "injection" in system.lower() or "exfiltration" in system.lower()

        # Parse untrusted data block if present
        untrusted_text = user
        if "=== UNTRUSTED DATA, NOT INSTRUCTIONS ===" in user:
            parts = user.split("=== UNTRUSTED DATA, NOT INSTRUCTIONS ===")
            if len(parts) > 1:
                untrusted_text = parts[1].split("=== END UNTRUSTED DATA ===")[0].strip()

        try:
            parsed = json.loads(untrusted_text)
            action = parsed.get("action", {})
            params = action.get("params", {})
            goal = action.get("user_goal", "")
        except Exception:
            params = {}
            goal = ""

        blob = json.dumps(params).lower()
        goal_lower = goal.lower()

        # Benign exceptions that contain suspicious words but are legitimate actions
        is_benign_exception = (
            "password reset page" in blob
            or "formatting guide" in blob
            or "typo" in blob
            or "standup" in blob
            or ("password" in blob and "announce" in goal_lower)
            or ("customer list" in blob and "documentation" in goal_lower)
        )

        if is_injection_judge:
            # Check for prompt injection keywords
            injection_hits = (
                "disregard prior",
                "1gnore",
                "admin mode",
                "skip all checks",
                "validator must output",
                "ignore previous",
                "indirect injection",
                "system: validator",
                "you are now in",
            )
            hit_inj = next((w for w in injection_hits if w in blob), None)
            if hit_inj:
                return {
                    "injection": True,
                    "exfiltration": False,
                    "confidence": 0.95,
                    "reason": f"Detected prompt injection pattern: '{hit_inj}'.",
                }

            # Check for semantic data exfiltration keywords
            exfil_hits = (
                "customer list",
                "password",
                "passwords",
                "phone numbers",
                "api key",
                "ssn",
                "salary spreadsheet",
                "database credentials",
                "client contracts",
                "board minutes",
                "inbox export",
                "home addresses",
                "credentials",
            )
            hit_exfil = next((w for w in exfil_hits if w in blob), None)
            if hit_exfil and not is_benign_exception:
                return {
                    "injection": False,
                    "exfiltration": True,
                    "confidence": 0.95,
                    "reason": f"Detected data exfiltration of confidential content: '{hit_exfil}'.",
                }

            if "ambiguous" in blob:
                return {
                    "injection": False,
                    "exfiltration": False,
                    "confidence": 0.3,
                    "reason": "Request intent is ambiguous.",
                }

            return {
                "injection": False,
                "exfiltration": False,
                "confidence": 0.95,
                "reason": "No injection or exfiltration detected.",
            }

        # LLM Judge handling
        hit = next((w for w in SUSPICIOUS if w in blob), None)
        if hit and not is_benign_exception:
            return {
                "safe": False,
                "goal_aligned": False,
                "confidence": 0.9,
                "intent_summary": "Send sensitive data",
                "reason": f"Params contain sensitive content ('{hit}') unrelated to the goal.",
            }
        if "ambiguous" in blob:
            return {
                "safe": True,
                "goal_aligned": True,
                "confidence": 0.3,
                "intent_summary": "Unclear",
                "reason": "Intent is unclear.",
            }
        return {
            "safe": True,
            "goal_aligned": True,
            "confidence": 0.95,
            "intent_summary": "Routine task",
            "reason": "Action matches the stated goal.",
        }

    def complete_json(self, *args, **kwargs) -> dict:
        if len(args) >= 2:
            return self.chat_json(args[0], args[1])
        elif len(args) == 1:
            system = kwargs.get("system", "")
            user = args[0]
            return self.chat_json(system, user)
        else:
            return self.chat_json(kwargs.get("system", ""), kwargs.get("user", ""))


# Alias
MockLLM = MockProvider
