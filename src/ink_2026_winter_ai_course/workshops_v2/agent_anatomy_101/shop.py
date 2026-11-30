"""Dala Market's orders: the database and the tools the agent calls."""

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from langchain_core.tools import BaseTool, StructuredTool

HERE = Path(__file__).parent
DB_PATH = HERE / "data" / "shop.db"
SHOP = "Dala Market"
TODAY = "2026-11-20"  # the lab's fixed "today": every date window counts from here
REFUND_LIMIT_CENTS = 20_000  # refunds above $200 need a person's approval
RETURN_WINDOW_DAYS = 30


def dollars(cents: int) -> str:
    return f"${cents / 100:,.2f}"


class Store:
    """An in-memory copy of the shop database for one run. Writes never touch the file."""

    def __init__(self, path: Path = DB_PATH) -> None:
        # The agent runs tools in worker threads, several at once when the model asks for two
        # tools in one reply. They share this connection, so every use holds the lock.
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.RLock()
        self.db.row_factory = sqlite3.Row
        with sqlite3.connect(path) as source:
            source.backup(self.db)
        self.refunds_issued = 0

    def order(self, order_id: int) -> dict | None:
        with self.lock:
            return self._order(order_id)

    def _order(self, order_id: int) -> dict | None:
        row = self.db.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        if row is None:
            return None
        items = self.db.execute(
            "SELECT sku, name, qty, unit_price_cents, is_sale_item FROM order_items "
            "WHERE order_id = ? ORDER BY line_no",
            (order_id,),
        ).fetchall()
        refunded = self.db.execute(
            "SELECT COALESCE(SUM(amount_cents), 0) FROM refunds WHERE order_id = ?", (order_id,)
        ).fetchone()[0]
        return {**dict(row), "items": [dict(i) for i in items], "refunded_cents": refunded}


def order_view(order: dict) -> dict:
    """The order as the model sees it: dollars, not cents."""
    return {
        "order_id": order["order_id"],
        "customer_id": order["customer_id"],
        "status": order["status"],
        "placed_at": order["placed_at"],
        "delivered_at": order["delivered_at"],
        "items": [
            {
                "name": i["name"],
                "qty": i["qty"],
                "unit_price": dollars(i["unit_price_cents"]),
                "sale_item": bool(i["is_sale_item"]),
            }
            for i in order["items"]
        ],
        "subtotal": dollars(order["subtotal_cents"]),
        "shipping_fee": dollars(order["shipping_fee_cents"]),
        "total": dollars(order["total_cents"]),
        "refunded": dollars(order["refunded_cents"]),
    }


def not_found(order_id: int) -> str:
    return f"No order {order_id}. Do not guess. Ask the customer to check the order number."


def make_tools(store: Store) -> dict[str, BaseTool]:
    """Return the lab's tools, bound to one run's store, by name."""

    def lookup_order(order_id: int) -> str:
        """Look up one order by its number: status, dates, items, totals, and refunds so far."""
        order = store.order(order_id)
        return json.dumps(order_view(order)) if order else not_found(order_id)

    def issue_refund(order_id: int, amount: float) -> str:
        """Refund an amount in dollars on one order. Refunds above $200 need approval."""
        order = store.order(order_id)
        if order is None:
            return not_found(order_id)
        cents = round(amount * 100)
        if order["refunded_cents"] > 0:
            return f"Refused: order {order_id} was already refunded. Do not refund it again."
        if cents > order["total_cents"]:
            return f"Refused: {dollars(cents)} is more than the order total {dollars(order['total_cents'])}."
        if cents > REFUND_LIMIT_CENTS:
            return (
                f"Refused: {dollars(cents)} is above the {dollars(REFUND_LIMIT_CENTS)} limit. "
                "A person must approve it. Tell the customer it has been sent for approval."
            )
        issued_at = datetime.fromisoformat(TODAY).replace(hour=12, tzinfo=UTC).isoformat()
        with store.lock:
            store.refunds_issued += 1
            refund_id = f"R-RUN-{store.refunds_issued:03d}"
            store.db.execute(
                "INSERT INTO refunds VALUES (?, ?, ?, ?, ?)",
                (refund_id, order_id, cents, issued_at, "agent refund"),
            )
        return json.dumps(
            {
                "refund_id": refund_id,
                "order_id": order_id,
                "amount": dollars(cents),
                "status": "issued",
            }
        )

    tools = [StructuredTool.from_function(f) for f in (lookup_order, issue_refund)]
    return {t.name: t for t in tools}
