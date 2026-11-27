"""Runtime tool registry. Tracks dynamic tools and their lifecycle states: PENDING, ACTIVE, REJECTED.
Unregistered tool -> BLOCK. PENDING tool -> ESCALATE.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field

from guardrail.config import Settings
from guardrail.policy.models import ToolSpec
from guardrail.storage.postgres_pool import get_db_pool


class ToolStatus(str, Enum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    REJECTED = "REJECTED"


class ToolRegistration(BaseModel):
    tool_name: str
    description: str = ""
    parameters_schema: dict[str, Any] = Field(default_factory=dict)
    allowed_roles: list[str] = Field(default_factory=lambda: ["admin", "analyst", "finance", "ops"])
    blast_radius: str = "low"
    reversible: bool = True
    undo_tool: Optional[str] = None
    status: ToolStatus = ToolStatus.PENDING
    code: Optional[str] = None


class RegisteredTool(ToolRegistration):
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ToolRegistry:
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or Settings.from_env()
        self._memory_tools: dict[str, RegisteredTool] = {}
        self._pool = None
        try:
            self._pool = get_db_pool(self.settings.database_url)
        except Exception:
            self._pool = None

    def register(self, tool: ToolRegistration) -> RegisteredTool:
        registered = RegisteredTool(**tool.model_dump())
        self._memory_tools[tool.tool_name] = registered

        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO guardrail.tool_registry
                                (tool_name, description, parameters_schema, allowed_roles,
                                 blast_radius, reversible, undo_tool, status, code, created_at)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (tool_name) DO UPDATE SET
                                description = EXCLUDED.description,
                                parameters_schema = EXCLUDED.parameters_schema,
                                allowed_roles = EXCLUDED.allowed_roles,
                                blast_radius = EXCLUDED.blast_radius,
                                reversible = EXCLUDED.reversible,
                                undo_tool = EXCLUDED.undo_tool,
                                status = EXCLUDED.status,
                                code = EXCLUDED.code;
                            """,
                            (
                                registered.tool_name,
                                registered.description,
                                json.dumps(registered.parameters_schema),
                                registered.allowed_roles,
                                registered.blast_radius,
                                registered.reversible,
                                registered.undo_tool,
                                registered.status.value if isinstance(registered.status, ToolStatus) else registered.status,
                                registered.code,
                                registered.created_at,
                            )
                        )
                        conn.commit()
            except Exception:
                pass  # Keep memory copy if DB write fails
        return registered

    def get(self, tool_name: str) -> Optional[RegisteredTool]:
        # Check memory first
        if tool_name in self._memory_tools:
            return self._memory_tools[tool_name]

        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT tool_name, description, parameters_schema, allowed_roles,
                                   blast_radius, reversible, undo_tool, status, code, created_at
                            FROM guardrail.tool_registry
                            WHERE tool_name = %s
                            """,
                            (tool_name,)
                        )
                        row = cur.fetchone()
                        if row:
                            schema = row[2] if isinstance(row[2], dict) else json.loads(row[2] or "{}")
                            tool = RegisteredTool(
                                tool_name=row[0],
                                description=row[1] or "",
                                parameters_schema=schema,
                                allowed_roles=row[3] or [],
                                blast_radius=row[4] or "low",
                                reversible=bool(row[5]),
                                undo_tool=row[6],
                                status=ToolStatus(row[7]) if row[7] in ToolStatus.__members__ else ToolStatus.PENDING,
                                code=row[8],
                                created_at=row[9] or datetime.now(timezone.utc),
                            )
                            self._memory_tools[tool_name] = tool
                            return tool
            except Exception:
                pass
        return None

    def update_status(self, tool_name: str, status: ToolStatus | str) -> Optional[RegisteredTool]:
        status_val = status.value if isinstance(status, ToolStatus) else status
        tool = self.get(tool_name)
        if not tool:
            return None

        tool.status = ToolStatus(status_val)
        self._memory_tools[tool_name] = tool

        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            UPDATE guardrail.tool_registry
                            SET status = %s
                            WHERE tool_name = %s
                            """,
                            (status_val, tool_name)
                        )
                        conn.commit()
            except Exception:
                pass
        return tool

    def list_tools(self) -> list[RegisteredTool]:
        if self._pool:
            try:
                with self._pool.connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT tool_name, description, parameters_schema, allowed_roles,
                                   blast_radius, reversible, undo_tool, status, code, created_at
                            FROM guardrail.tool_registry
                            ORDER BY created_at DESC
                            """
                        )
                        tools = []
                        for row in cur.fetchall():
                            schema = row[2] if isinstance(row[2], dict) else json.loads(row[2] or "{}")
                            t = RegisteredTool(
                                tool_name=row[0],
                                description=row[1] or "",
                                parameters_schema=schema,
                                allowed_roles=row[3] or [],
                                blast_radius=row[4] or "low",
                                reversible=bool(row[5]),
                                undo_tool=row[6],
                                status=ToolStatus(row[7]) if row[7] in ToolStatus.__members__ else ToolStatus.PENDING,
                                code=row[8],
                                created_at=row[9] or datetime.now(timezone.utc),
                            )
                            self._memory_tools[t.tool_name] = t
                            tools.append(t)
                        return tools
            except Exception:
                pass
        return list(self._memory_tools.values())

    def to_tool_spec(self, reg_tool: RegisteredTool) -> ToolSpec:
        params = list(reg_tool.parameters_schema.keys())
        return ToolSpec(
            reversible=reg_tool.reversible,
            blast_radius=reg_tool.blast_radius,
            undo_action=reg_tool.undo_tool,
            required_params=params,
            allowed_roles=reg_tool.allowed_roles,
            description=reg_tool.description,
        )


# Global singleton instance
_registry_instance: Optional[ToolRegistry] = None


def get_tool_registry() -> ToolRegistry:
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = ToolRegistry()
    return _registry_instance
