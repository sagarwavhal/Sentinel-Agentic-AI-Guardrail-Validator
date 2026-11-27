"""Audit log. Protocol + SQLite & Postgres impls."""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from typing import Any, Optional, Protocol

from guardrail.core.models import Verdict

logger = logging.getLogger(__name__)


class AuditStore(Protocol):
    def record(self, payload: dict, verdict: Verdict) -> None: ...
    def recent(self, limit: int = 50) -> list[dict]: ...
    def close(self) -> None: ...


class SQLiteAuditStore:
    def __init__(self, path: str):
        self.path = path
        with self._conn() as c:
            c.execute(
                """CREATE TABLE IF NOT EXISTS audit_log (
                    request_id TEXT PRIMARY KEY, ts REAL, agent_id TEXT, role TEXT, tool TEXT,
                    decision TEXT, policy_version TEXT, latency_ms REAL,
                    payload_json TEXT, verdict_json TEXT)"""
            )

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def record(self, payload: dict, verdict: Verdict) -> None:
        g = payload.get
        with self._conn() as c:
            c.execute(
                "INSERT INTO audit_log VALUES (?,?,?,?,?,?,?,?,?,?)",
                (verdict.request_id, time.time(), g("agent_id"), g("role"), g("tool"),
                 verdict.decision.value, verdict.policy_version, verdict.latency_ms,
                 json.dumps(payload, default=str), verdict.model_dump_json()),
            )

    def recent(self, limit: int = 50) -> list[dict]:
        with self._conn() as c:
            c.row_factory = sqlite3.Row
            rows = c.execute("SELECT * FROM audit_log ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        pass


class PostgresAuditStore:
    """Postgres-backed audit store using psycopg v3 connection pool."""

    def __init__(self, conninfo: str, min_size: int = 1, max_size: int = 10):
        import psycopg
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
        from guardrail.storage.postgres_pool import normalize_db_url

        self.conninfo = normalize_db_url(conninfo) or conninfo
        self.pool = ConnectionPool(
            conninfo=self.conninfo,
            min_size=min_size,
            max_size=max_size,
            kwargs={"autocommit": True},
            open=True,
        )
        self._dict_row = dict_row
        self._init_schema()


    def _init_schema(self) -> None:
        with self.pool.connection() as conn:
            conn.execute("CREATE SCHEMA IF NOT EXISTS guardrail;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS guardrail.audit (
                    request_id VARCHAR(64) PRIMARY KEY,
                    ts DOUBLE PRECISION NOT NULL,
                    agent_id VARCHAR(128),
                    role VARCHAR(64),
                    tool VARCHAR(128),
                    decision VARCHAR(32) NOT NULL,
                    policy_version VARCHAR(32),
                    latency_ms DOUBLE PRECISION,
                    payload_json JSONB,
                    verdict_json JSONB
                );
                CREATE INDEX IF NOT EXISTS idx_audit_agent_id ON guardrail.audit (agent_id);
                CREATE INDEX IF NOT EXISTS idx_audit_decision ON guardrail.audit (decision);
                CREATE INDEX IF NOT EXISTS idx_audit_ts ON guardrail.audit (ts DESC);
                """
            )

    def record(self, payload: dict, verdict: Verdict) -> None:
        g = payload.get
        with self.pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO guardrail.audit (
                    request_id, ts, agent_id, role, tool, decision, policy_version, latency_ms, payload_json, verdict_json
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                ) ON CONFLICT (request_id) DO UPDATE SET
                    decision = EXCLUDED.decision,
                    verdict_json = EXCLUDED.verdict_json,
                    latency_ms = EXCLUDED.latency_ms;
                """,
                (
                    verdict.request_id,
                    time.time(),
                    g("agent_id"),
                    g("role"),
                    g("tool"),
                    verdict.decision.value,
                    verdict.policy_version,
                    verdict.latency_ms,
                    json.dumps(payload, default=str),
                    verdict.model_dump_json(),
                ),
            )

    def recent(self, limit: int = 50) -> list[dict]:
        with self.pool.connection() as conn:
            with conn.cursor(row_factory=self._dict_row) as cur:
                rows = cur.execute(
                    "SELECT * FROM guardrail.audit ORDER BY ts DESC LIMIT %s",
                    (limit,),
                ).fetchall()
                return [dict(r) for r in rows]

    def close(self) -> None:
        try:
            self.pool.close()
        except Exception:
            pass


class NullAuditStore:
    def record(self, payload: dict, verdict: Verdict) -> None: ...
    def recent(self, limit: int = 50) -> list[dict]:
        return []
    def close(self) -> None: ...


def build_audit_store(settings: Any) -> AuditStore:
    """Build PostgresAuditStore if configured/available, otherwise fallback to SQLiteAuditStore."""
    backend = getattr(settings, "audit_backend", "auto").lower()
    db_url = getattr(settings, "database_url", "")
    db_path = getattr(settings, "db_path", "guardrail_audit.db")

    if backend in ("postgres", "auto") and db_url:
        from guardrail.storage.postgres_pool import normalize_db_url
        clean_url = normalize_db_url(db_url) or db_url
        try:
            # Test connection
            import psycopg
            conn_test = psycopg.connect(clean_url, connect_timeout=3)
            conn_test.close()
            logger.info("Using PostgresAuditStore with %s", clean_url)
            return PostgresAuditStore(clean_url)
        except Exception as e:
            if backend == "postgres":
                logger.error("Failed to connect to Postgres for audit log: %s", e)
                raise

            logger.warning("Postgres unavailable (%s); falling back to SQLiteAuditStore at %s", e, db_path)

    return SQLiteAuditStore(db_path)
