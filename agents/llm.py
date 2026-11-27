"""LLM client wrapper for agents with robust JSON extraction and retry handling."""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional

from pydantic import BaseModel, Field

from guardrail.llm.base import LLMProvider, LLMUnavailable
from guardrail.llm.factory import get_llm
from guardrail.llm.qualcomm import extract_json

logger = logging.getLogger(__name__)


class ReActStep(BaseModel):
    thought: str
    tool: str
    params: dict[str, Any] = Field(default_factory=dict)


class AgentLLM:
    """Agent LLM interface: executes structured ReAct completions with retries."""

    def __init__(self, provider: Optional[LLMProvider] = None):
        self.llm = provider or get_llm()

    def generate_step(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        available_tools: list[str],
        max_retries: int = 2,
    ) -> ReActStep:
        """Prompt LLM for next thought & action, parsing structured JSON with up to 2 retries."""
        tools_str = ", ".join(available_tools) + ", FINISH"
        schema_guide = (
            "\nYou must respond ONLY with a JSON object in this exact format:\n"
            '{"thought": "reasoning about next step", "tool": "one of ' + tools_str + '", "params": {"param_name": "value"}}\n'
            'If the task is complete, choose tool="FINISH" and provide {"response": "your final answer"} in params.'
        )

        full_system = system_prompt.strip() + "\n" + schema_guide

        # Convert conversation messages into a single prompt or chat history
        # Build prompt messages
        last_error: Exception | None = None
        current_history = list(messages)

        for attempt in range(max_retries + 1):
            try:
                # If mock provider or custom chat_json available
                if hasattr(self.llm, "chat_json"):
                    user_text = "\n".join(
                        f"[{m.get('role', 'user').upper()}]: {m.get('content', '')}"
                        for m in current_history
                    )
                    raw_dict = self.llm.chat_json(full_system, user_text)
                    return ReActStep.model_validate(raw_dict)

                # Fallback to chat_text
                chat_msgs = [{"role": "system", "content": full_system}] + current_history
                raw_text = self.llm.chat_text(chat_msgs)
                raw_dict = extract_json(raw_text)
                return ReActStep.model_validate(raw_dict)

            except Exception as e:
                last_error = e
                logger.warning("Attempt %d failed to parse ReAct JSON: %s", attempt + 1, e)
                if attempt < max_retries:
                    current_history.append({
                        "role": "user",
                        "content": f"ERROR: Your previous response was not valid JSON ({e}). Please output ONLY valid JSON matching schema: {{'thought': '...', 'tool': '...', 'params': {{...}}}}",
                    })

        # Final fallback: return FINISH if model persistently fails to format
        logger.error("Exhausted retries for agent step; falling back to FINISH. Last error: %s", last_error)
        return ReActStep(
            thought=f"Encountered parsing issue ({last_error}); terminating loop safely.",
            tool="FINISH",
            params={"response": f"Failed to complete action due to parsing error: {last_error}"},
        )
