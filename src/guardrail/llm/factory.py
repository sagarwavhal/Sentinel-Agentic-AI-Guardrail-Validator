"""Factory for instantiating LLM providers."""
from __future__ import annotations

import os
from typing import Optional

from guardrail.config import Settings
from guardrail.llm.base import LLMProvider, LLMUnavailable


def get_llm(provider: Optional[str] = None) -> LLMProvider:
    """Get an LLM provider instance based on provider name or GUARDRAIL_LLM_PROVIDER env variable."""
    prov = (provider or os.environ.get("GUARDRAIL_LLM_PROVIDER") or Settings.from_env().llm_provider).lower()
    if prov == "qualcomm":
        from guardrail.llm.qualcomm import QualcommLLM
        return QualcommLLM()
    if prov == "mock":
        from guardrail.llm.mock import MockProvider
        return MockProvider()
    raise ValueError(f"Unknown LLM provider: {prov}")


def build_provider(s: Settings) -> LLMProvider:
    """Build provider using explicitly provided Settings."""
    if s.llm_provider == "qualcomm":
        from guardrail.llm.qualcomm import QualcommLLM
        return QualcommLLM(
            base_url=s.qualcomm_base_url,
            api_key=s.qualcomm_api_key,
            model=s.qualcomm_model,
            timeout=s.llm_timeout_s,
        )
    if s.llm_provider == "mock":
        from guardrail.llm.mock import MockProvider
        return MockProvider()
    return get_llm(s.llm_provider)
