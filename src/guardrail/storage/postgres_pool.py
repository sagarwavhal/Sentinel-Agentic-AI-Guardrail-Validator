"""Shared PostgreSQL connection pool manager for guardrail services."""
from __future__ import annotations

import os
from typing import Optional

_global_pool = None


def normalize_db_url(url: Optional[str]) -> Optional[str]:
    """Strip SQLAlchemy / Alembic driver prefixes for native psycopg v3 compatibility."""
    if not url:
        return url
    for prefix in ("postgresql+psycopg://", "postgresql+psycopg2://", "postgres+psycopg://"):
        if url.startswith(prefix):
            return "postgresql://" + url[len(prefix):]
    return url


def get_db_pool(conninfo: Optional[str] = None):
    global _global_pool
    if _global_pool is not None:
        return _global_pool

    raw_url = conninfo or os.getenv("GUARDRAIL_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not raw_url:
        return None

    url = normalize_db_url(raw_url)

    try:
        from psycopg_pool import ConnectionPool
        _global_pool = ConnectionPool(
            conninfo=url,
            min_size=1,
            max_size=10,
            kwargs={"autocommit": True},
            open=True,
        )
        return _global_pool
    except Exception:
        return None



def close_db_pool():
    global _global_pool
    if _global_pool is not None:
        try:
            _global_pool.close()
        except Exception:
            pass
        _global_pool = None
