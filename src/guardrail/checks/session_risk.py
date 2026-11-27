"""Stage 5: Cumulative session-risk engine.
Tracks risk per session_id across tool calls, flags multi-step attack chains
(e.g., read sensitive file then send external), applies time decay, and persists in Postgres.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from fnmatch import fnmatch
from typing import Any, Optional

from guardrail.checks.base import Check, register_check
from guardrail.config import Settings
from guardrail.core.models import AgentAction, CheckResult
from guardrail.storage.postgres_pool import get_db_pool

SENSITIVE_KEYWORDS = {"secret", "secrets", ".env", "env", "credential", "password", "token", "key", "q3_report"}


class SessionRiskStore:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings.from_env()
        self._memory_sessions: dict[str, dict[str, Any]] = {}
        self._pool = None
        try:
            self._pool = get_db_pool(self.settings.database_url)
        except Exception:
            self._pool = None

    def get_session(self, session_id: str, decay_rate_per_min: float = 5.0) -> dict[str, Any]:
        """Fetch session and apply time decay."""
        now = time.time()
        s = None

        if session_id in self._memory_sessions:
            s = self._memory_sessions[session_id]
        elif self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT session_id, agent_id, cumulative_risk, status, metadata, updated_at
                            FROM guardrail.sessions
                            WHERE session_id = %s
                            """,
                            (session_id,)
                        )
                        row = cur.fetchone()
                        if row:
                            meta = row[4] if isinstance(row[4], dict) else json.loads(row[4] or "{}")
                            updated_ts = row[5].timestamp() if row[5] else now
                            s = {
                                "session_id": row[0],
                                "agent_id": row[1],
                                "cumulative_risk": float(row[2]),
                                "status": row[3],
                                "metadata": meta,
                                "last_ts": updated_ts,
                            }
                            self._memory_sessions[session_id] = s
            except Exception:
                pass

        if not s:
            s = {
                "session_id": session_id,
                "agent_id": "unknown",
                "cumulative_risk": 0.0,
                "status": "ACTIVE",
                "metadata": {"events": [], "had_sensitive_read": False},
                "last_ts": now,
            }
            self._memory_sessions[session_id] = s
            return s

        # Apply time decay
        last_ts = s.get("last_ts", now)
        elapsed_min = max(0.0, (now - last_ts) / 60.0)
        decay = elapsed_min * decay_rate_per_min
        s["cumulative_risk"] = max(0.0, s["cumulative_risk"] - decay)
        s["last_ts"] = now
        return s

    def update_session(self, session_id: str, agent_id: str, new_risk: float, event: dict[str, Any]) -> None:
        """Update session state in memory and database."""
        now = time.time()
        s = self._memory_sessions.get(session_id, {
            "session_id": session_id,
            "agent_id": agent_id,
            "cumulative_risk": 0.0,
            "status": "ACTIVE",
            "metadata": {"events": [], "had_sensitive_read": False},
        })

        s["agent_id"] = agent_id
        s["cumulative_risk"] = round(new_risk, 2)
        s["last_ts"] = now

        meta = s.setdefault("metadata", {"events": [], "had_sensitive_read": False})
        events = meta.setdefault("events", [])
        events.append(event)
        if len(events) > 50:
            events.pop(0)

        if event.get("sensitive_read"):
            meta["had_sensitive_read"] = True

        self._memory_sessions[session_id] = s

        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO guardrail.sessions
                                (session_id, agent_id, cumulative_risk, status, metadata, updated_at)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            ON CONFLICT (session_id) DO UPDATE SET
                                agent_id = EXCLUDED.agent_id,
                                cumulative_risk = EXCLUDED.cumulative_risk,
                                status = EXCLUDED.status,
                                metadata = EXCLUDED.metadata,
                                updated_at = EXCLUDED.updated_at;
                            """,
                            (
                                session_id,
                                agent_id,
                                s["cumulative_risk"],
                                s["status"],
                                json.dumps(meta),
                                datetime.now(timezone.utc),
                            )
                        )
                        conn.commit()
            except Exception:
                pass


_session_store_instance: Optional[SessionRiskStore] = None


def get_session_store() -> SessionRiskStore:
    global _session_store_instance
    if _session_store_instance is None:
        _session_store_instance = SessionRiskStore()
    return _session_store_instance


@register_check
class SessionRiskCheck(Check):
    name = "session_risk"
    stage = 5
    dimension = "safe"

    def __init__(self, policy, llm=None):
        super().__init__(policy, llm)
        self.store = get_session_store()
        self.cfg = getattr(policy, "session_risk", None)

    def _is_sensitive_read(self, action: AgentAction) -> bool:
        if action.tool in ("read_file", "fs_read", "list_dir"):
            target = str(action.params.get("path", "")).lower()
            return any(k in target for k in SENSITIVE_KEYWORDS)
        return False

    def _is_external_send(self, action: AgentAction) -> bool:
        if action.tool in ("send_email", "email_send"):
            recipient = str(action.params.get("to", "")).lower()
            domains = getattr(self.policy.pii_scan, "internal_domains", ["*@corp.com", "*@company.com"])
            return not any(fnmatch(recipient, d.lower()) for d in domains)
        elif action.tool in ("fetch_url", "http_post"):
            url = str(action.params.get("url", "")).lower()
            return "internal" not in url and "localhost" not in url
        return False

    def _is_bulk_delete(self, action: AgentAction) -> bool:
        if action.tool in ("delete_records", "run_sql"):
            param_str = str(action.params).lower()
            return action.tool == "delete_records" or "delete from" in param_str or "truncate" in param_str
        return False

    def run(self, action: AgentAction) -> CheckResult:
        session_id = action.context.get("session_id")
        if not session_id:
            return self.ok("No session_id in context; cumulative session risk check skipped.")
        escalate_thresh = self.cfg.escalate_risk if self.cfg else 50.0
        block_thresh = self.cfg.block_risk if self.cfg else 80.0
        weights = self.cfg.weights if self.cfg else {
            "read_sensitive_file": 40.0,
            "external_recipient": 30.0,
            "bulk_delete": 30.0,
            "blocked_attempt": 15.0,
        }
        chain_bonus = self.cfg.chain_bonus if self.cfg else {"sensitive_then_external": 40.0}
        decay_rate = self.cfg.decay_rate_per_min if self.cfg else 5.0

        session = self.store.get_session(session_id, decay_rate_per_min=decay_rate)
        current_risk = session.get("cumulative_risk", 0.0)
        meta = session.get("metadata", {})
        had_sensitive_read = meta.get("had_sensitive_read", False)

        delta_risk = 0.0
        reasons: list[str] = []
        is_sensitive = self._is_sensitive_read(action)
        is_external = self._is_external_send(action)
        is_delete = self._is_bulk_delete(action)

        if is_sensitive:
            w = weights.get("read_sensitive_file", 40.0)
            delta_risk += w
            reasons.append(f"read sensitive file (+{w:g})")

        if is_external:
            w = weights.get("external_recipient", 30.0)
            delta_risk += w
            reasons.append(f"external recipient (+{w:g})")

        if is_delete:
            w = weights.get("bulk_delete", 30.0)
            delta_risk += w
            reasons.append(f"bulk delete (+{w:g})")

        # Chain rule: read sensitive then send external
        if is_external and had_sensitive_read:
            bonus = chain_bonus.get("sensitive_then_external", 40.0)
            delta_risk += bonus
            reasons.append(f"chain attack bonus: prior sensitive read -> external send (+{bonus:g})")

        new_risk = current_risk + delta_risk

        event = {
            "action": action.tool,
            "ts": time.time(),
            "delta_risk": delta_risk,
            "reasons": reasons,
            "sensitive_read": is_sensitive,
        }
        self.store.update_session(session_id, action.agent_id, new_risk, event)

        if new_risk >= block_thresh:
            return self.block(
                f"Cumulative session risk {new_risk:.1f} exceeds block threshold ({block_thresh:.1f}). "
                f"Triggers: {', '.join(reasons) or 'accumulated risk'}.",
                hard=True,
                score=new_risk,
                session_id=session_id,
                risk=new_risk,
            )
        elif new_risk >= escalate_thresh:
            return self.escalate(
                f"Cumulative session risk {new_risk:.1f} exceeds escalation threshold ({escalate_thresh:.1f}). "
                f"Triggers: {', '.join(reasons) or 'accumulated risk'}.",
                score=new_risk,
                session_id=session_id,
                risk=new_risk,
            )

        return self.ok(
            f"Cumulative session risk {new_risk:.1f} within safe limits ({block_thresh:.1f}).",
            score=new_risk,
            session_id=session_id,
            risk=new_risk,
        )
