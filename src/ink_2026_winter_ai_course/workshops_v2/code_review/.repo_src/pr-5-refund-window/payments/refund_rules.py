"""Whether a payment can be refunded, and for how much."""

from dataclasses import dataclass
from datetime import timedelta

from payments.clock import now
from payments.models import Payment, Refund

REFUNDABLE = {"captured", "partially_refunded"}
REFUND_WINDOW = timedelta(days=30)  # card scheme rule: refunds within 30 days of capture


@dataclass(frozen=True)
class Decision:
    ok: bool
    reason: str = ""


def remaining_minor(payment: Payment, refunds: list[Refund]) -> int:
    return payment.amount_minor - sum(r.amount_minor for r in refunds)


def check_refund(payment: Payment, refunds: list[Refund], amount_minor: int) -> Decision:
    """Decide one refund request against the payment and the refunds already made."""
    if payment.status not in REFUNDABLE:
        return Decision(False, f"payment is {payment.status}")
    if payment.captured_at is None or now() - payment.captured_at > REFUND_WINDOW:
        return Decision(False, "the 30-day refund window has closed")
    if amount_minor <= 0:
        return Decision(False, "amount must be positive")
    if amount_minor > remaining_minor(payment, refunds):
        return Decision(False, "amount is more than the payment's remaining balance")
    return Decision(True)
