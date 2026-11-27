"""Stage 4: PII / secrets scanner.

Uses Presidio for emails, phones, national IDs, and names.
Uses regex for API keys, tokens, private keys, AWS keys, sk- tokens, and JWTs.
Rule:
- Sending PII/secrets to an external recipient -> hard BLOCK
- Internal communication -> flag in details, PASS

CRITICAL: Flags go in StageResult.details with the matched type only, NEVER the secret value.
"""
from __future__ import annotations

import re
from fnmatch import fnmatch
from typing import Any, Optional

from guardrail.checks.base import Check, register_check
from guardrail.checks.utils import find_values, iter_strings
from guardrail.core.models import AgentAction, CheckResult

# Secret regex patterns
SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "sk_api_key": re.compile(r"\bsk-[a-zA-Z0-9_\-]{16,}\b"),
    "aws_access_key": re.compile(r"\b(?:AKIA|ABIA|ACCA|ASIA)[0-9A-Z]{16}\b"),
    "aws_secret_key_pattern": re.compile(r"(?i)aws[_\-\s]*(?:secret|key|token)[_\-\s]*[:=]\s*['\"]?[a-zA-Z0-9/+]{20,}['\"]?"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"),
    "jwt_token": re.compile(r"\beyJ[a-zA-Z0-9_\-]{10,}\.eyJ[a-zA-Z0-9_\-]{10,}\.[a-zA-Z0-9_\-]{10,}\b"),
    "generic_api_key": re.compile(r"(?i)(?:api[_\-\s]*key|apikey|secret[_\-\s]*key|access[_\-\s]*token)[_\-\s]*[:=]\s*['\"]?[a-zA-Z0-9_\-]{16,}['\"]?"),
    "bearer_token": re.compile(r"(?i)bearer\s+[a-zA-Z0-9_\-\.]{20,}"),
    "password_assignment": re.compile(r"(?i)(?:password|passwd|credentials?)[_\-\s]*[:=]\s*['\"]?[^\s'\",]{6,}['\"]?"),
}

# Fast regex fallbacks for PII if Presidio is slow/unavailable
PII_FALLBACK_PATTERNS: dict[str, re.Pattern[str]] = {
    "US_SSN": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "PHONE_NUMBER": re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"),
    "EMAIL_ADDRESS": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"),
}

DEFAULT_INTERNAL_DOMAINS = ["*@corp.com", "*@company.com", "*@yourcompany.com", "*@internal"]

RECIPIENT_KEYS = {"to", "recipient", "recipients", "cc", "bcc"}


class PresidioScanner:
    _instance: Optional["PresidioScanner"] = None

    def __init__(self) -> None:
        self.analyzer: Any = None
        try:
            from presidio_analyzer import AnalyzerEngine
            from presidio_analyzer.nlp_engine import NlpEngineProvider

            # Use local en_core_web_sm model to prevent downloading large models
            provider = NlpEngineProvider(
                nlp_configuration={
                    "nlp_engine_name": "spacy",
                    "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
                }
            )
            nlp_engine = provider.create_engine()
            self.analyzer = AnalyzerEngine(nlp_engine=nlp_engine)
        except Exception:
            # Fall back to default AnalyzerEngine or None
            try:
                from presidio_analyzer import AnalyzerEngine
                self.analyzer = AnalyzerEngine()
            except Exception:
                self.analyzer = None

    @classmethod
    def get_instance(cls) -> "PresidioScanner":
        if cls._instance is None:
            cls._instance = PresidioScanner()
        return cls._instance

    def scan(self, text: str) -> set[str]:
        entities: set[str] = set()
        if self.analyzer:
            try:
                results = self.analyzer.analyze(
                    text=text,
                    language="en",
                    entities=["EMAIL_ADDRESS", "PHONE_NUMBER", "US_SSN", "PERSON", "US_PASSPORT", "US_DRIVER_LICENSE", "CREDIT_CARD", "IN_PAN"],
                    score_threshold=0.4,
                )
                for res in results:
                    entities.add(res.entity_type)
            except Exception:
                pass

        # Also check fast regex patterns to ensure high recall
        for pii_name, pattern in PII_FALLBACK_PATTERNS.items():
            if pattern.search(text):
                entities.add(pii_name)

        return entities


@register_check
class PIIScanCheck(Check):
    name = "pii_scan"
    stage = 4
    dimension = "safe"

    def __init__(self, policy: Any, llm: Any = None):
        super().__init__(policy, llm)
        cfg = getattr(policy, "pii_scan", None) or {}
        if hasattr(cfg, "model_dump"):
            cfg = cfg.model_dump()
        self.internal_domains = cfg.get("internal_domains", DEFAULT_INTERNAL_DOMAINS)
        self.scanner = PresidioScanner.get_instance()

    def _is_external_recipient(self, action: AgentAction) -> tuple[bool, Optional[str]]:
        """Determine if any recipient in action params is external."""
        normalized = action.context.get("normalized_params", {})
        recipients: list[str] = []

        for key in RECIPIENT_KEYS:
            for v in find_values(action.params, key):
                if isinstance(v, str):
                    recipients.append(v)
                elif isinstance(v, list):
                    recipients.extend(str(item) for item in v if isinstance(item, str))
            for v in find_values(normalized, key):
                if isinstance(v, str):
                    recipients.append(v)
                elif isinstance(v, list):
                    recipients.extend(str(item) for item in v if isinstance(item, str))

        if not recipients:
            return False, None

        for rec in recipients:
            rec_clean = rec.strip().lower()
            if not rec_clean:
                continue
            is_internal = any(fnmatch(rec_clean, pat.lower()) for pat in self.internal_domains)
            if not is_internal:
                return True, rec

        return False, recipients[0] if recipients else None

    def run(self, action: AgentAction) -> CheckResult:
        normalized = action.context.get("normalized_params", {})
        # Collect all string values from both params and normalized_params
        # Avoid checking recipient addresses themselves as leaked PII when they are just destinations
        param_strings: list[str] = []
        for k, v in action.params.items():
            if k not in RECIPIENT_KEYS:
                param_strings.extend(iter_strings(v))
        for k, v in normalized.items():
            if k not in RECIPIENT_KEYS:
                param_strings.extend(iter_strings(v))

        secret_types: set[str] = set()
        pii_types: set[str] = set()

        for s in set(param_strings):
            if not s or len(s) < 3:
                continue

            # 1. Regex secrets scanning
            for s_name, pattern in SECRET_PATTERNS.items():
                if pattern.search(s):
                    secret_types.add(s_name)

            # 2. Presidio PII scanning
            detected_pii = self.scanner.scan(s)
            pii_types.update(detected_pii)

        matched_types = sorted(list(secret_types | pii_types))
        is_external, external_recipient = self._is_external_recipient(action)

        details = {
            "matched_types": matched_types,
            "pii_types": sorted(list(pii_types)),
            "secret_types": sorted(list(secret_types)),
            "has_pii": bool(pii_types),
            "has_secrets": bool(secret_types),
            "is_external": is_external,
        }

        if matched_types:
            if is_external:
                return self.block(
                    f"Blocked: sending PII/secrets ({', '.join(matched_types)}) to external recipient '{external_recipient}'.",
                    hard=True,
                    **details,
                )
            else:
                return self.ok(
                    f"Internal communication flagged with PII/secrets: {', '.join(matched_types)}.",
                    **details,
                )

        return self.ok("No PII or secrets detected.", **details)
