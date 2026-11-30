"""Daily payouts: what each merchant is paid for one UTC day of captured payments."""

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from payments import db
from payments.fees import merchant_fee, refund_fee_credit
from payments.models import Merchant


@dataclass(frozen=True)
class Payout:
    merchant_id: str
    day: date
    gross_minor: int
    fees_minor: int
    refunds_minor: int
    net_minor: int


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """The UTC day as a half-open range [start, end)."""
    start = datetime(day.year, day.month, day.day)
    return start, start + timedelta(days=1)


def payout_for(conn: sqlite3.Connection, merchant: Merchant, day: date) -> Payout:
    start, end = day_bounds(day)
    payments = db.payments_between(conn, merchant.merchant_id, start, end)
    refunds = db.refunds_between(conn, merchant.merchant_id, start, end)
    gross = sum(p.amount_minor for p in payments)
    fees = sum(merchant_fee(merchant, p.amount_minor) for p in payments)
    refunded = sum(r.amount_minor for r in refunds)
    credit = sum(refund_fee_credit(merchant, r.amount_minor) for r in refunds)
    net = gross - fees - refunded + credit
    return Payout(merchant.merchant_id, day, gross, fees - credit, refunded, net)
