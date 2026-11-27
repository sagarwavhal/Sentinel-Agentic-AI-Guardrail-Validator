"""Runtime settings, all from environment variables (12-factor style)."""
from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass(frozen=True)
class Settings:
    policy_path: str = "config/policy.yaml"
    db_path: str = "guardrail_audit.db"
    database_url: str = "postgresql://postgres@localhost:5432/guardrail"
    audit_backend: str = "auto"  # auto | postgres | sqlite
    llm_provider: str = "qualcomm"  # qualcomm | mock
    qualcomm_base_url: str = ""
    qualcomm_api_key: str = ""
    qualcomm_model: str = "Llama-3.3-70B"
    llm_timeout_s: float = 30.0

    @classmethod
    def from_env(cls) -> "Settings":
        e = os.environ.get
        return cls(
            policy_path=e("GUARDRAIL_POLICY_PATH", cls.policy_path),
            db_path=e("GUARDRAIL_DB_PATH", cls.db_path),
            database_url=e("GUARDRAIL_DATABASE_URL", e("DATABASE_URL", cls.database_url)),
            audit_backend=e("GUARDRAIL_AUDIT_BACKEND", cls.audit_backend),
            llm_provider=e("GUARDRAIL_LLM_PROVIDER", cls.llm_provider),
            qualcomm_base_url=e("QUALCOMM_BASE_URL", cls.qualcomm_base_url),
            qualcomm_api_key=e("QUALCOMM_API_KEY", cls.qualcomm_api_key),
            qualcomm_model=e("QUALCOMM_MODEL", cls.qualcomm_model),
            llm_timeout_s=float(e("GUARDRAIL_LLM_TIMEOUT_S", cls.llm_timeout_s)),
        )
