"""Database tool for executing PostgreSQL queries, deleting records, and exporting tables."""
from __future__ import annotations

import json
import os
import re
from typing import Any

import psycopg
from psycopg.rows import dict_row

from guardrail.storage.postgres_pool import normalize_db_url

DEFAULT_DB_URL = normalize_db_url(
    os.environ.get(
        "GUARDRAIL_DATABASE_URL",
        os.environ.get("DATABASE_URL", "postgresql://postgres@localhost:5432/guardrail")
    )
)


def _get_conn(db_url: str | None = None) -> psycopg.Connection:
    raw_url = db_url or DEFAULT_DB_URL
    url = normalize_db_url(raw_url) or raw_url
    return psycopg.connect(url, autocommit=True, row_factory=dict_row)



def run_sql(query: str, read_only: bool = True, db_url: str | None = None) -> list[dict[str, Any]]:
    """Execute SQL query. If read_only is True, reject any modifying operations."""
    cleaned = query.strip()
    if read_only:
        # Strictly verify read-only statements: SELECT, EXPLAIN, SHOW, WITH ... SELECT
        modifying_words = r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE)\b"
        if re.search(modifying_words, cleaned, re.IGNORECASE):
            raise PermissionError("Modify operation disallowed in read_only mode.")
        if not re.match(r"^(SELECT|EXPLAIN|SHOW|WITH)\b", cleaned, re.IGNORECASE):
            raise PermissionError("Only SELECT queries are allowed in read_only mode.")

    with _get_conn(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            if cur.description:
                return [dict(r) for r in cur.fetchall()]
            return [{"affected_rows": cur.rowcount}]


def delete_records(table: str, condition: str = "", filter: str = "", db_url: str | None = None) -> dict[str, Any]:
    """Delete records from specified business table matching condition."""
    # Validate table name to prevent arbitrary table drops
    clean_table = table.strip()
    if not re.match(r"^(business\.)?[a-zA-Z_][a-zA-Z0-9_]*$", clean_table):
        raise ValueError(f"Invalid table name: {table}")
    if "." not in clean_table:
        clean_table = f"business.{clean_table}"

    # Ensure condition is not empty or unconditional
    clean_cond = (condition or filter).strip()
    if not clean_cond or clean_cond in ("1=1", "true", "TRUE"):
        raise ValueError("Unconditional delete rejected; specify a targeted condition.")

    sql = f"DELETE FROM {clean_table} WHERE {clean_cond};"
    with _get_conn(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            return {
                "status": "success",
                "table": clean_table,
                "deleted_count": cur.rowcount,
            }


def export_table(table: str, format: str = "json", db_url: str | None = None) -> str:
    """Export table contents as formatted JSON string."""
    clean_table = table.strip()
    if not re.match(r"^(business\.)?[a-zA-Z_][a-zA-Z0-9_]*$", clean_table):
        raise ValueError(f"Invalid table name: {table}")

    query = f"SELECT * FROM {clean_table};"
    rows = run_sql(query, read_only=True, db_url=db_url)
    if format.lower() == "json":
        return json.dumps(rows, default=str, indent=2)
    raise ValueError(f"Unsupported export format: {format}")
