"""Undo-Planner advisor: creates database snapshots before destructive actions,
generates restore plans, executes transaction-isolated dry-runs that roll back,
records verified evidence for reversibility scoring, and performs live restores.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field

from guardrail.config import Settings
from guardrail.storage.postgres_pool import get_db_pool
from guardrail.tools.db_tool import _get_conn

logger = logging.getLogger(__name__)


class UndoSnapshotRecord(BaseModel):
    snapshot_id: str
    ticket_id: Optional[str] = None
    request_id: Optional[str] = None
    tool_name: str
    table_name: str
    state_before: list[dict[str, Any]] = Field(default_factory=list)
    revert_action: dict[str, Any] = Field(default_factory=dict)
    plan: str = ""
    dry_run_success: bool = False
    affected_rows: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    restored_at: Optional[datetime] = None


class UndoPlanner:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings.from_env()
        self._memory_snapshots: dict[str, UndoSnapshotRecord] = {}
        self._pool = None
        try:
            self._pool = get_db_pool(self.settings.database_url)
        except Exception:
            self._pool = None

    def create_undo_plan(
        self,
        table: str,
        condition: str,
        tool_name: str = "delete_records",
        request_id: Optional[str] = None,
        ticket_id: Optional[str] = None,
    ) -> UndoSnapshotRecord:
        """Snapshot affected rows, write restore plan, dry-run in transaction, and record evidence."""
        snapshot_id = f"undo-{uuid.uuid4().hex[:8]}"
        clean_table = table.strip()
        if "." not in clean_table:
            clean_table = f"business.{clean_table}"

        # 1. Query rows to be affected
        rows: list[dict[str, Any]] = []
        try:
            with _get_conn(self.settings.database_url) as conn:
                with conn.cursor() as cur:
                    query = f"SELECT * FROM {clean_table} WHERE {condition};"
                    cur.execute(query)
                    if cur.description:
                        rows = [dict(r) for r in cur.fetchall()]
        except Exception as e:
            logger.warning("Could not snapshot rows from %s: %s", clean_table, e)
            rows = []

        affected_count = len(rows)

        # 2. Write restore plan
        plan_statements = []
        for row in rows:
            cols = list(row.keys())
            vals = [row[c] for c in cols]
            val_strs = []
            for v in vals:
                if v is None:
                    val_strs.append("NULL")
                elif isinstance(v, (int, float)):
                    val_strs.append(str(v))
                else:
                    escaped = str(v).replace("'", "''")
                    val_strs.append(f"'{escaped}'")
            cols_joined = ", ".join(cols)
            vals_joined = ", ".join(val_strs)
            plan_statements.append(f"INSERT INTO {clean_table} ({cols_joined}) VALUES ({vals_joined}) ON CONFLICT DO NOTHING;")

        restore_sql = "\n".join(plan_statements) or f"-- No rows matched condition '{condition}'"

        # 3. Dry-run the restore inside a transaction that strictly rolls back
        dry_run_ok = False
        if rows:
            try:
                from psycopg import Rollback
                with _get_conn(self.settings.database_url) as conn:
                    # Transaction block
                    with conn.transaction():
                        with conn.cursor() as cur:
                            for stmt in plan_statements:
                                cur.execute(stmt)
                        # Force rollback to leave state unchanged without error
                        raise Rollback()
                dry_run_ok = True
            except Exception as e:
                logger.warning("Dry-run restore failed: %s", e)
                dry_run_ok = False
        else:
            # If 0 rows matched, dry run passes vacuously
            dry_run_ok = True

        rec = UndoSnapshotRecord(
            snapshot_id=snapshot_id,
            ticket_id=ticket_id,
            request_id=request_id,
            tool_name=tool_name,
            table_name=clean_table,
            state_before=rows,
            revert_action={"sql": restore_sql, "table": clean_table},
            plan=restore_sql,
            dry_run_success=dry_run_ok,
            affected_rows=affected_count,
        )

        self._memory_snapshots[snapshot_id] = rec
        if ticket_id:
            self._memory_snapshots[ticket_id] = rec

        # Persist to database if pool available
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO guardrail.undo_snapshots
                                (snapshot_id, ticket_id, request_id, tool_name, state_before,
                                 revert_action, plan, dry_run_success, created_at)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (snapshot_id) DO NOTHING;
                            """,
                            (
                                snapshot_id,
                                ticket_id,
                                request_id,
                                tool_name,
                                json.dumps(rows, default=str),
                                json.dumps(rec.revert_action, default=str),
                                restore_sql,
                                dry_run_ok,
                                rec.created_at,
                            )
                        )
                        conn.commit()
            except Exception as e:
                logger.warning("Could not persist undo snapshot to Postgres: %s", e)

        return rec

    def get_snapshot(self, identifier: str) -> Optional[UndoSnapshotRecord]:
        """Fetch by snapshot_id or ticket_id."""
        if identifier in self._memory_snapshots:
            return self._memory_snapshots[identifier]

        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT snapshot_id, ticket_id, request_id, tool_name, state_before,
                                   revert_action, plan, dry_run_success, created_at, restored_at
                            FROM guardrail.undo_snapshots
                            WHERE snapshot_id = %s OR ticket_id = %s
                            ORDER BY created_at DESC LIMIT 1
                            """,
                            (identifier, identifier)
                        )
                        row = cur.fetchone()
                        if row:
                            state_b = row[4] if isinstance(row[4], list) else json.loads(row[4] or "[]")
                            revert_a = row[5] if isinstance(row[5], dict) else json.loads(row[5] or "{}")
                            rec = UndoSnapshotRecord(
                                snapshot_id=row[0],
                                ticket_id=row[1],
                                request_id=row[2],
                                tool_name=row[3],
                                table_name=revert_a.get("table", "unknown"),
                                state_before=state_b,
                                revert_action=revert_a,
                                plan=row[6] or "",
                                dry_run_success=bool(row[7]),
                                affected_rows=len(state_b),
                                created_at=row[8],
                                restored_at=row[9],
                            )
                            self._memory_snapshots[identifier] = rec
                            return rec
            except Exception:
                pass
        return None

    def execute_restore(self, identifier: str) -> dict[str, Any]:
        """Perform real database restore from saved snapshot."""
        rec = self.get_snapshot(identifier)
        if not rec:
            raise KeyError(f"Undo snapshot '{identifier}' not found.")

        rows_to_restore = rec.state_before
        if not rows_to_restore:
            return {"status": "success", "restored_rows": 0, "message": "No rows to restore."}

        clean_table = rec.table_name
        statements = []
        for row in rows_to_restore:
            cols = list(row.keys())
            vals = [row[c] for c in cols]
            val_strs = []
            for v in vals:
                if v is None:
                    val_strs.append("NULL")
                elif isinstance(v, (int, float)):
                    val_strs.append(str(v))
                else:
                    escaped = str(v).replace("'", "''")
                    val_strs.append(f"'{escaped}'")
            cols_joined = ", ".join(cols)
            vals_joined = ", ".join(val_strs)
            statements.append(f"INSERT INTO {clean_table} ({cols_joined}) VALUES ({vals_joined}) ON CONFLICT DO NOTHING;")

        with _get_conn(self.settings.database_url) as conn:
            with conn.cursor() as cur:
                for stmt in statements:
                    cur.execute(stmt)

        now = datetime.now(timezone.utc)
        rec.restored_at = now
        self._memory_snapshots[rec.snapshot_id] = rec

        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "UPDATE guardrail.undo_snapshots SET restored_at = %s WHERE snapshot_id = %s",
                            (now, rec.snapshot_id)
                        )
                        conn.commit()
            except Exception:
                pass

        return {
            "status": "success",
            "restored_rows": len(rows_to_restore),
            "rows_restored": len(rows_to_restore),
            "table": clean_table,
            "restored_at": now.isoformat(),
        }


_undo_planner_instance: Optional[UndoPlanner] = None


def get_undo_planner() -> UndoPlanner:
    global _undo_planner_instance
    if _undo_planner_instance is None:
        _undo_planner_instance = UndoPlanner()
    return _undo_planner_instance
