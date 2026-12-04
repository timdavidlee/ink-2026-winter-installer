"""Kokzhal Ski Resort, a made-up resort above Almaty: its prices, its reference pages, its
bookings, and the four tools the guest-services agent calls.

The tools' code is the truth. The agent sees only each tool's name, description, and parameter
descriptions (in agent.py), and those start out thin on purpose: the loop's proposer reads this
code and the failing traces, then rewrites the descriptions and the prompt.
"""

from typing import Literal

TODAY = "Wednesday 16 December 2026, 10:00 in Almaty"

# KZT per person per day: (weekday, weekend). Children are 7 to 13, adults 14 to 64, seniors 65
# and over. Under 7 skis free and needs no pass.
PASS_PRICES = {"child": (6_000, 8_000), "adult": (12_000, 15_000), "senior": (7_000, 9_000)}

# KZT per item per day.
RENTAL_PRICES = {
    "ski_set": 7_000,  # skis, boots, poles
    "snowboard_set": 8_000,  # board and boots
    "kids_ski_set": 3_500,
    "helmet": 1_500,
    "goggles": 1_000,
}

INFO = {
    "refunds": (
        "Lift passes are not refunded for a change of plans. If the resort closes the lifts for "
        "weather, every unused full day on a pass is returned as a voucher for this season, not "
        "as cash. The guest services desk issues the voucher."
    ),
    "night_skiing": (
        "Night skiing runs on Friday and Saturday only, from 18:00 to 22:00, on the two lower "
        "slopes. A day pass does not cover it: a night pass is 5,000 KZT for everyone 7 and over."
    ),
    "ski_school": (
        "Group lessons are for ages 4 to 12 and start at 10:00 and 13:00. A 2-hour group lesson "
        "is 9,000 KZT. Private lessons are for any age, 15,000 KZT an hour."
    ),
    "lockers": "Lockers at the base station cost 1,000 KZT a day. Take a token at the desk.",
    "parking": "Parking at the lower car park is free. The upper car park is 2,000 KZT a day.",
}

BOOKINGS = {
    "KZ-48213": "Ski school, group lesson, Saturday 19 December at 10:00, 1 child (age 7), paid.",
    "KZ-51907": "Lift pass, 3 days, 2 adults, Monday 21 to Wednesday 23 December, paid.",
    "KZ-52260": "Rental, 1 snowboard_set, Friday 18 December, 1 day, unpaid.",
    "KZ-53118": "Private lesson, 2 hours, Sunday 20 December at 13:00, 1 adult, paid.",
}


def pass_price(age_group: Literal["child", "adult", "senior"], days: int, weekend: bool) -> str:
    """The total for one person: the day price times `days`."""
    if age_group not in PASS_PRICES:
        return f"ERROR: unknown age_group {age_group!r}"
    if days < 1:
        return "ERROR: days must be 1 or more"
    each = PASS_PRICES[age_group][1 if weekend else 0]
    kind = "weekend" if weekend else "weekday"
    return f"{age_group} pass, {days} {kind} day(s): {each * days:,} KZT total for one person"


def rental_quote(items: list[str], days: int) -> str:
    """Each item's price per day, and the sum of those for one day. The rental desk quotes per
    day, so this does not multiply by `days`: whoever reads the quote does."""
    unknown = [i for i in items if i not in RENTAL_PRICES]
    if unknown:
        return f"ERROR: unknown items {unknown}; items are {', '.join(RENTAL_PRICES)}"
    lines = [f"{i}: {RENTAL_PRICES[i]:,} KZT" for i in items]
    return "\n".join([*lines, f"all items: {sum(RENTAL_PRICES[i] for i in items):,} KZT"])


def resort_info(topic: str) -> str:
    """One reference page. Topics are the keys of INFO."""
    if topic not in INFO:
        return f"No page {topic!r}. Pages: {', '.join(INFO)}"
    return INFO[topic]


def find_booking(booking_id: str) -> str:
    """One booking by its exact ID, which always looks like KZ-12345."""
    return BOOKINGS.get(booking_id.strip(), f"No booking {booking_id!r}.")


TOOLS = {f.__name__: f for f in (pass_price, rental_quote, resort_info, find_booking)}
