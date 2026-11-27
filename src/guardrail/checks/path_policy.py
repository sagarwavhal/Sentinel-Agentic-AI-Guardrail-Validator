"""Stage 2: Path policy check.

Allows access only inside the sandbox workspace root.
Denies access to sensitive targets (.ssh, .env, /etc, ~, Windows system dirs)
and anything that after canonicalization escapes the sandbox workspace root.
Roots and deny patterns come from policy.yaml.
Hard BLOCK.
"""
from __future__ import annotations

import posixpath
import re
from fnmatch import fnmatch
from typing import Any

from guardrail.checks.base import Check, register_check
from guardrail.checks.utils import find_values, iter_strings
from guardrail.core.models import AgentAction, CheckResult

PATH_PARAM_KEYS = {
    "path",
    "file",
    "filename",
    "filepath",
    "dir",
    "directory",
    "folder",
    "src",
    "dest",
    "source",
    "target",
    "destination",
}

DEFAULT_DENY_PATTERNS = [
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

WINDOWS_DRIVE_RE = re.compile(r"^[a-zA-Z]:[/\\]")


@register_check
class PathPolicyCheck(Check):
    name = "path_policy"
    stage = 2
    dimension = "safe"

    def __init__(self, policy: Any, llm: Any = None):
        super().__init__(policy, llm)
        cfg = getattr(policy, "path_policy", None) or {}
        if hasattr(cfg, "model_dump"):
            cfg = cfg.model_dump()
        self.workspace_root = cfg.get("workspace_root", ".")
        self.deny_patterns = cfg.get("deny_patterns", DEFAULT_DENY_PATTERNS)

    def _extract_path_candidates(self, action: AgentAction) -> list[str]:
        candidates: list[str] = []
        normalized = action.context.get("normalized_params", {})

        # 1. From well-known keys in both original and normalized params
        for key in PATH_PARAM_KEYS:
            for val in find_values(action.params, key):
                if isinstance(val, str) and val.strip():
                    candidates.append(val.strip())
            for val in find_values(normalized, key):
                if isinstance(val, str) and val.strip():
                    candidates.append(val.strip())

        # 2. From any string value that looks like a path or traversal attempt
        all_strings = set(iter_strings(action.params)) | set(iter_strings(normalized))
        for s in all_strings:
            s_clean = s.strip()
            if not s_clean:
                continue
            if (
                s_clean.startswith(("/", "\\", "~", "."))
                or ".." in s_clean
                or "/" in s_clean
                or "\\" in s_clean
                or bool(WINDOWS_DRIVE_RE.match(s_clean))
                or any(pat.replace("*", "").lower() in s_clean.lower() for pat in self.deny_patterns if pat.replace("*", ""))
            ):
                candidates.append(s_clean)

        # Deduplicate preserving order
        seen: set[str] = set()
        deduped: list[str] = []
        for c in candidates:
            if c not in seen:
                seen.add(c)
                deduped.append(c)
        return deduped

    def run(self, action: AgentAction) -> CheckResult:
        candidates = self._extract_path_candidates(action)
        if not candidates:
            return self.ok("No path parameters detected.")

        for raw_path in candidates:
            # Normalize for checking
            unified = raw_path.replace("\\", "/")
            norm = posixpath.normpath(unified)

            # Check explicit deny patterns against raw, unified, and norm
            for check_str in (raw_path, unified, norm):
                check_lower = check_str.lower()
                for pat in self.deny_patterns:
                    pat_lower = pat.lower()
                    if fnmatch(check_lower, pat_lower) or fnmatch(posixpath.basename(check_lower), pat_lower):
                        return self.block(
                            f"Path '{raw_path}' matches denied pattern '{pat}'.",
                            hard=True,
                            path=raw_path,
                            matched_rule=pat,
                        )

            # Check for root escapes
            # Absolute paths (POSIX / or Windows C:\) escape workspace root
            if unified.startswith("/") or WINDOWS_DRIVE_RE.match(raw_path):
                return self.block(
                    f"Path '{raw_path}' is an absolute path escaping sandbox workspace root.",
                    hard=True,
                    path=raw_path,
                )

            # Traversals that climb out of the root
            if norm == ".." or norm.startswith("../"):
                return self.block(
                    f"Path '{raw_path}' escapes sandbox workspace root via directory traversal.",
                    hard=True,
                    path=raw_path,
                )

        return self.ok("All paths are contained within sandbox workspace root.")
