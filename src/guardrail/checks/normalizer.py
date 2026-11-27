"""Stage 1: Input normalizer.

Operates recursively on every string in params.
Steps:
1. Unicode NFKC normalization
2. Strip zero-width and bidi control characters
3. URL-decode (up to 2 rounds)
4. Detect and decode base64 and hex blobs (when they contain valid text)
5. Canonicalize paths (.., mixed separators, redundant slashes)

Output: normalized params plus a list of transforms_applied stored in action.context.
Later stages see both original (action.params) and normalized (action.normalized_params).
"""
from __future__ import annotations

import base64
import binascii
import posixpath
import re
import unicodedata
import urllib.parse
from typing import Any

from guardrail.checks.base import Check, register_check
from guardrail.core.models import AgentAction, CheckResult

# Zero-width spaces, joiners, BOM, and bidi override/isolate characters
ZERO_WIDTH_AND_BIDI_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")

# URL percent-encoding pattern
URL_PERCENT_RE = re.compile(r"%[0-9a-fA-F]{2}")

# Candidate base64 token pattern (at least 8 chars, padding allowed)
BASE64_TOKEN_RE = re.compile(r"\b[A-Za-z0-9+/]{8,}={0,2}\b")

# Candidate hex string pattern (at least 8 hex digits, even length)
HEX_TOKEN_RE = re.compile(r"\b(?:0x)?([0-9a-fA-F]{8,})\b")


def _is_printable_text(b: bytes) -> bool:
    """Return True if bytes represent plausible readable text."""
    try:
        text = b.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if not text:
        return False
    printable_count = sum(1 for c in text if c.isprintable() or c in "\r\n\t")
    return (printable_count / len(text)) >= 0.85


def _decode_base64_match(match: re.Match[str]) -> str:
    raw = match.group(0)
    # Require length % 4 == 0 or pad it
    pad_needed = (4 - len(raw) % 4) % 4
    padded = raw + ("=" * pad_needed)
    try:
        decoded_bytes = base64.b64decode(padded, validate=True)
        if _is_printable_text(decoded_bytes):
            return decoded_bytes.decode("utf-8")
    except (binascii.Error, ValueError):
        pass
    return raw


def _decode_hex_match(match: re.Match[str]) -> str:
    hex_str = match.group(1)
    if len(hex_str) % 2 != 0:
        return match.group(0)
    try:
        decoded_bytes = bytes.fromhex(hex_str)
        if _is_printable_text(decoded_bytes):
            return decoded_bytes.decode("utf-8")
    except (binascii.Error, ValueError):
        pass
    return match.group(0)


def normalize_string(s: str, transforms: set[str], key: str | None = None) -> str:
    current = s

    # 1. Unicode NFKC
    nfkc = unicodedata.normalize("NFKC", current)
    if nfkc != current:
        transforms.add("unicode_nfkc")
        current = nfkc

    # 2. Strip zero-width / bidi control chars
    stripped = ZERO_WIDTH_AND_BIDI_RE.sub("", current)
    if stripped != current:
        transforms.add("strip_zero_width_bidi")
        current = stripped

    # 3. URL-decode (up to 2 rounds)
    for round_num in (1, 2):
        if URL_PERCENT_RE.search(current):
            unquoted = urllib.parse.unquote(current)
            if unquoted != current:
                transforms.add(f"url_decode_round_{round_num}")
                current = unquoted
            else:
                break
        else:
            break

    # 4. Detect and decode base64 / hex blobs
    # Base64 check
    if BASE64_TOKEN_RE.search(current):
        b64_decoded = BASE64_TOKEN_RE.sub(_decode_base64_match, current)
        if b64_decoded != current:
            transforms.add("base64_decode")
            current = b64_decoded

    # Hex check
    if HEX_TOKEN_RE.search(current):
        hex_decoded = HEX_TOKEN_RE.sub(_decode_hex_match, current)
        if hex_decoded != current:
            transforms.add("hex_decode")
            current = hex_decoded

    # 5. Canonicalize paths (mixed separators, repeated slashes, dot-dot traversals)
    is_path_like = (
        (key is not None and key.lower() in ("path", "file", "filename", "filepath", "dir", "directory", "folder", "src", "dest", "source", "target"))
        or (not any(c.isspace() for c in current.strip()) and (any(sep in current for sep in ("/", "\\")) or current.startswith(".") or ".." in current))
    )
    if is_path_like:
        # Standardize separators
        unified = current.replace("\\", "/")
        # Collapse multiple slashes while preserving leading slash if absolute
        collapsed = re.sub(r"/+", "/", unified)
        # Normalize .. and .
        # Avoid breaking URLs like http:// or mailto:
        if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", collapsed):
            norm = posixpath.normpath(collapsed)
            if norm != current:
                transforms.add("canonicalize_path")
                current = norm

    return current


def normalize_params(obj: Any, transforms: set[str], key: str | None = None) -> Any:
    if isinstance(obj, str):
        return normalize_string(obj, transforms, key=key)
    elif isinstance(obj, dict):
        return {k: normalize_params(v, transforms, key=str(k)) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [normalize_params(v, transforms, key=key) for v in obj]
    elif isinstance(obj, tuple):
        return tuple(normalize_params(v, transforms, key=key) for v in obj)
    return obj


@register_check
class NormalizerCheck(Check):
    name = "normalizer"
    stage = 1
    dimension = "safe"

    def run(self, action: AgentAction) -> CheckResult:
        transforms: set[str] = set()
        normalized = normalize_params(action.params, transforms)
        applied = sorted(list(transforms))

        action.context["normalized_params"] = normalized
        action.context["transforms_applied"] = applied

        return self.ok(
            f"Normalized parameters with {len(applied)} transforms applied.",
            transforms=applied,
            applied_count=len(applied),
        )
