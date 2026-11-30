"""Invoices and their lines. Prices and amounts are integer cents."""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Line:
    key: str  # "tomatoes"
    item: str  # "Roma tomatoes"
    price_cents: int  # 5000
    ordered: int
    delivered: int


@dataclass
class Invoice:
    id: str  # "INV-1001"
    restaurant: str
    delivered_at: datetime  # timezone-aware, UTC
    lines: list[Line]

    def line(self, key: str) -> Line | None:
        """The line with this key, or None."""
        return next((line for line in self.lines if line.key == key), None)
