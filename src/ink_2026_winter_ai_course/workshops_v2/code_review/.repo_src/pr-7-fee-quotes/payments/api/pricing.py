"""Merchant API: what Tulpar Pay would charge on a payment, for the pricing page."""

import sqlite3

from fastapi import APIRouter, Depends

from payments import db
from payments.api.deps import connection
from payments.auth import Caller, current_merchant
from payments.errors import NotFound
from payments.fees import merchant_fee
from payments.money import to_minor

router = APIRouter(prefix="/v1/pricing")


@router.get("/fee")
def fee_quote(
    amount: str,
    currency: str = "KZT",
    caller: Caller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> dict:
    """The fee on a payment of `amount`, in major units, as the pricing page shows it."""
    merchant = db.get_merchant(conn, caller.merchant_id)
    if merchant is None:
        raise NotFound("no merchant")
    fee = merchant_fee(merchant, to_minor(amount, currency), currency)
    return {"amount": amount, "currency": currency, "fee": str(fee)}
