"""Database access. One SQLite connection per request, opened by the API layer."""

import sqlite3
from datetime import datetime

from payments.models import Merchant, Payment, Refund


def _ts(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def get_merchant(conn: sqlite3.Connection, merchant_id: str) -> Merchant | None:
    row = conn.execute(
        "SELECT merchant_id, name, fee_basis_points, payout_account FROM merchants"
        " WHERE merchant_id = ?",
        (merchant_id,),
    ).fetchone()
    return Merchant(*row) if row else None


def get_payment(conn: sqlite3.Connection, payment_id: str) -> Payment | None:
    """Return any payment by id. API code should call auth.load_owned_payment instead."""
    row = conn.execute(
        "SELECT payment_id, merchant_id, amount_minor, currency, status, acquirer_ref,"
        " captured_at FROM payments WHERE payment_id = ?",
        (payment_id,),
    ).fetchone()
    if row is None:
        return None
    return Payment(*row[:6], captured_at=_ts(row[6]))


def payments_between(
    conn: sqlite3.Connection, merchant_id: str, start: datetime, end: datetime
) -> list[Payment]:
    """Captured payments of one merchant with start <= captured_at < end."""
    rows = conn.execute(
        "SELECT payment_id, merchant_id, amount_minor, currency, status, acquirer_ref,"
        " captured_at FROM payments WHERE merchant_id = ? AND captured_at >= ?"
        " AND captured_at < ? ORDER BY captured_at",
        (merchant_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    return [Payment(*r[:6], captured_at=_ts(r[6])) for r in rows]


def refunds_for(conn: sqlite3.Connection, payment_id: str) -> list[Refund]:
    rows = conn.execute(
        "SELECT refund_id, payment_id, amount_minor, created_at, reason FROM refunds"
        " WHERE payment_id = ? ORDER BY created_at",
        (payment_id,),
    ).fetchall()
    return [Refund(r[0], r[1], r[2], datetime.fromisoformat(r[3]), r[4]) for r in rows]


def refunds_between(
    conn: sqlite3.Connection, merchant_id: str, start: datetime, end: datetime
) -> list[Refund]:
    """Refunds on one merchant's payments with start <= created_at < end, in one query."""
    rows = conn.execute(
        "SELECT r.refund_id, r.payment_id, r.amount_minor, r.created_at, r.reason"
        " FROM refunds r JOIN payments p ON p.payment_id = r.payment_id"
        " WHERE p.merchant_id = ? AND r.created_at >= ? AND r.created_at < ?"
        " ORDER BY r.created_at",
        (merchant_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    return [Refund(r[0], r[1], r[2], datetime.fromisoformat(r[3]), r[4]) for r in rows]


def insert_refund(conn: sqlite3.Connection, refund: Refund) -> None:
    conn.execute(
        "INSERT INTO refunds (refund_id, payment_id, amount_minor, created_at, reason)"
        " VALUES (?, ?, ?, ?, ?)",
        (
            refund.refund_id,
            refund.payment_id,
            refund.amount_minor,
            refund.created_at.isoformat(),
            refund.reason,
        ),
    )


def set_payment_status(conn: sqlite3.Connection, payment_id: str, status: str) -> None:
    conn.execute("UPDATE payments SET status = ? WHERE payment_id = ?", (status, payment_id))


def insert_refund_lines(
    conn: sqlite3.Connection, refund_id: str, lines: list[tuple[str, int]]
) -> None:
    """The line items a partial refund covers: (sku, quantity) per line."""
    conn.executemany(
        "INSERT INTO refund_lines (refund_id, sku, quantity) VALUES (?, ?, ?)",
        [(refund_id, sku, quantity) for sku, quantity in lines],
    )


def refund_lines(conn: sqlite3.Connection, refund_id: str) -> list[tuple[str, int]]:
    rows = conn.execute(
        "SELECT sku, quantity FROM refund_lines WHERE refund_id = ? ORDER BY sku", (refund_id,)
    ).fetchall()
    return [(r[0], r[1]) for r in rows]
