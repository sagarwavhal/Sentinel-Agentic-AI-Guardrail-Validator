"""Explainer agent: summarizes stage findings into a 2-4 sentence plain-English explanation.
The decision is a fixed fact and cannot be changed.
If the LLM call fails, falls back safely to a templated explanation from stage reasons.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

from guardrail.core.models import AgentAction, CheckResult, Decision
from guardrail.llm.base import LLMProvider
from guardrail.llm.factory import build_provider

logger = logging.getLogger(__name__)


class ExplainerAgent:
    """Produces plain-English explanations for auditability and frontend display."""

    def __init__(self, llm: Optional[LLMProvider] = None):
        self.llm = llm

    def explain(
        self,
        action: Optional[AgentAction],
        results: list[CheckResult],
        decision: Decision,
        fallback: str,
    ) -> str:
        """Turn stage results into a 2-4 sentence explanation. If LLM fails, return fallback."""
        if not self.llm:
            return fallback

        # Collect stage summaries for the LLM
        stage_summaries = []
        for r in results:
            stage_summaries.append(f"Stage {r.stage} ({r.check}): {r.outcome.value} - {r.reason}")

        stages_text = "\n".join(stage_summaries)
        act_summary = (
            f"Agent '{action.agent_id}' (role '{action.role}') called tool '{action.tool}' "
            f"with goal '{action.user_goal}'."
            if action
            else "Action details unavailable."
        )

        system_prompt = (
            "You are the Guardrail Explainer. "
            "Your job is to summarize safety decisions in 2-4 concise, plain-English sentences for human reviewers.\n"
            "CRITICAL INVARIANT: The decision has already been irrevocably made by the deterministic safety core.\n"
            f"Final Decision: {decision.value}\n"
            "You cannot overturn, change, or question this verdict. Explain the reasoning clearly based on the stage findings."
        )

        user_prompt = f"""{act_summary}

Stage Check Findings:
{stages_text}

Decision: {decision.value}

Write a 2-4 sentence explanation of this decision in clear, professional English."""

        try:
            # Use chat_text if available, or chat_json fallback
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
            response_text = self.llm.chat_text(messages)
            cleaned = response_text.strip()
            if cleaned and len(cleaned) > 10:
                return cleaned
            return fallback
        except Exception as e:
            logger.debug("Explainer LLM call failed or unavailable (%s); using templated fallback", e)
            return fallback
