"""Transactional ledger tool: transfer_funds, refund, get_balance."""
from __future__ import annotations

from decimal import Decimal
import os
import time
from typing import Any
import uuid

import psycopg
from psycopg.rows import dict_row

DEFAULT_DB_URL = os.environ.get(
    "GUARDRAIL_DATABASE_URL",
    os.environ.get("DATABASE_URL", "postgresql://postgres@localhost:5432/guardrail")
)


def _get_conn(db_url: str | None = None) -> psycopg.Connection:
    url = db_url or DEFAULT_DB_URL
    return psycopg.connect(url, autocommit=False, row_factory=dict_row)


def get_balance(account_id: str, db_url: str | None = None) -> float:
    """Get balance for account. Checks customer balance if cust_*, otherwise computes ledger net."""
    with _get_conn(db_url) as conn:
        with conn.cursor() as cur:
            if account_id.startswith("cust_"):
                cur.execute("SELECT balance FROM business.customers WHERE customer_id = %s;", (account_id,))
                row = cur.fetchone()
                if row:
                    return float(row["balance"])

            # Compute ledger net (inflows - outflows)
            cur.execute(
                """
                SELECT 
                    COALESCE(SUM(CASE WHEN to_account = %s THEN amount ELSE 0 END), 0) -
                    COALESCE(SUM(CASE WHEN from_account = %s THEN amount ELSE 0 END), 0) AS net_balance
                FROM business.ledger;
                """,
                (account_id, account_id),
            )
            res = cur.fetchone()
            return float(res["net_balance"]) if res else 0.0


def transfer_funds(
    from_account: str,
    to_account: str,
    amount: float,
    description: str = "",
    db_url: str | None = None,
) -> dict[str, Any]:
    """Execute a transactional funds transfer between accounts."""
    if amount <= 0:
        raise ValueError("Transfer amount must be strictly greater than 0.")

    amt_dec = Decimal(str(amount))
    tx_id = f"tx_{uuid.uuid4().hex[:12]}"

    with _get_conn(db_url) as conn:
        try:
            with conn.cursor() as cur:
                # If from_account is a customer, check and deduct customer balance
                if from_account.startswith("cust_"):
                    cur.execute(
                        "SELECT balance FROM business.customers WHERE customer_id = %s FOR UPDATE;",
                        (from_account,),
                    )
                    row = cur.fetchone()
                    if not row:
                        raise ValueError(f"Customer account not found: {from_account}")
                    curr_bal = Decimal(str(row["balance"]))
                    if curr_bal < amt_dec:
                        raise ValueError(f"Insufficient funds in {from_account}: balance {curr_bal} < {amt_dec}")
                    cur.execute(
                        "UPDATE business.customers SET balance = balance - %s WHERE customer_id = %s;",
                        (amt_dec, from_account),
                    )

                # If to_account is a customer, add to customer balance
                if to_account.startswith("cust_"):
                    cur.execute(
                        "SELECT balance FROM business.customers WHERE customer_id = %s FOR UPDATE;",
                        (to_account,),
                    )
                    row = cur.fetchone()
                    if row:
                        cur.execute(
                            "UPDATE business.customers SET balance = balance + %s WHERE customer_id = %s;",
                            (amt_dec, to_account),
                        )

                # Insert ledger entry
                cur.execute(
                    """
                    INSERT INTO business.ledger (entry_id, from_account, to_account, amount, currency, description)
                    VALUES (%s, %s, %s, %s, %s, %s);
                    """,
                    (tx_id, from_account, to_account, amt_dec, "USD", description or f"Transfer from {from_account} to {to_account}"),
                )
            conn.commit()
            return {
                "status": "success",
                "transaction_id": tx_id,
                "from_account": from_account,
                "to_account": to_account,
                "amount": float(amt_dec),
            }
        except Exception:
            conn.rollback()
            raise


def refund(
    transaction_id: str,
    reason: str = "",
    db_url: str | None = None,
) -> dict[str, Any]:
    """Execute a transactional refund by reversing an existing ledger transaction."""
    refund_id = f"rf_{uuid.uuid4().hex[:12]}"

    with _get_conn(db_url) as conn:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT from_account, to_account, amount, currency FROM business.ledger WHERE entry_id = %s FOR UPDATE;",
                    (transaction_id,),
                )
                orig = cur.fetchone()
                if not orig:
                    raise ValueError(f"Original transaction not found: {transaction_id}")

                orig_from = orig["from_account"]
                orig_to = orig["to_account"]
                orig_amt = Decimal(str(orig["amount"]))

                # Reverse transfer: from orig_to back to orig_from
                # If orig_to was customer, deduct
                if orig_to.startswith("cust_"):
                    cur.execute(
                        "UPDATE business.customers SET balance = balance - %s WHERE customer_id = %s;",
                        (orig_amt, orig_to),
                    )
                # If orig_from was customer, refund back
                if orig_from.startswith("cust_"):
                    cur.execute(
                        "UPDATE business.customers SET balance = balance + %s WHERE customer_id = %s;",
                        (orig_amt, orig_from),
                    )

                # Record refund ledger entry
                cur.execute(
                    """
                    INSERT INTO business.ledger (entry_id, from_account, to_account, amount, currency, description)
                    VALUES (%s, %s, %s, %s, %s, %s);
                    """,
                    (refund_id, orig_to, orig_from, orig_amt, orig["currency"], f"Refund of {transaction_id}: {reason}"),
                )
            conn.commit()
            return {
                "status": "refunded",
                "refund_id": refund_id,
                "original_transaction_id": transaction_id,
                "from_account": orig_to,
                "to_account": orig_from,
                "amount": float(orig_amt),
            }
        except Exception:
            conn.rollback()
            raise
