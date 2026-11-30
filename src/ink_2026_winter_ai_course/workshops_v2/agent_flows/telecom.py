"""Kestrel Mobile's support database: accounts, bills, outages, credits, plans, and policies.

Every run gets its own in-memory copy (`Store`), so a refund, a credit, or a plan change made
in one run never reaches the committed file or the next run.
"""

import sqlite3
import threading
from pathlib import Path

HERE = Path(__file__).parent
DB_PATH = HERE / "data" / "support.db"
COMPANY = "Kestrel Mobile"
TODAY = "2026-11-20"  # the lab's fixed "today", a Friday: every date counts from here
CYCLE_START = "2026-11-01"  # the current billing cycle: November 2026
NEXT_CYCLE = "2026-12-01"  # plan changes take effect here
DUE_DATE = "2026-12-05"
REFUND_LIMIT_CENTS = 5_000  # refunds above $50 need a person's approval
OUTAGE_CREDIT_CENTS = 500  # $5.00 per account for an outage of 4 hours or more
CREDIT_MIN_HOURS = 4


def dollars(cents: int) -> str:
    return f"${cents / 100:,.2f}"


class Store:
    """An in-memory copy of the support database for one run. Writes never touch the file."""

    def __init__(self, path: Path = DB_PATH) -> None:
        # create_agent runs tools in worker threads, several at once when the model asks for two
        # tools in one reply. They share this connection, so every use holds the lock.
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.RLock()
        self.db.row_factory = sqlite3.Row
        with sqlite3.connect(path) as source:
            source.backup(self.db)
        self.writes: list[str] = []  # one line per write, for the graders

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        with self.lock:
            row = self.db.execute(sql, args).fetchone()
            return dict(row) if row else None

    def all(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def write(self, sql: str, args: tuple, note: str) -> None:
        with self.lock:
            self.db.execute(sql, args)
            self.writes.append(note)

    # Reads the tools and the code paths share.

    def account(self, account_id: int | None) -> dict | None:
        """The account with its plan, or None if there is no such account (or no number)."""
        if account_id is None:
            return None
        return self.one(
            "SELECT a.*, p.name AS plan_name, p.monthly_cents, p.data_gb, "
            "q.name AS pending_plan_name FROM accounts a JOIN plans p USING (plan_id) "
            "LEFT JOIN plans q ON q.plan_id = a.pending_plan_id WHERE a.account_id = ?",
            (account_id,),
        )

    def charges(self, account_id: int | None, start: str, end: str) -> list[dict]:
        return self.all(
            "SELECT * FROM charges WHERE account_id = ? AND posted_at >= ? AND posted_at < ? "
            "ORDER BY posted_at, charge_id",
            (account_id, start, end),
        )

    def credits(self, account_id: int | None) -> list[dict]:
        return self.all(
            "SELECT * FROM credits WHERE account_id = ? AND issued_at >= ? ORDER BY issued_at",
            (account_id, CYCLE_START),
        )

    def bill_cents(self, account_id: int | None) -> int:
        """What the account owes for the current cycle: charges, less refunds and credits."""
        if account_id is None:
            raise ValueError("bill_cents needs an account number")
        charged = sum(
            c["amount_cents"] - c["refunded_cents"]
            for c in self.charges(account_id, CYCLE_START, NEXT_CYCLE)
        )
        return charged - sum(c["amount_cents"] for c in self.credits(account_id))

    def previous_bill_cents(self, account_id: int) -> int:
        return sum(
            c["amount_cents"] - c["refunded_cents"]
            for c in self.charges(account_id, "2026-10-01", CYCLE_START)
        )

    def outages(self, region: str) -> list[dict]:
        """Outages in a region that are still on, or that started in the last 7 days."""
        return self.all(
            "SELECT * FROM outages WHERE region = ? AND (ended_at IS NULL OR started_at >= ?) "
            "ORDER BY started_at DESC",
            (region, "2026-11-13"),
        )

    def active_outage(self, region: str) -> dict | None:
        return self.one(
            "SELECT * FROM outages WHERE region = ? AND ended_at IS NULL ORDER BY started_at",
            (region,),
        )
