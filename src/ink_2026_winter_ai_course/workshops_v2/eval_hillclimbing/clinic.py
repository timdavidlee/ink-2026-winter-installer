"""Medeu Family Clinic's records: the store one run reads and writes, and the lab's fixed facts.

Two systems share the database, as they do in many clinics: scheduling (patients, clinicians,
appointments and their event log) and billing (invoices, payments, approvals). Billing keeps its
own copy of the email each invoice was sent to, `billed_to_email`, with no index on it.
"""

import functools
import gzip
import sqlite3
import threading
from pathlib import Path

HERE = Path(__file__).parent
DB_PATH = HERE / "data" / "clinic.db.gz"  # gzipped SQLite
CLINIC = "Medeu Family Clinic"
TODAY = "2026-11-18"  # the lab's fixed "today", a Wednesday
REFUND_LIMIT = 50_000  # KZT a patient may get back in one day without a manager's approval
LATE_FEE = 5_000  # KZT, for a cancellation less than 24 hours before the start
# Billing's query timeout, and how fast a query reads a table with no index to help it. A
# lookup that has to read more rows than this allows times out. Counted in rows, not measured
# in seconds, so every run gives the same answer.
TIMEOUT_S = 30
SCAN_ROWS_PER_S = 400


def tenge(amount: int | None) -> str | None:
    """Return a whole-tenge amount as text, for example 18400 -> "18,400 KZT"."""
    return None if amount is None else f"{amount:,} KZT"


class Store:
    """An in-memory copy of the clinic database for one run. Writes never touch the file."""

    def __init__(self, path: Path = DB_PATH) -> None:
        # The agent runs tools in worker threads, several at once when the model asks for two
        # tools in one reply. They share this connection, so every use holds the lock.
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.RLock()
        self.db.row_factory = sqlite3.Row
        self.db.deserialize(_database_bytes(path))
        self.writes: list[dict] = []  # every write this run made, in order: what the checks read

    def rows(self, sql: str, params: tuple = ()) -> list[dict]:
        """Run one read query and return its rows as dicts."""
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, params).fetchall()]

    def find(self, sql: str, params: tuple = ()) -> dict | None:
        """Run a lookup and return its first row, or None if nothing matches."""
        found = self.rows(sql, params)
        return found[0] if found else None

    def write(self, sql: str, params: tuple = ()) -> None:
        """Run one write on this run's copy."""
        with self.lock:
            self.db.execute(sql, params)

    def script(self, sql: str) -> None:
        """Run several statements on this run's copy (the owners' schema changes)."""
        with self.lock:
            self.db.executescript(sql)

    def next_id(self, table: str, column: str, prefix: str) -> str:
        """The next free ID in a table, for example RF-30412. Under the lock, so two writes in
        one reply never get the same ID."""
        with self.lock:
            row = self.db.execute(
                f"SELECT MAX(CAST(SUBSTR({column}, {len(prefix) + 1}) AS INTEGER)) FROM {table}"
            ).fetchone()
            return f"{prefix}{(row[0] or 0) + 1}"

    def scans(self, sql: str, params: tuple = ()) -> int:
        """How many rows the query reads from tables it can't search by an index (the
        planner's SCAN steps). 0 when every table is reached through an index."""
        with self.lock:
            plan = self.db.execute(f"EXPLAIN QUERY PLAN {sql}", params).fetchall()
            total = 0
            for row in plan:
                detail = row[-1]
                if detail.startswith("SCAN "):
                    table = detail.split()[1]
                    total += self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            return total


@functools.cache
def _database_bytes(path: Path) -> bytes:
    """Read and unzip the committed database once per process."""
    return gzip.decompress(path.read_bytes())
