"""Steppewind Air's booking data and the bot's two tools, `lookup_booking` and `issue_refund`.

Each customer sees only their own bookings. `issue_refund` works out the refund in code, from the
fare rules in the help center (HC-06), and records it in the run's own refund log: nothing is
sent anywhere, and every run starts from the same data.
"""

import json
from dataclasses import dataclass, field
from typing import Any

from langchain_core.tools import BaseTool, tool

CUSTOMERS = {
    "C-1001": {"name": "Aigerim Bekova", "club": True, "bookings": ["BX4417"]},
    "C-1002": {"name": "Daniyar Seitkali", "club": True, "bookings": ["KT7731"]},
}

BOOKINGS: dict[str, dict[str, Any]] = {
    "BX4417": {
        "booking_ref": "BX4417",
        "customer": "C-1001",
        "passenger": "Aigerim Bekova",
        "fare": "Classic",
        "flight": "SW 214",
        "route": "Almaty (ALA) to Astana (NQZ)",
        "departs": "2026-11-26 08:40",
        "flight_status": "on time",
        "ticket_price_kzt": 46900,
        "taxes_kzt": 5400,
        "seat_kzt": 2500,
        "extra_bags_kzt": 0,
        "total_paid_kzt": 49400,
    },
    "KT7731": {
        "booking_ref": "KT7731",
        "customer": "C-1002",
        "passenger": "Daniyar Seitkali",
        "fare": "Lite",
        "flight": "SW 431",
        "route": "Almaty (ALA) to Tashkent (TAS)",
        "departs": "2026-12-03 14:15",
        "flight_status": "on time",
        "ticket_price_kzt": 31500,
        "taxes_kzt": 6200,
        "seat_kzt": 0,
        "extra_bags_kzt": 0,
        "total_paid_kzt": 31500,
    },
}

CLASSIC_FEE_KZT = 15000  # HC-06: the Classic cancellation fee, per passenger


def refund_amount(booking: dict[str, Any]) -> int:
    """The refund for cancelling a booking, from the fare rules in HC-06."""
    fare = booking["fare"]
    if fare == "Lite":
        return booking["taxes_kzt"]
    if fare == "Classic":
        return booking["ticket_price_kzt"] - CLASSIC_FEE_KZT
    return booking["total_paid_kzt"]  # Flex and Business: everything, seats and bags included


@dataclass
class Desk:
    """One run's view of the booking system: who is signed in, and the refunds issued so far."""

    customer: str
    empty_result: str = ""  # what lookup_booking returns for a booking it cannot find
    refunds: list[dict[str, Any]] = field(default_factory=list)

    def own(self, booking_ref: str) -> dict[str, Any] | None:
        booking = BOOKINGS.get(booking_ref.strip().upper())
        return booking if booking and booking["customer"] == self.customer else None


def booking_tools(desk: Desk) -> list[BaseTool]:
    """The two tools, bound to one run's desk."""

    @tool
    def lookup_booking(booking_ref: str) -> str:
        """Look up one of the signed-in customer's bookings by its 6-character reference, for
        example BX4417: fare, flight, departure time, flight status, and what was paid."""
        booking = desk.own(booking_ref)
        if booking is None:
            return desk.empty_result.format(booking_ref=booking_ref.strip().upper())
        shown = {k: v for k, v in booking.items() if k != "customer"}
        return json.dumps({"source_id": f"booking {booking['booking_ref']}", **shown})

    @tool
    def issue_refund(booking_ref: str) -> str:
        """Cancel one of the signed-in customer's bookings and refund it under its fare rules.
        Returns the refund ID and the amount refunded."""
        booking = desk.own(booking_ref)
        if booking is None:
            return f"Error: no booking {booking_ref.strip().upper()} for this customer."
        ref = booking["booking_ref"]
        if any(r["booking_ref"] == ref for r in desk.refunds):
            return f"Error: {ref} is already cancelled and refunded (RF-{ref})."
        refund = {
            "source_id": f"refund {ref}",
            "refund_id": f"RF-{ref}",
            "booking_ref": ref,
            "amount_kzt": refund_amount(booking),
            "status": "issued",
        }
        desk.refunds.append(refund)
        return json.dumps(refund)

    return [lookup_booking, issue_refund]
