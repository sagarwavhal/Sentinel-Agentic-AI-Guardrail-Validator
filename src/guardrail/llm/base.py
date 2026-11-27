"""LLM provider abstraction: swap Qualcomm for any other backend without touching checks."""
from __future__ import annotations

from typing import Any, Protocol


class LLMUnavailable(Exception):
    """Raised when an LLM provider fails, times out, is unreachable, or returns invalid data."""
    pass


class LLMProvider(Protocol):
    def chat_json(self, system: str, user: str) -> dict:
        """Return a parsed JSON object. Raise LLMUnavailable on any failure."""
        ...

    def chat_text(self, messages: list[dict[str, str]]) -> str:
        """Return raw text response for messages. Raise LLMUnavailable on failure."""
        ...

    def ping(self) -> bool:
        """Check if the provider endpoint and model are reachable. Never raise."""
        ...

    def complete_json(self, system: str, user: str) -> dict:
        """Backward-compatible alias for chat_json."""
        ...
