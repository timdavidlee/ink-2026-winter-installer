"""Merchant API: payouts."""

import sqlite3
from datetime import date

from fastapi import APIRouter, Depends

from payments import db
from payments.api.deps import connection
from payments.auth import Caller, current_merchant
from payments.errors import NotFound
from payments.settlement import payout_for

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
