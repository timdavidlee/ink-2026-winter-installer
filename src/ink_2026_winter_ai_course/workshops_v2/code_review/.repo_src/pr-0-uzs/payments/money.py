"""Money is an integer count of minor units: tiyn for KZT, cents for USD."""

from decimal import ROUND_HALF_UP, Decimal

MINOR_UNITS = {"KZT": 100, "USD": 100, "EUR": 100, "UZS": 100}


class MoneyError(ValueError):
    """An amount that cannot be turned into minor units."""


def to_minor(amount: str, currency: str) -> int:
    """Parse a decimal string such as "1500.50" into minor units."""
    if currency not in MINOR_UNITS:
        raise MoneyError(f"unsupported currency {currency}")
    try:
        value = Decimal(amount)
    except ArithmeticError as exc:
        raise MoneyError(f"not an amount: {amount!r}") from exc
    minor = value * MINOR_UNITS[currency]
    if minor != minor.to_integral_value():
        raise MoneyError(f"too many decimal places: {amount!r}")
    return int(minor)


def format_minor(minor: int, currency: str) -> str:
    """Format minor units for display, e.g. 150050 KZT -> "1500.50 KZT"."""
    major = Decimal(minor) / MINOR_UNITS[currency]
    return f"{major:.2f} {currency}"


def percent_of(minor: int, basis_points: int) -> int:
    """Return basis_points / 10000 of an amount, rounded half up to a whole minor unit."""
    exact = Decimal(minor) * basis_points / 10000
    return int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def split_evenly(minor: int, parts: int) -> list[int]:
    """Split an amount into `parts` amounts that add up to it exactly."""
    base, extra = divmod(minor, parts)
    return [base + 1 if i < extra else base for i in range(parts)]
