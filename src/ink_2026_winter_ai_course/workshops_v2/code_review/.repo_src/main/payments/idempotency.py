"""Idempotency keys for requests that move money. The same key from the same merchant returns
the first result instead of doing the work again."""

import json
import sqlite3
from collections.abc import Callable

from payments.errors import Conflict


def run_once(
    conn: sqlite3.Connection, merchant_id: str, key: str, request: dict, work: Callable[[], dict]
) -> dict:
    """Do `work` once per (merchant, key). A repeat with a different request is a conflict."""
    row = conn.execute(
        "SELECT request, response FROM idempotency WHERE merchant_id = ? AND key = ?",
        (merchant_id, key),
    ).fetchone()
    if row is not None:
        if json.loads(row[0]) != request:
            raise Conflict("idempotency key reused with a different request")
        return json.loads(row[1])
    response = work()
    conn.execute(
        "INSERT INTO idempotency (merchant_id, key, request, response) VALUES (?, ?, ?, ?)",
        (merchant_id, key, json.dumps(request), json.dumps(response)),
    )
    return response
