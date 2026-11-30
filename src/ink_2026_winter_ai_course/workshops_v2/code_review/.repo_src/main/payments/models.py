"""Rows the service reads and writes. Amounts are minor units; timestamps are naive UTC."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Merchant:
    merchant_id: str
    name: str
    fee_basis_points: int  # the merchant's card fee, e.g. 250 is 2.5%
    payout_account: str


@dataclass(frozen=True)
class Payment:
    payment_id: str
    merchant_id: str
    amount_minor: int
    currency: str
    status: str  # authorized | captured | refunded | partially_refunded | failed
    acquirer_ref: str
    captured_at: datetime | None


@dataclass(frozen=True)
class Refund:
    refund_id: str
    payment_id: str
    amount_minor: int
    created_at: datetime
    reason: str
