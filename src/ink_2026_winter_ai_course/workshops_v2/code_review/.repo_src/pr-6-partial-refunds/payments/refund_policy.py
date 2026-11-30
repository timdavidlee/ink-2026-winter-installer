"""Refund policy: whether a payment can be refunded, and for how much."""

from dataclasses import dataclass

from payments.models import Payment, Refund

REFUNDABLE = {"captured", "partially_refunded"}


@dataclass(frozen=True)
class RefundDecision:
    ok: bool
    reason: str = ""


def remaining_minor(payment: Payment, refunds: list[Refund]) -> int:
    return payment.amount_minor - sum(r.amount_minor for r in refunds)


def evaluate_refund(payment: Payment, refunds: list[Refund], amount_minor: int) -> RefundDecision:
    """Decide one refund request against the payment and the refunds already made."""
    if payment.status not in REFUNDABLE:
        return RefundDecision(False, f"payment is {payment.status}")
    if amount_minor <= 0:
        return RefundDecision(False, "amount must be positive")
    if amount_minor > remaining_minor(payment, refunds):
        return RefundDecision(False, "amount is more than the payment's remaining balance")
    return RefundDecision(True)
