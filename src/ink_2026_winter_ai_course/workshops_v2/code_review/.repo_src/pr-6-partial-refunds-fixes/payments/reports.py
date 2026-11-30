"""Monthly statements merchants download from the dashboard."""

import sqlite3
from datetime import date

from payments import db
from payments.fees import merchant_fee
from payments.models import Merchant
from payments.money import format_minor
from payments.settlement import day_bounds

REFUND_LINE_LIMIT = 3  # line items shown per partial refund; the rest are counted


def statement_lines(conn: sqlite3.Connection, merchant: Merchant, day: date) -> list[str]:
    """One line per captured payment: id, amount, fee, net, all formatted for display."""
    start, end = day_bounds(day)
    lines = []
    for p in db.payments_between(conn, merchant.merchant_id, start, end):
        fee = merchant_fee(merchant, p.amount_minor)
        lines.append(
            f"{p.payment_id}  {format_minor(p.amount_minor, p.currency)}"
            f"  fee {format_minor(fee, p.currency)}"
            f"  net {format_minor(p.amount_minor - fee, p.currency)}"
        )
    return lines


def refund_lines_text(conn: sqlite3.Connection, refund_id: str) -> str:
    """What a partial refund covered, e.g. "2 x BOOK-17, 1 x BAG-02", or "" for a full refund."""
    lines = db.refund_lines(conn, refund_id)
    shown = [f"{quantity} x {sku}" for sku, quantity in lines[:REFUND_LINE_LIMIT]]
    if len(lines) > REFUND_LINE_LIMIT:
        shown.append(f"and {len(lines) - REFUND_LINE_LIMIT} more")
    return ", ".join(shown)


def refund_statement_lines(conn: sqlite3.Connection, merchant: Merchant, day: date) -> list[str]:
    """One line per refund on the day: id, payment, amount, and the line items it covered."""
    start, end = day_bounds(day)
    lines = []
    for r in db.refunds_between(conn, merchant.merchant_id, start, end):
        payment = db.get_payment(conn, r.payment_id)
        if payment is None:
            raise LookupError(f"refund {r.refund_id} has no payment {r.payment_id}")
        currency = payment.currency
        covered = refund_lines_text(conn, r.refund_id)
        text = f"{r.refund_id}  {r.payment_id}  -{format_minor(r.amount_minor, currency)}"
        lines.append(f"{text}  {covered}" if covered else text)
    return lines
