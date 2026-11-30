"""Merchant API: FX quotes. The checkout page shows a card holder what a price is in their own
currency before they pay."""
import sqlite3
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends
from payments.api.deps import connection
from payments.auth import Caller, current_merchant
from payments import fx
from payments.money import to_minor, MINOR_UNITS
from payments.errors import Invalid

router = APIRouter(prefix="/v1/fx")

markup = Decimal("0.015")


@router.get("/quote")
def getQuote(base: str, quote: str, amount: str, caller: Caller = Depends(current_merchant), conn: sqlite3.Connection = Depends(connection)):
    base = base.upper()
    quote = quote.upper()
    if quote not in fx.QUOTE_CURRENCIES:
        raise Invalid("Unsupported quote currency: %s" % quote)
    amountMinor = to_minor(amount, base)
    rate = fx.get_rate(base, quote)
    # apply our markup
    customer_rate = rate * (1 + markup)
    converted = Decimal(amountMinor) / MINOR_UNITS[base] * customer_rate
    converted_minor = int((converted * MINOR_UNITS[quote]).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return {
        "base": base,
        "quote": quote,
        "amount_minor": amountMinor,
        "rate": str(customer_rate),
        "quote_amount_minor": converted_minor,
        "expires_in": 60,
    }
