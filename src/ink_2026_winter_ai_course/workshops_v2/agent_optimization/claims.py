"""Steppe Mutual's claims database: the store one run reads and writes, and the lab's fixed facts."""

import functools
import gzip
import sqlite3
import threading
from pathlib import Path

HERE = Path(__file__).parent
DB_PATH = HERE / "data" / "claims.db.gz"  # gzipped SQLite: 50,000 claims
POLICY_WORDING = HERE / "data" / "policy_wording.md"
INSURER = "Steppe Mutual"
TODAY = "2026-11-20"  # the lab's fixed "today": every date window counts from here
LAST_QUARTER = ("2026-07-01", "2026-10-01")  # Q3 2026, half-open, UTC


def dollars(cents: int | None) -> str | None:
    """Return cents as a dollar string, for example 640000 -> "$6,400.00"."""
    return None if cents is None else f"${cents / 100:,.2f}"


class Store:
    """An in-memory copy of the claims database for one run. Writes never touch the file."""

    def __init__(self, path: Path = DB_PATH) -> None:
        # The agent runs tools in worker threads, several at once when the model asks for two
        # tools in one reply. They share this connection, so every use holds the lock.
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.RLock()
        self.db.row_factory = sqlite3.Row
        self.db.deserialize(_database_bytes(path))
        self.payouts_issued = 0
        self.run = 0  # which run of a request this store serves

    def rows(self, sql: str, params: tuple = ()) -> list[dict]:
        """Run one read query and return its rows as dicts."""
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple = ()) -> dict:
        """Run a query that always returns a row (a COUNT or a SUM) and return that row."""
        found = self.rows(sql, params)
        if not found:
            raise LookupError(f"no row for {sql!r}")
        return found[0]

    def find(self, sql: str, params: tuple = ()) -> dict | None:
        """Run a lookup and return its first row, or None if nothing matches."""
        found = self.rows(sql, params)
        return found[0] if found else None


@functools.cache
def _database_bytes(path: Path) -> bytes:
    """Read and unzip the committed database once per process."""
    return gzip.decompress(path.read_bytes())
