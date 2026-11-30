"""Tengri Group's helpdesk database: the store one run reads and writes, and the lab's fixed facts.

Three systems share it, as they would share a data warehouse in real life: the helpdesk's own
tickets and knowledge base, IT operations (accounts, access, devices, software, VPN), and the
vendor HR suite, PeopleHub (employees, leave, pay, HR cases, policies).
"""

import functools
import gzip
import sqlite3
import threading
from pathlib import Path

HERE = Path(__file__).parent
DB_PATH = HERE / "data" / "helpdesk.db.gz"  # gzipped SQLite
COMPANY = "Tengri Group"
TODAY = "2026-11-20"  # the lab's fixed "today"
REPLICA_AS_OF = "2026-11-13"  # the legacy reporting copy of the tickets stopped syncing here


def tenge(amount: int | None) -> str | None:
    """Return a whole-tenge amount as text, for example 412500 -> "412,500 KZT"."""
    return None if amount is None else f"{amount:,} KZT"


class Store:
    """An in-memory copy of the helpdesk database for one run. Writes never touch the file."""

    def __init__(self, path: Path = DB_PATH) -> None:
        # The agent runs tools in worker threads, several at once when the model asks for two
        # tools in one reply. They share this connection, so every use holds the lock.
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.RLock()
        self.db.row_factory = sqlite3.Row
        self.db.deserialize(_database_bytes(path))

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

    def next_id(self, table: str, column: str, prefix: str) -> str:
        """The next free ID in a table, for example HD-20601. Under the lock, so two writes in
        one reply never get the same ID."""
        with self.lock:
            row = self.db.execute(
                f"SELECT MAX(CAST(SUBSTR({column}, {len(prefix) + 1}) AS INTEGER)) FROM {table}"
            ).fetchone()
            return f"{prefix}{(row[0] or 0) + 1}"


@functools.cache
def _database_bytes(path: Path) -> bytes:
    """Read and unzip the committed database once per process."""
    return gzip.decompress(path.read_bytes())
