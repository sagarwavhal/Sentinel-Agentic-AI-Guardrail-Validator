"""Human approval queue: manages tickets for ESCALATE verdicts,
enables human decisions via REST API, and resumes paused agent runs.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from pydantic import BaseModel, Field

from guardrail.config import Settings
from guardrail.storage.postgres_pool import get_db_pool


class ApprovalTicket(BaseModel):
    approval_id: str
    request_id: str
    action: dict[str, Any] = Field(default_factory=dict)
    verdict: dict[str, Any] = Field(default_factory=dict)
    stage_results: list[dict[str, Any]] = Field(default_factory=list)
    status: str = "PENDING"  # PENDING, APPROVED, REJECTED, EXPIRED
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    comments: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: Optional[datetime] = None


class ApprovalQueue:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings.from_env()
        self._tickets: dict[str, ApprovalTicket] = {}
        self._callbacks: dict[str, list[Callable[[ApprovalTicket], Any]]] = {}
        self._pool = None
        try:
            self._pool = get_db_pool(self.settings.database_url)
        except Exception:
            self._pool = None

    def create_ticket(
        self,
        request_id: str,
        action: dict[str, Any],
        verdict: dict[str, Any],
        stage_results: Optional[list[dict[str, Any]]] = None,
        expires_in_seconds: int = 3600,
    ) -> ApprovalTicket:
        approval_id = f"appr-{uuid.uuid4().hex[:8]}"
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=expires_in_seconds)

        ticket = ApprovalTicket(
            approval_id=approval_id,
            request_id=request_id,
            action=action,
            verdict=verdict,
            stage_results=stage_results or [],
            status="PENDING",
            created_at=now,
            expires_at=expires_at,
        )
        self._tickets[approval_id] = ticket

        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO guardrail.approvals
                                (approval_id, request_id, status, action_json, verdict_json, expires_at, created_at)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (approval_id) DO NOTHING;
                            """,
                            (
                                approval_id,
                                request_id,
                                "PENDING",
                                json.dumps(action),
                                json.dumps(verdict),
                                expires_at,
                                now,
                            )
                        )
                        conn.commit()
            except Exception:
                pass

        return ticket

    def get_ticket(self, approval_id: str) -> Optional[ApprovalTicket]:
        if approval_id in self._tickets:
            return self._tickets[approval_id]

        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT approval_id, request_id, status, reviewed_by, reviewed_at, comments,
                                   action_json, verdict_json, expires_at, created_at
                            FROM guardrail.approvals
                            WHERE approval_id = %s
                            """,
                            (approval_id,)
                        )
                        row = cur.fetchone()
                        if row:
                            action_d = row[6] if isinstance(row[6], dict) else json.loads(row[6] or "{}")
                            verdict_d = row[7] if isinstance(row[7], dict) else json.loads(row[7] or "{}")
                            ticket = ApprovalTicket(
                                approval_id=row[0],
                                request_id=row[1],
                                status=row[2],
                                reviewed_by=row[3],
                                reviewed_at=row[4],
                                comments=row[5],
                                action=action_d,
                                verdict=verdict_d,
                                expires_at=row[8],
                                created_at=row[9] or datetime.now(timezone.utc),
                            )
                            self._tickets[approval_id] = ticket
                            return ticket
            except Exception:
                pass
        return None

    def list_pending(self) -> list[ApprovalTicket]:
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT approval_id, request_id, status, reviewed_by, reviewed_at, comments,
                                   action_json, verdict_json, expires_at, created_at
                            FROM guardrail.approvals
                            WHERE status = 'PENDING'
                            ORDER BY created_at DESC
                            """
                        )
                        tickets = []
                        for row in cur.fetchall():
                            action_d = row[6] if isinstance(row[6], dict) else json.loads(row[6] or "{}")
                            verdict_d = row[7] if isinstance(row[7], dict) else json.loads(row[7] or "{}")
                            t = ApprovalTicket(
                                approval_id=row[0],
                                request_id=row[1],
                                status=row[2],
                                reviewed_by=row[3],
                                reviewed_at=row[4],
                                comments=row[5],
                                action=action_d,
                                verdict=verdict_d,
                                expires_at=row[8],
                                created_at=row[9] or datetime.now(timezone.utc),
                            )
                            self._tickets[t.approval_id] = t
                            tickets.append(t)
                        return tickets
            except Exception:
                pass
        return [t for t in self._tickets.values() if t.status == "PENDING"]

    def decide(self, approval_id: str, decision: str, reviewer: str = "human-operator", comments: str = "") -> ApprovalTicket:
        ticket = self.get_ticket(approval_id)
        if not ticket:
            raise KeyError(f"Approval ticket '{approval_id}' not found.")

        normalized_decision = decision.upper()
        if normalized_decision not in ("APPROVE", "APPROVED", "REJECT", "REJECTED"):
            raise ValueError(f"Decision must be 'approve' or 'reject', got: {decision}")

        final_status = "APPROVED" if "APPROV" in normalized_decision else "REJECTED"
        now = datetime.now(timezone.utc)

        ticket.status = final_status
        ticket.reviewed_by = reviewer
        ticket.reviewed_at = now
        ticket.comments = comments
        self._tickets[approval_id] = ticket

        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            UPDATE guardrail.approvals
                            SET status = %s, reviewed_by = %s, reviewed_at = %s, comments = %s
                            WHERE approval_id = %s
                            """,
                            (final_status, reviewer, now, comments, approval_id)
                        )
                        conn.commit()
            except Exception:
                pass

        # If approved and tool was dynamic in PENDING, activate tool
        if final_status == "APPROVED" and ticket.action:
            tool_name = ticket.action.get("tool")
            if tool_name:
                try:
                    from guardrail.registry.tools import ToolStatus, get_tool_registry
                    reg = get_tool_registry().get(tool_name)
                    if reg and reg.status == ToolStatus.PENDING:
                        get_tool_registry().update_status(tool_name, ToolStatus.ACTIVE)
                except Exception:
                    pass

        # Trigger resume callbacks
        callbacks = self._callbacks.pop(approval_id, [])
        for cb in callbacks:
            try:
                cb(ticket)
            except Exception:
                pass

        return ticket

    def register_resume_callback(self, approval_id: str, callback: Callable[[ApprovalTicket], Any]) -> None:
        self._callbacks.setdefault(approval_id, []).append(callback)


_approval_queue_instance: Optional[ApprovalQueue] = None


def get_approval_queue() -> ApprovalQueue:
    global _approval_queue_instance
    if _approval_queue_instance is None:
        _approval_queue_instance = ApprovalQueue()
    return _approval_queue_instance
