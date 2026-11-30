"""Merchant fees. A fee is a share of the payment amount, in minor units."""

from payments.models import Merchant
from payments.money import percent_of

MIN_FEE_MINOR = 5000  # 50 KZT


def merchant_fee(merchant: Merchant, amount_minor: int) -> int:
    """The fee Tulpar Pay keeps on one captured payment, in minor units."""
    return max(percent_of(amount_minor, merchant.fee_basis_points), MIN_FEE_MINOR)


def refund_fee_credit(merchant: Merchant, refund_minor: int) -> int:
    """The part of the fee returned to the merchant when a payment is refunded."""
    return percent_of(refund_minor, merchant.fee_basis_points)
