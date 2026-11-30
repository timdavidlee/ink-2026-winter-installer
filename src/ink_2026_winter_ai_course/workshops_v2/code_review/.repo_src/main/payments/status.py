"""A payment's current status, read from the acquirer, which is the source of truth."""

from payments import acquirer
from payments.models import Payment


def payment_status(payment: Payment) -> str:
    """Ask the acquirer for the payment's status."""
    return acquirer.get_status(payment.acquirer_ref)
