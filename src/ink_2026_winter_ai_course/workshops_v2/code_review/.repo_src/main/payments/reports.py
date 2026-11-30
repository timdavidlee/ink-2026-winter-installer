"""Monthly statements merchants download from the dashboard."""

import sqlite3
from datetime import date

from payments import db
from payments.fees import merchant_fee
from payments.models import Merchant
from payments.money import format_minor
from payments.settlement import day_bounds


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
