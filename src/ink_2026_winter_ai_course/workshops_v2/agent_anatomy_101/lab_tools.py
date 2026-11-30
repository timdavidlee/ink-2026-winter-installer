"""The lab's tools: the agent's two, the endless one for the runaway loop, and a
lookup that raises for the tool-failure stretch. Each tool is bound to one run's store."""

import json
from datetime import datetime, timedelta

from langchain_core.tools import BaseTool, StructuredTool

from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101.shop import (
    REFUND_LIMIT_CENTS,
    RETURN_WINDOW_DAYS,
    TODAY,
    Store,
    dollars,
    make_tools,
    not_found,
    order_view,
)


def days_since(timestamp: str) -> int:
    """Return whole days from a timestamp to TODAY."""
    then = datetime.fromisoformat(timestamp[:10])
    return (datetime.fromisoformat(TODAY) - then).days


def eligibility(store: Store, order_id: int) -> str:
    """Return whether an order can be refunded today, and how much, as the model sees it."""
    order = store.order(order_id)
    if order is None:
        return not_found(order_id)
    result: dict = {"order_id": order_id, "eligible": False}
    if order["refunded_cents"] > 0:
        result["reason"] = f"already refunded {dollars(order['refunded_cents'])}"
    elif order["status"] != "delivered" or not order["delivered_at"]:
        result["reason"] = f"order is {order['status']}; refunds start after delivery"
    elif (days := days_since(order["delivered_at"])) > RETURN_WINDOW_DAYS:
        result["reason"] = (
            f"delivered {days} days ago; the return window is {RETURN_WINDOW_DAYS} days"
        )
    else:
        result.update(
            eligible=True,
            days_since_delivery=days,
            max_refund=dollars(order["total_cents"]),
            needs_approval=order["total_cents"] > REFUND_LIMIT_CENTS,
        )
    return json.dumps(result)


def order_history(order_id: int, page: int = 1) -> str:
    """List the tracking events of an order's parcel, 5 per page, newest first."""
    names = [
        "arrived at sorting centre",
        "departed sorting centre",
        "in transit",
        "scanned at depot",
        "loaded onto truck",
        "customs check",
    ]
    start = datetime(2026, 11, 19, 18) - timedelta(hours=7 * 5 * (page - 1))
    events = [
        {
            "time": (start - timedelta(hours=7 * i)).isoformat() + "Z",
            "event": names[(page * 5 + i) % len(names)],
        }
        for i in range(5)
    ]
    # The history never ends: every page says there is another. That is the planted failure.
    return json.dumps(
        {
            "order_id": order_id,
            "page": page,
            "events": events,
            "has_more": True,
            "next_page": page + 1,
        }
    )


TOOL_ORDER = ("lookup_order", "check_refund_eligibility")  # the order the model sees them in


def agent_tools(store: Store) -> list[BaseTool]:
    """Return the agent's two tools: lookup_order and check_refund_eligibility."""

    def check_refund_eligibility(order_id: int) -> str:
        """Check whether an order can be refunded today: delivered, inside the 30-day return
        window, and not refunded before. Says how much can be refunded."""
        return eligibility(store, order_id)

    return [
        make_tools(store)["lookup_order"],
        StructuredTool.from_function(check_refund_eligibility),
    ]


def named_tools(store: Store, names: list[str]) -> list[BaseTool]:
    """Return the tools with these names, in TOOL_ORDER. An unknown name stops the run."""
    unknown = sorted(set(names) - set(TOOL_ORDER))
    if unknown:
        raise SystemExit(f"Unknown tool name {unknown}. TOOLS can name: {', '.join(TOOL_ORDER)}")
    return [t for t in agent_tools(store) if t.name in names]


def runaway_tool() -> BaseTool:
    """Return order_history, the tool that never says it is done."""
    return StructuredTool.from_function(order_history)


def failing_lookup(store: Store, error_text: str) -> BaseTool:
    """Return a lookup_order that raises error_text when the order is missing, like a service
    that throws instead of answering. `{order_id}` in the text becomes the order number. The
    model sees the same name and description as the working lookup_order."""

    def lookup_order(order_id: int) -> str:
        """Look up one order by its number: status, dates, items, totals, and refunds so far."""
        order = store.order(order_id)
        if order is None:
            raise LookupError(error_text.format(order_id=order_id))
        return json.dumps(order_view(order))

    return StructuredTool.from_function(lookup_order)
