"""Merchant API: refunds. Merchants refund their own customers' payments, in full or in part."""

import sqlite3
import uuid

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from payments import db
from payments.acquirer import BASE_URL
from payments.api.deps import connection
from payments.auth import Caller, current_merchant
from payments.clock import utc_now
from payments.errors import Invalid, NotFound, UpstreamError
from payments.models import Refund
from payments.money import to_minor
from payments.refund_rules import check_refund, remaining_minor

router = APIRouter(prefix="/v1/payments")


class RefundRequest(BaseModel):
    amount: str  # a decimal string, e.g. "1500.50"
    reason: str = ""


@router.post("/{payment_id}/refunds")
def create_refund(
    payment_id: str,
    body: RefundRequest,
    caller: Caller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> dict:
    payment = db.get_payment(conn, payment_id)
    if payment is None:
        raise NotFound(f"no payment {payment_id}")
    refunds = db.refunds_for(conn, payment_id)
    amount_minor = to_minor(body.amount, payment.currency)
    decision = check_refund(payment, refunds, amount_minor)
    if not decision.ok:
        raise Invalid(decision.reason)

    response = httpx.post(
        f"{BASE_URL}/payments/{payment.acquirer_ref}/refunds",
        json={"amount": amount_minor},
    )
    if response.status_code >= 400:
        raise UpstreamError(f"acquirer refund: {response.status_code}")

    refund_id = f"rf_{uuid.uuid4().hex[:12]}"
    refund = Refund(refund_id, payment_id, amount_minor, utc_now(), body.reason)
    db.insert_refund(conn, refund)
    left = remaining_minor(payment, [*refunds, refund])
    db.set_payment_status(conn, payment_id, "refunded" if left == 0 else "partially_refunded")
    return {
        "refund_id": refund.refund_id,
        "payment_id": payment_id,
        "amount_minor": amount_minor,
        "remaining_minor": left,
        "acquirer": response.json()["id"],
    }
