"""The finance and support tables behind the expert tier: currencies, FX rates, tax rates, marketing
spend, and support tickets.

They are drawn from their own random stream, after the 14 core tables, so adding them changes no
row of the core data and no answer in the easy to hard tiers. Their meanings are not evident from
the data: codes, units, a currency switch, a code whose meaning changed, correction rows, and merged
duplicates. The company handbook (handbook/) explains them; schema.md lists only their columns.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta

EXTRA_SCHEMA = """
CREATE TABLE currencies (
    country_code TEXT PRIMARY KEY REFERENCES countries(country_code),
    currency_code TEXT NOT NULL
);
CREATE TABLE fx_rates (
    currency_code TEXT NOT NULL,
    rate_date TEXT NOT NULL,
    rate REAL NOT NULL,
    PRIMARY KEY (currency_code, rate_date)
);
CREATE TABLE tax_rates (
    country_code TEXT NOT NULL REFERENCES countries(country_code),
    valid_from TEXT NOT NULL,
    rate_bp INTEGER NOT NULL,
    PRIMARY KEY (country_code, valid_from)
);
CREATE TABLE marketing_spend (
    spend_id INTEGER PRIMARY KEY,
    channel TEXT NOT NULL,
    spend_date TEXT NOT NULL,
    amount INTEGER NOT NULL,
    recorded_on TEXT NOT NULL,
    corrects_spend_id INTEGER REFERENCES marketing_spend(spend_id)
);
CREATE TABLE support_tickets (
    ticket_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    order_id INTEGER REFERENCES orders(order_id),
    topic TEXT NOT NULL,
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    status_code INTEGER NOT NULL,
    merged_into_ticket_id INTEGER REFERENCES support_tickets(ticket_id)
);
CREATE INDEX idx_tickets_order ON support_tickets(order_id);
CREATE INDEX idx_fx ON fx_rates(currency_code, rate_date);
"""

CURRENCY_OF = {
    "US": "USD",
    "CA": "CAD",
    "GB": "GBP",
    "DE": "EUR",
    "FR": "EUR",
    "NL": "EUR",
    "ES": "EUR",
    "JP": "JPY",
    "AU": "AUD",
    "SG": "SGD",
    "IN": "INR",
    "MX": "MXN",
    "BR": "BRL",
    "AR": "ARS",
    "CO": "COP",
}

# Units of the currency one US dollar buys, at the start of 2025. The seed moves them from here.
FX_START = {
    "CAD": 1.36,
    "GBP": 0.79,
    "EUR": 0.92,
    "JPY": 148.0,
    "AUD": 1.52,
    "SGD": 1.34,
    "INR": 83.5,
    "MXN": 17.2,
    "BRL": 5.0,
    "ARS": 870.0,
    "COP": 3950.0,
}
FX_DRIFT = {"ARS": 0.0012}  # daily drift; Argentina's peso loses value through the period
FX_FIRST_DAY = date(2024, 12, 2)
FX_LAST_DAY = date(2026, 6, 30)

# Tax included in prices, in basis points (1/100 of a percent), by the date it applies from.
TAX_RATES = [
    ("US", "2020-01-01", 0),
    ("CA", "2020-01-01", 500),
    ("GB", "2020-01-01", 2000),
    ("DE", "2020-01-01", 1900),
    ("DE", "2025-07-01", 1600),  # a temporary cut for the second half of 2025
    ("DE", "2026-01-01", 1900),
    ("FR", "2020-01-01", 2000),
    ("NL", "2020-01-01", 2100),
    ("ES", "2020-01-01", 2100),
    ("JP", "2020-01-01", 1000),
    ("AU", "2020-01-01", 1000),
    ("SG", "2020-01-01", 800),
    ("SG", "2026-01-01", 900),
    ("IN", "2020-01-01", 1800),
    ("MX", "2020-01-01", 1600),
    ("BR", "2020-01-01", 1700),
    ("AR", "2020-01-01", 2100),
    ("CO", "2020-01-01", 1900),
]

# Marketing spend is billed in EUR cents by the Rotterdam agency until this date, in USD cents after.
SPEND_USD_FROM = date(2025, 10, 1)
SNAPSHOT_DAY = "2026-06-30"  # nothing recorded after the snapshot is in the data
SPEND_CHANNELS = {"search": 5200, "social": 3600, "affiliate": 1800, "email": 600, "display": 2400}

# Support ticket topics and status codes; the old helpdesk was replaced on this date.
TOPICS = ["DLV", "RET", "PAY", "PRD", "ACC"]
NEW_HELPDESK_FROM = datetime(2026, 3, 1)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _fx_rows(rng: random.Random) -> tuple[list[tuple], dict[str, dict[str, float]]]:
    """One rate per currency per weekday (no weekend rows), as a seeded random walk."""
    rows = []
    by_ccy: dict[str, dict[str, float]] = {c: {} for c in FX_START}
    level = dict(FX_START)
    d = FX_FIRST_DAY
    while d <= FX_LAST_DAY:
        for ccy in FX_START:
            level[ccy] *= 1 + FX_DRIFT.get(ccy, 0.0) + rng.gauss(0, 0.004)
        if d.weekday() < 5:
            for ccy in FX_START:
                digits = 2 if level[ccy] >= 100 else 4
                rate = round(level[ccy], digits)
                rows.append((ccy, d.isoformat(), rate))
                by_ccy[ccy][d.isoformat()] = rate
        d += timedelta(days=1)
    return rows, by_ccy


def _rate_on(rates: dict[str, float], day: date) -> float:
    """The latest published rate on or before a day."""
    while day.isoformat() not in rates:
        day -= timedelta(days=1)
    return rates[day.isoformat()]


def _spend_rows(rng: random.Random, eur_rates: dict[str, float]) -> list[tuple]:
    """Weekly spend per channel, with correction rows that replace earlier rows."""
    rows: list[tuple] = []
    spend_id = 0
    week = date(2025, 1, 6)  # the first Monday of 2025
    while week <= date(2026, 6, 29):
        months_in = (week.year - 2025) * 12 + week.month - 1
        season = 1.6 if week.month in (11, 12) else 1.0
        for channel, base_usd in SPEND_CHANNELS.items():
            usd_cents = int(base_usd * 100 * season * (1.01**months_in) * rng.uniform(0.7, 1.3))
            spend_date = week + timedelta(days=rng.randint(0, 4))
            spend_id += 1
            amount = _in_billing_currency(usd_cents, spend_date, eur_rates)
            recorded = spend_date + timedelta(days=rng.randint(2, 10))
            rows.append(
                (spend_id, channel, spend_date.isoformat(), amount, recorded.isoformat(), None)
            )
        week += timedelta(days=7)
    # corrections: a row that replaces an earlier row in full (not a difference)
    originals = list(rows)
    for row in originals:
        if rng.random() < 0.10:
            target = row
            for _ in range(2 if rng.random() < 0.25 else 1):
                spend_id += 1
                recorded = date.fromisoformat(target[4]) + timedelta(days=rng.randint(10, 75))
                amount = int(target[3] * rng.uniform(0.55, 1.6))
                new = (spend_id, target[1], target[2], amount, recorded.isoformat(), target[0])
                rows.append(new)
                target = new
    # the snapshot holds only rows recorded by its last day; ids stay in recording order per batch
    return [r for r in rows if r[4] <= SNAPSHOT_DAY]


def _in_billing_currency(usd_cents: int, spend_date: date, eur_rates: dict[str, float]) -> int:
    if spend_date >= SPEND_USD_FROM:
        return usd_cents
    return int(round(usd_cents * _rate_on(eur_rates, spend_date)))


def _ticket_rows(
    rng: random.Random,
    data_end: datetime,
    orders: list[tuple],
    items: list[tuple],
    shipments: list[tuple],
    returns: list[tuple],
    payments: list[tuple],
    n_customers: int,
) -> list[tuple]:
    """Support tickets from late parcels, returns, failed payments, and general questions."""
    raw: list[tuple[int, int | None, str, datetime]] = []  # customer, order, topic, opened
    cust_of = {o[0]: o[1] for o in orders}
    for s in shipments:
        _, oid, _, _, shipped, delivered = s
        shipped_at = datetime.fromisoformat(shipped)
        late = delivered is None or (
            datetime.fromisoformat(delivered) - shipped_at > timedelta(days=6)
        )
        if late and rng.random() < 0.35:
            opened = shipped_at + timedelta(days=rng.uniform(4, 9))
            raw.append((cust_of[oid], oid, "DLV", opened))
    order_of_item = {i[0]: i[1] for i in items}
    for r in returns:
        if rng.random() < 0.3:
            oid = order_of_item[r[1]]
            opened = datetime.fromisoformat(r[2]) - timedelta(days=rng.uniform(0.2, 3))
            raw.append((cust_of[oid], oid, "RET", opened))
    for p in payments:
        if p[5] == "failed" and rng.random() < 0.4:
            opened = datetime.fromisoformat(p[2]) + timedelta(minutes=rng.randint(5, 300))
            raw.append((cust_of[p[1]], p[1], "PAY", opened))
    start = datetime(2025, 1, 1)
    span = (data_end - start).total_seconds()
    for _ in range(900):
        opened = start + timedelta(seconds=rng.random() * span)
        topic = rng.choices(["PRD", "ACC"], [65, 35])[0]
        raw.append((rng.randint(1, n_customers), None, topic, opened))
    raw = [r for r in raw if r[3] <= data_end]
    raw.sort(key=lambda r: r[3])

    rows: list[tuple] = []
    ticket_id = 0
    for cust, oid, topic, opened in raw:
        ticket_id += 1
        hours = {"DLV": 30, "RET": 40, "PAY": 6, "PRD": 20, "ACC": 12}[topic]
        closed = opened + timedelta(hours=rng.expovariate(1 / hours) + 0.25)
        if closed > data_end:
            closed_at, code = None, rng.choice([1, 2, 3])
        else:
            closed_at = _iso(closed)
            old = closed < NEW_HELPDESK_FROM
            code = 5 if rng.random() < (0.30 if old else 0.18) else 4
        rows.append((ticket_id, cust, oid, topic, _iso(opened), closed_at, code, None))
        if rng.random() < 0.07:
            # the same problem reported twice: the later ticket is merged into this one
            ticket_id += 1
            dup_open = opened + timedelta(minutes=rng.randint(3, 240))
            if dup_open <= data_end:
                dup_close = dup_open + timedelta(minutes=rng.randint(5, 90))
                rows.append(
                    (
                        ticket_id,
                        cust,
                        oid,
                        topic,
                        _iso(dup_open),
                        _iso(min(dup_close, data_end)),
                        6,
                        ticket_id - 1,
                    )
                )
    rows.sort(key=lambda r: r[0])
    return rows


def extra_rows(
    seed: int,
    data_end: datetime,
    orders: list[tuple],
    items: list[tuple],
    shipments: list[tuple],
    returns: list[tuple],
    payments: list[tuple],
    n_customers: int,
) -> dict[str, list[tuple]]:
    """Rows for every extra table, by table name. Uses its own random stream for the seed."""
    rng = random.Random(seed * 7919 + 104729)
    fx, by_ccy = _fx_rows(rng)
    return {
        "currencies": sorted(CURRENCY_OF.items()),
        "fx_rates": fx,
        "tax_rates": TAX_RATES,
        "marketing_spend": _spend_rows(rng, by_ccy["EUR"]),
        "support_tickets": _ticket_rows(
            rng, data_end, orders, items, shipments, returns, payments, n_customers
        ),
    }
