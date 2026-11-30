"""Partial refunds: refund some line items of an order, or a percentage of the payment."""

from pydantic import BaseModel, Field

from payments.models import Payment


class LineItem(BaseModel):
    """One line of the merchant's order, as the merchant's system sends it."""

    sku: str
    quantity: int = Field(gt=0)
    unit_price: str  # a decimal string in the payment's currency, e.g. "1999.99"


def line_items_minor(items: list[LineItem]) -> int:
    """The refund amount for these line items, in minor units."""
    total = 0.0
    for item in items:
        total += float(item.unit_price) * item.quantity
    return int(total * 100)


def percent_minor(payment: Payment, percent: float) -> int:
    """`percent` of the payment's amount, in minor units."""
    return int(payment.amount_minor * percent / 100)


def describe(items: list[LineItem]) -> str:
    """A short line for the statement, e.g. "2 x BOOK-17, 1 x BAG-02"."""
    return ", ".join(f"{i.quantity} x {i.sku}" for i in items)
