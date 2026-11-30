"""Partial refunds: refund some line items of an order, or a percentage of the payment."""

from decimal import ROUND_DOWN, Decimal

from pydantic import BaseModel, Field

from payments.models import Payment
from payments.money import to_minor

MAX_LINE_ITEMS = 50


class LineItem(BaseModel):
    """One line of the merchant's order, as the merchant's system sends it."""

    sku: str
    quantity: int = Field(gt=0)
    unit_price: str  # a decimal string in the payment's currency, e.g. "1999.99"


def line_items_minor(items: list[LineItem], currency: str) -> int:
    """The refund amount for these line items, in minor units."""
    if len(items) > MAX_LINE_ITEMS:
        raise ValueError(f"at most {MAX_LINE_ITEMS} line items per refund")
    return sum(to_minor(item.unit_price, currency) * item.quantity for item in items)


def percent_minor(payment: Payment, percent: Decimal) -> int:
    """`percent` of the payment's amount, in minor units, rounded down."""
    exact = Decimal(payment.amount_minor) * percent / 100
    return int(exact.quantize(Decimal(1), rounding=ROUND_DOWN))


def describe(items: list[LineItem]) -> str:
    """A short line for the statement, e.g. "2 x BOOK-17, 1 x BAG-02"."""
    return ", ".join(f"{i.quantity} x {i.sku}" for i in items)
