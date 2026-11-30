"""Shared FastAPI dependencies."""

import sqlite3
from collections.abc import Iterator

DB_PATH = "payments.db"


def connection() -> Iterator[sqlite3.Connection]:
    """One connection per request, committed at the end of a successful request."""
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
