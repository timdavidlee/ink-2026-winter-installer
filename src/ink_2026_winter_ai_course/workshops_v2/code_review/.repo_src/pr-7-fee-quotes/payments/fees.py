"""Merchant fees. A fee is a share of the payment amount, quoted in major units (tenge)."""

from decimal import ROUND_HALF_UP, Decimal

from payments.models import Merchant
from payments.money import MINOR_UNITS, percent_of

MIN_FEE_MINOR = 5000  # 50 KZT


def merchant_fee(merchant: Merchant, amount_minor: int, currency: str = "KZT") -> Decimal:
    """The fee Tulpar Pay keeps on one captured payment, in major units, e.g. Decimal("25.00")."""
    minor = max(percent_of(amount_minor, merchant.fee_basis_points), MIN_FEE_MINOR)
    major = Decimal(minor) / MINOR_UNITS[currency]
    return major.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def refund_fee_credit(merchant: Merchant, refund_minor: int) -> int:
    """The part of the fee returned to the merchant when a payment is refunded."""
    return percent_of(refund_minor, merchant.fee_basis_points)
