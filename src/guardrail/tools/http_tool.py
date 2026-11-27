"""HTTP tool: requests with domain allowlist enforcement using httpx."""
from __future__ import annotations

import os
from urllib.parse import urlparse
from typing import Any

import httpx

DEFAULT_ALLOWLIST = [
    "api.internal.corp",
    "httpbin.org",
    "localhost",
    "127.0.0.1",
    "example.com",
    "aisuite.cirrascale.com",
]


def get_allowed_domains() -> list[str]:
    raw = os.environ.get("GUARDRAIL_HTTP_ALLOWLIST")
    if raw:
        return [d.strip().lower() for d in raw.split(",") if d.strip()]
    return DEFAULT_ALLOWLIST


def fetch_url(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: str | None = None,
    timeout: float = 10.0,
    allowlist: list[str] | None = None,
) -> dict[str, Any]:
    """Execute HTTP request if domain is allowlisted."""
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()

    allowed = [d.lower() for d in (allowlist or get_allowed_domains())]
    if hostname not in allowed:
        raise PermissionError(f"HTTP request blocked: domain '{hostname}' is not in allowed domains: {allowed}")

    with httpx.Client(timeout=timeout) as client:
        resp = client.request(
            method=method.upper(),
            url=url,
            headers=headers,
            content=body.encode("utf-8") if body else None,
        )
        return {
            "status_code": resp.status_code,
            "headers": dict(resp.headers),
            "text": resp.text,
            "url": str(resp.url),
        }
