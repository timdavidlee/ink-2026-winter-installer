"""Merchant API: payments."""

import sqlite3

from fastapi import APIRouter, Depends, Header

from payments import acquirer, db, idempotency
from payments.api.deps import connection
from payments.auth import ApiCaller, current_merchant, load_owned_payment
from payments.errors import Conflict
from payments.status import payment_status

router = APIRouter(prefix="/v1/payments")


@router.get("/{payment_id}")
def get_payment(
    payment_id: str,
    caller: ApiCaller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> dict:
    payment = load_owned_payment(conn, caller, payment_id)
    return {
        "payment_id": payment.payment_id,
        "amount_minor": payment.amount_minor,
        "currency": payment.currency,
        "status": payment_status(payment),
    }


@router.post("/{payment_id}/capture")
def capture_payment(
    payment_id: str,
    idempotency_key: str = Header(...),
    caller: ApiCaller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> dict:
    payment = load_owned_payment(conn, caller, payment_id)
    if payment_status(payment) != "authorized":
        raise Conflict(f"payment {payment_id} is not authorized")

    def work() -> dict:
        result = acquirer.capture(payment.acquirer_ref, payment.amount_minor, idempotency_key)
        db.set_payment_status(conn, payment_id, "captured")
        return {"payment_id": payment_id, "status": "captured", "acquirer": result["id"]}

    request = {"payment_id": payment_id, "action": "capture"}
    return idempotency.run_once(conn, caller.merchant_id, idempotency_key, request, work)
