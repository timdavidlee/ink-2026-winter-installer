"""Merchant API: payouts."""

import csv
import io
import sqlite3
from datetime import date, datetime, time

from fastapi import APIRouter, Depends, Response

from payments import db
from payments.api.deps import connection
from payments.auth import Caller, current_merchant
from payments.errors import Invalid, NotFound
from payments.fees import merchant_fee
from payments.money import format_minor
from payments.settlement import payout_for

EXPORT_COLUMNS = ["payment_id", "captured_at_utc", "amount", "fee", "refunded", "net", "status"]

router = APIRouter(prefix="/v1/merchants")


@router.get("/me/payouts/{day}")
def get_payout(
    day: date,
    caller: Caller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> dict:
    merchant = db.get_merchant(conn, caller.merchant_id)
    if merchant is None:
        raise NotFound("no merchant")
    payout = payout_for(conn, merchant, day)
    return {
        "day": payout.day.isoformat(),
        "gross_minor": payout.gross_minor,
        "fees_minor": payout.fees_minor,
        "refunds_minor": payout.refunds_minor,
        "net_minor": payout.net_minor,
    }


@router.get("/me/export")
def export_payments(
    start: date,
    end: date,
    caller: Caller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> Response:
    """Every captured payment from start to end (inclusive) as CSV, with fees and refunds."""
    if end < start:
        raise Invalid("end is before start")
    merchant = db.get_merchant(conn, caller.merchant_id)
    if merchant is None:
        raise NotFound("no merchant")
    since = datetime.combine(start, time.min)
    until = datetime.combine(end, time.max)
    payments = db.payments_between(conn, merchant.merchant_id, since, until)

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(EXPORT_COLUMNS)
    for payment in payments:
        refunded = sum(r.amount_minor for r in db.refunds_for(conn, payment.payment_id))
        fee = merchant_fee(merchant, payment.amount_minor)
        writer.writerow(
            [
                payment.payment_id,
                payment.captured_at.isoformat() if payment.captured_at else "",
                format_minor(payment.amount_minor, payment.currency),
                format_minor(fee, payment.currency),
                format_minor(refunded, payment.currency),
                format_minor(payment.amount_minor - fee - refunded, payment.currency),
                payment.status,
            ]
        )
    filename = f"payments-{start.isoformat()}-{end.isoformat()}.csv"
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
