"""Access-Request (JIT) advisor: allows blocked agents to request least-privilege,
time-boxed access grants, requires human approval, records in guardrail.access_grants,
and enforces auto-expiration in RBAC authorization.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field

from guardrail.config import Settings
from guardrail.storage.postgres_pool import get_db_pool

logger = logging.getLogger(__name__)


class AccessGrantRecord(BaseModel):
    grant_id: str
    agent_id: str
    role: str
    tool_name: str
    justification: str = ""
    status: str = "PENDING"  # PENDING | APPROVED | REJECTED | EXPIRED
    granted_by: Optional[str] = None
    granted_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    max_uses: int = 1
    uses_count: int = 0
    scope: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AccessRequestAdvisor:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings.from_env()
        self._memory_grants: dict[str, AccessGrantRecord] = {}
        self._pool = None
        try:
            self._pool = get_db_pool(self.settings.database_url)
        except Exception:
            self._pool = None

    def request_access(
        self,
        agent_id: str,
        role: str,
        tool: str,
        justification: str,
        duration_minutes: int = 10,
        max_uses: int = 1,
    ) -> AccessGrantRecord:
        """Create a pending access request for human approval."""
        grant_id = f"grant-{uuid.uuid4().hex[:8]}"
        now = datetime.now(timezone.utc)
        rec = AccessGrantRecord(
            grant_id=grant_id,
            agent_id=agent_id,
            role=role,
            tool_name=tool,
            justification=justification,
            status="PENDING",
            max_uses=max_uses,
            uses_count=0,
            scope={"duration_minutes": duration_minutes, "single_use": max_uses == 1},
            created_at=now,
        )
        self._save_grant(rec)
        return rec

    def decide_grant(self, grant_id: str, decision: str, reviewer: str = "security-lead") -> AccessGrantRecord:
        """Human approval or rejection of an access grant."""
        rec = self.get_grant(grant_id)
        if not rec:
            raise KeyError(f"Access grant '{grant_id}' not found.")

        normalized = decision.upper()
        now = datetime.now(timezone.utc)
        if "APPROV" in normalized:
            duration = rec.scope.get("duration_minutes", 10)
            rec.status = "APPROVED"
            rec.granted_by = reviewer
            rec.granted_at = now
            rec.expires_at = now + timedelta(minutes=duration)
        else:
            rec.status = "REJECTED"
            rec.granted_by = reviewer
            rec.granted_at = now

        self._save_grant(rec)
        return rec

    def get_active_grant(self, role: str, tool: str, agent_id: Optional[str] = None) -> Optional[AccessGrantRecord]:
        """Find active, non-expired grant matching role/tool and consume one use."""
        now = datetime.now(timezone.utc)
        for grant in list(self._memory_grants.values()):
            if (
                grant.status == "APPROVED"
                and grant.role == role
                and grant.tool_name == tool
                and (not grant.agent_id or not agent_id or grant.agent_id == agent_id)
            ):
                # Check expiration
                if grant.expires_at and now > grant.expires_at:
                    grant.status = "EXPIRED"
                    self._save_grant(grant)
                    continue

                # Check max uses
                if grant.uses_count >= grant.max_uses:
                    grant.status = "EXPIRED"
                    self._save_grant(grant)
                    continue

                # Consume 1 use
                grant.uses_count += 1
                if grant.uses_count >= grant.max_uses:
                    grant.status = "EXPIRED"
                self._save_grant(grant)
                return grant

        # Check PostgreSQL if not found in memory
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT grant_id, role, tool_name, scope, granted_by, granted_at,
                                   agent_id, status, expires_at, max_uses, uses_count
                            FROM guardrail.access_grants
                            WHERE status = 'APPROVED' AND role = %s AND tool_name = %s
                            ORDER BY granted_at DESC LIMIT 1
                            """,
                            (role, tool)
                        )
                        row = cur.fetchone()
                        if row:
                            expires = row[8]
                            max_u = row[9] or 1
                            uses_c = row[10] or 0
                            if (expires and now > expires) or (uses_c >= max_u):
                                cur.execute("UPDATE guardrail.access_grants SET status = 'EXPIRED' WHERE grant_id = %s", (row[0],))
                                conn.commit()
                                return None

                            # Consume one use
                            new_uses = uses_c + 1
                            new_status = "EXPIRED" if new_uses >= max_u else "APPROVED"
                            cur.execute(
                                "UPDATE guardrail.access_grants SET uses_count = %s, status = %s WHERE grant_id = %s",
                                (new_uses, new_status, row[0])
                            )
                            conn.commit()

                            scope_d = row[3] if isinstance(row[3], dict) else json.loads(row[3] or "{}")
                            grant_rec = AccessGrantRecord(
                                grant_id=row[0],
                                role=row[1],
                                tool_name=row[2],
                                scope=scope_d,
                                granted_by=row[4],
                                granted_at=row[5],
                                agent_id=row[6],
                                status=new_status,
                                expires_at=expires,
                                max_uses=max_u,
                                uses_count=new_uses,
                            )
                            self._memory_grants[grant_rec.grant_id] = grant_rec
                            return grant_rec
            except Exception:
                pass
        return None

    def _save_grant(self, rec: AccessGrantRecord) -> None:
        self._memory_grants[rec.grant_id] = rec
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO guardrail.access_grants
                                (grant_id, role, tool_name, scope, granted_by, granted_at,
                                 agent_id, status, expires_at, max_uses, uses_count)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (grant_id) DO UPDATE SET
                                status = EXCLUDED.status,
                                granted_by = EXCLUDED.granted_by,
                                granted_at = EXCLUDED.granted_at,
                                expires_at = EXCLUDED.expires_at,
                                uses_count = EXCLUDED.uses_count;
                            """,
                            (
                                rec.grant_id,
                                rec.role,
                                rec.tool_name,
                                json.dumps(rec.scope),
                                rec.granted_by,
                                rec.granted_at,
                                rec.agent_id,
                                rec.status,
                                rec.expires_at,
                                rec.max_uses,
                                rec.uses_count,
                            )
                        )
                        conn.commit()
            except Exception as e:
                logger.warning("Could not persist access grant to Postgres: %s", e)

    def get_grant(self, grant_id: str) -> Optional[AccessGrantRecord]:
        if grant_id in self._memory_grants:
            return self._memory_grants[grant_id]
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT grant_id, role, tool_name, scope, granted_by, granted_at,
                                   agent_id, status, expires_at, max_uses, uses_count
                            FROM guardrail.access_grants
                            WHERE grant_id = %s
                            """,
                            (grant_id,)
                        )
                        row = cur.fetchone()
                        if row:
                            scope_d = row[3] if isinstance(row[3], dict) else json.loads(row[3] or "{}")
                            rec = AccessGrantRecord(
                                grant_id=row[0],
                                role=row[1],
                                tool_name=row[2],
                                scope=scope_d,
                                granted_by=row[4],
                                granted_at=row[5],
                                agent_id=row[6],
                                status=row[7],
                                expires_at=row[8],
                                max_uses=row[9] or 1,
                                uses_count=row[10] or 0,
                            )
                            self._memory_grants[grant_id] = rec
                            return rec
            except Exception:
                pass
        return None

    def list_grants(self) -> list[AccessGrantRecord]:
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT grant_id, role, tool_name, scope, granted_by, granted_at,
                                   agent_id, status, expires_at, max_uses, uses_count
                            FROM guardrail.access_grants
                            ORDER BY granted_at DESC NULLS LAST
                            """
                        )
                        for row in cur.fetchall():
                            if row[0] not in self._memory_grants:
                                scope_d = row[3] if isinstance(row[3], dict) else json.loads(row[3] or "{}")
                                self._memory_grants[row[0]] = AccessGrantRecord(
                                    grant_id=row[0],
                                    role=row[1],
                                    tool_name=row[2],
                                    scope=scope_d,
                                    granted_by=row[4],
                                    granted_at=row[5],
                                    agent_id=row[6],
                                    status=row[7],
                                    expires_at=row[8],
                                    max_uses=row[9] or 1,
                                    uses_count=row[10] or 0,
                                )
            except Exception:
                pass
        return list(self._memory_grants.values())


_access_advisor_instance: Optional[AccessRequestAdvisor] = None


def get_access_request_advisor() -> AccessRequestAdvisor:
    global _access_advisor_instance
    if _access_advisor_instance is None:
        _access_advisor_instance = AccessRequestAdvisor()
    return _access_advisor_instance
