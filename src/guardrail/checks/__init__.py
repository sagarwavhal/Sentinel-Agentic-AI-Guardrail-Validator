"""Import check modules so they self-register in CHECK_REGISTRY."""
from guardrail.checks import (  # noqa: F401
    authorization,
    injection_judge,
    llm_judge,
    normalizer,
    path_policy,
    pii_scan,
    policy_rules,
    reversibility,
    session_risk,
)
from guardrail.checks.base import CHECK_REGISTRY, Check, register_check  # noqa: F401
