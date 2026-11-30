"""Support console: Tulpar Pay staff refund a payment on a merchant's behalf."""

import sqlite3
import uuid

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel

from payments import acquirer, db, idempotency
from payments.api.deps import connection
from payments.auth import Caller, current_merchant, load_owned_payment
from payments.clock import utc_now
from payments.errors import Invalid
from payments.models import Refund
from payments.money import to_minor
from payments.refund_rules import check_refund

router = APIRouter(prefix="/support/payments")


class RefundBody(BaseModel):
    amount: str  # a decimal string, e.g. "1500.50"
    reason: str


@router.post("/{payment_id}/refunds")
def support_refund(
    payment_id: str,
    body: RefundBody,
    idempotency_key: str = Header(...),
    caller: Caller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> dict:
    if "support" not in caller.scopes:
        raise Invalid("support scope required")
    payment = load_owned_payment(conn, caller, payment_id)
    amount_minor = to_minor(body.amount, payment.currency)
    decision = check_refund(payment, db.refunds_for(conn, payment_id), amount_minor)
    if not decision.ok:
        raise Invalid(decision.reason)

    def work() -> dict:
        result = acquirer.refund(payment.acquirer_ref, amount_minor, idempotency_key)
        refund_id = f"rf_{uuid.uuid4().hex[:12]}"
        refund = Refund(refund_id, payment_id, amount_minor, utc_now(), body.reason)
        db.insert_refund(conn, refund)
        return {"refund_id": refund.refund_id, "acquirer": result["id"]}

    request = {"payment_id": payment_id, "amount_minor": amount_minor}
    return idempotency.run_once(conn, caller.merchant_id, idempotency_key, request, work)
