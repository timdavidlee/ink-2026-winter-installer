"""A credit issued against one invoice line."""

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Credit:
    invoice_id: str
    line: str
    cases: int
    amount_cents: int
    created_at: datetime
    note: str
