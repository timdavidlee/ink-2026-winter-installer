"""Support console: Tulpar Pay staff refund a payment on a merchant's behalf."""

import sqlite3
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel

from payments import acquirer, db, idempotency
from payments.api.deps import connection
from payments.auth import ApiCaller, current_merchant, load_owned_payment
from payments.clock import utc_now
from payments.errors import Invalid
from payments.models import Refund
from payments.money import to_minor
from payments.partial_refunds import LineItem, line_items_minor, percent_minor
from payments.refund_policy import evaluate_refund

router = APIRouter(prefix="/support/payments")


class PartialRefundBody(BaseModel):
    """Either line items or a percentage of the payment, not both."""

    items: list[LineItem] = []
    percent: Decimal | None = None
    reason: str


class RefundBody(BaseModel):
    amount: str  # a decimal string, e.g. "1500.50"
    reason: str


@router.post("/{payment_id}/refunds")
def support_refund(
    payment_id: str,
    body: RefundBody,
    idempotency_key: str = Header(...),
    caller: ApiCaller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> dict:
    if "support" not in caller.scopes:
        raise Invalid("support scope required")
    payment = load_owned_payment(conn, caller, payment_id)
    amount_minor = to_minor(body.amount, payment.currency)
    decision = evaluate_refund(payment, db.refunds_for(conn, payment_id), amount_minor)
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


@router.post("/{payment_id}/partial-refunds")
def support_partial_refund(
    payment_id: str,
    body: PartialRefundBody,
    idempotency_key: str = Header(...),
    caller: ApiCaller = Depends(current_merchant),
    conn: sqlite3.Connection = Depends(connection),
) -> dict:
    """Refund some line items of the order, or a percentage of the payment."""
    if "support" not in caller.scopes:
        raise Invalid("support scope required")
    if bool(body.items) == (body.percent is not None):
        raise Invalid("send either items or percent")
    payment = load_owned_payment(conn, caller, payment_id)
    if body.items:
        try:
            amount_minor = line_items_minor(body.items, payment.currency)
        except ValueError as exc:
            raise Invalid(str(exc)) from exc
    else:
        assert body.percent is not None
        if not 0 < body.percent <= 100:
            raise Invalid("percent must be more than 0 and at most 100")
        amount_minor = percent_minor(payment, body.percent)
    decision = evaluate_refund(payment, db.refunds_for(conn, payment_id), amount_minor)
    if not decision.ok:
        raise Invalid(decision.reason)

    def work() -> dict:
        result = acquirer.refund(payment.acquirer_ref, amount_minor, idempotency_key)
        refund_id = f"rf_{uuid.uuid4().hex[:12]}"
        refund = Refund(refund_id, payment_id, amount_minor, utc_now(), body.reason)
        db.insert_refund(conn, refund)
        db.insert_refund_lines(conn, refund_id, [(i.sku, i.quantity) for i in body.items])
        return {"refund_id": refund_id, "amount_minor": amount_minor, "acquirer": result["id"]}

    request = {"payment_id": payment_id, "amount_minor": amount_minor, "partial": True}
    return idempotency.run_once(conn, caller.merchant_id, idempotency_key, request, work)
