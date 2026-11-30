"""The in-memory store, its seed data, and the two FastAPI dependencies the app uses."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from credits.models import Credit

from invoices.models import Invoice, Line


@dataclass(eq=False)
class Store:
    invoices: dict[str, Invoice]
    credits: list[Credit] = field(default_factory=list)
    adjustments: list[dict] = field(default_factory=list)


def seed(now: datetime) -> Store:
    """A fresh store with the three seed invoices. Delivery times are relative to `now`."""
    invoices = [
        Invoice(
            "INV-1001",
            "Luigi's Trattoria",
            now - timedelta(hours=2),
            [
                Line("tomatoes", "Roma tomatoes", 5000, ordered=10, delivered=8),
                Line("salmon", "Salmon fillets", 10000, ordered=4, delivered=4),
            ],
        ),
        Invoice(
            "INV-1002",
            "Blue Door Cafe",
            now - timedelta(hours=2),
            [
                Line("lettuce", "Romaine lettuce", 3000, ordered=6, delivered=5),
                Line("cheese", "Cheddar", 4000, ordered=3, delivered=3),
            ],
        ),
        Invoice(
            "INV-1003",
            "Luigi's Trattoria",
            now - timedelta(hours=25),
            [Line("tomatoes", "Roma tomatoes", 5000, ordered=4, delivered=4)],
        ),
    ]
    return Store(invoices={invoice.id: invoice for invoice in invoices})


def get_now() -> datetime:
    """The current time, in UTC. Tests and the lab's runner replace it with a fixed time."""
    return datetime.now(UTC)


_store: Store | None = None


def get_store() -> Store:
    """The app's store, seeded on first use. Tests and the lab's runner replace it."""
    global _store
    if _store is None:
        _store = seed(get_now())
    return _store
