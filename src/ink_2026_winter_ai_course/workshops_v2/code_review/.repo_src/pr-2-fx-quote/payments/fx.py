"""Exchange rates from the FX provider, for quoting card payments in another currency."""

from decimal import Decimal

import httpx

FX_URL = "https://fx.provider.example/v1/rates"
TIMEOUT_S = 3.0
QUOTE_CURRENCIES = ("KZT", "USD", "EUR", "RUB", "CNY")  # what the checkout page can show


def get_rate(base: str, quote: str) -> Decimal | None:
    """Units of `quote` per one unit of `base`, or None if the provider has no rate for the pair."""
    response = httpx.get(FX_URL, params={"base": base, "quote": quote}, timeout=TIMEOUT_S)
    response.raise_for_status()
    rate = response.json().get("rate")
    return Decimal(str(rate)) if rate is not None else None
