"""Merchant dashboard: the statuses of the payments on screen, in one call."""

import sqlite3

from fastapi import APIRouter, Depends, Query

from payments.api.deps import connection
from payments.auth import Caller, current_merchant, load_owned_payment
from payments.errors import Invalid, NotFound
from payments.status import payment_status

router = APIRouter(prefix="/v1/dashboard")

MAX_IDS = 100  # one dashboard page


@router.get("/statuses")
def statuses(
    ids: list[str] = Query(...),
    caller: Caller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> dict:
    """Status per payment id. An id the merchant does not own reads as "not_found"."""
    if len(ids) > MAX_IDS:
        raise Invalid(f"at most {MAX_IDS} ids per call")
    result: dict[str, str] = {}
    for payment_id in dict.fromkeys(ids):
        try:
            payment = load_owned_payment(conn, caller, payment_id)
        except NotFound:
            result[payment_id] = "not_found"
            continue
        result[payment_id] = payment_status(payment)
    return {"statuses": result}
