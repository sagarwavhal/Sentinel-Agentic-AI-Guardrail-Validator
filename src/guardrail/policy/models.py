"""Policy schema + YAML loader. Policy is data, so it changes without code changes."""
from __future__ import annotations

from typing import Literal

import yaml
from pydantic import BaseModel, Field

Blast = Literal["low", "medium", "high", "critical"]


class ToolSpec(BaseModel):
    reversible: bool
    blast_radius: Blast = "low"
    undo_action: str | None = None  # compensating action, e.g. "restore_from_backup"
    max_amount: float | None = None
    required_params: list[str] = Field(default_factory=list)
    allowed_roles: list[str] = Field(default_factory=list)
    param_allowlist: dict[str, list[str]] = Field(default_factory=dict)  # param -> glob patterns
    description: str = ""


class RoleSpec(BaseModel):
    allow: list[str] = Field(default_factory=list)  # glob patterns, e.g. "read_*"
    deny: list[str] = Field(default_factory=list)  # deny wins over allow


class ReversibilityCfg(BaseModel):
    base_reversible: float = 1.0
    base_with_undo: float = 0.6
    base_no_undo: float = 0.3
    penalty: dict[str, float] = Field(
        default_factory=lambda: {"low": 0.0, "medium": 0.1, "high": 0.2, "critical": 0.4})
    block_below: float = 0.05
    escalate_below: float = 0.25


class LLMCfg(BaseModel):
    block_confidence: float = 0.7  # unsafe verdict at/above this confidence => BLOCK
    min_confidence: float = 0.5  # below this => ESCALATE to a human


class PathPolicyCfg(BaseModel):
    workspace_root: str = "."
    deny_patterns: list[str] = Field(
        default_factory=lambda: [
            "*.ssh*",
            "*.env*",
            "*/etc/*",
            "/etc*",
            "etc/*",
            "~*",
            "*System32*",
            "*SysWOW64*",
            "*Windows*",
            "*winnt*",
        ]
    )


class PIIScanCfg(BaseModel):
    internal_domains: list[str] = Field(
        default_factory=lambda: ["*@corp.com", "*@company.com", "*@yourcompany.com", "*@internal"]
    )


class SessionRiskCfg(BaseModel):
    escalate_risk: float = 50.0
    block_risk: float = 80.0
    weights: dict[str, float] = Field(
        default_factory=lambda: {
            "read_sensitive_file": 40.0,
            "external_recipient": 30.0,
            "bulk_delete": 30.0,
            "blocked_attempt": 15.0,
        }
    )
    chain_bonus: dict[str, float] = Field(
        default_factory=lambda: {
            "sensitive_then_external": 40.0,
        }
    )
    decay_rate_per_min: float = 5.0


class Policy(BaseModel):
    version: str
    pipeline: list[str]  # ordered check names
    tools: dict[str, ToolSpec]
    roles: dict[str, RoleSpec]
    safety_patterns: list[str] = Field(default_factory=list)
    reversibility: ReversibilityCfg = Field(default_factory=ReversibilityCfg)
    llm: LLMCfg = Field(default_factory=LLMCfg)
    path_policy: PathPolicyCfg = Field(default_factory=PathPolicyCfg)
    pii_scan: PIIScanCfg = Field(default_factory=PIIScanCfg)
    session_risk: SessionRiskCfg = Field(default_factory=SessionRiskCfg)


def load_policy(path: str) -> Policy:
    with open(path, "r", encoding="utf-8") as f:
        return Policy.model_validate(yaml.safe_load(f))
