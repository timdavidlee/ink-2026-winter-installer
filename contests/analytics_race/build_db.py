"""Build the contest database: an online outdoor-and-home retailer, as one SQLite file.

The catalog (regions, countries, categories, products, suppliers, warehouses, promotions) is the
same for every seed, so names in questions always exist. Customers, orders, and everything after
them are drawn from the seed, so the hidden run (a different seed) gives different answers.

    uv run python -m contests.analytics_race.build_db --seed 1 --out contests/analytics_race/data/shop_seed1.sqlite
"""

from __future__ import annotations

import argparse
import bisect
import os
import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from contests.analytics_race.build_extras import EXTRA_SCHEMA, extra_rows

HERE = Path(__file__).parent
DEFAULT_DATA_DIR = HERE / "data"

DATA_START = datetime(2025, 1, 1)
DATA_END = datetime(2026, 6, 30, 23, 59, 59)  # the data is a snapshot taken at this moment (UTC)
APPAREL_PRICE_RISE_ON = datetime(2026, 2, 1)  # Apparel list prices rose 8% on this date

SCHEMA = """
CREATE TABLE regions (
    region_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE countries (
    country_code TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    region_id INTEGER NOT NULL REFERENCES regions(region_id)
);
CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    country_code TEXT NOT NULL REFERENCES countries(country_code),
    signup_date TEXT NOT NULL,
    segment TEXT NOT NULL CHECK (segment IN ('consumer', 'business')),
    loyalty_tier TEXT NOT NULL CHECK (loyalty_tier IN ('standard', 'silver', 'gold')),
    marketing_opt_in INTEGER NOT NULL CHECK (marketing_opt_in IN (0, 1)),
    referred_by_customer_id INTEGER REFERENCES customers(customer_id)
);
CREATE TABLE categories (
    category_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    parent_category_id INTEGER REFERENCES categories(category_id)
);
CREATE TABLE suppliers (
    supplier_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    country_code TEXT NOT NULL REFERENCES countries(country_code)
);
CREATE TABLE products (
    product_id INTEGER PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL UNIQUE,
    category_id INTEGER NOT NULL REFERENCES categories(category_id),
    supplier_id INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    list_price_cents INTEGER NOT NULL,
    unit_cost_cents INTEGER NOT NULL,
    launched_on TEXT NOT NULL,
    discontinued_on TEXT
);
CREATE TABLE warehouses (
    warehouse_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    country_code TEXT NOT NULL REFERENCES countries(country_code)
);
CREATE TABLE promotions (
    promo_code TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    discount_pct INTEGER NOT NULL,
    starts_on TEXT NOT NULL,
    ends_on TEXT NOT NULL
);
CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    ordered_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'shipped', 'delivered', 'cancelled')),
    channel TEXT NOT NULL CHECK (channel IN ('web', 'mobile', 'marketplace')),
    promo_code TEXT REFERENCES promotions(promo_code),
    shipping_fee_cents INTEGER NOT NULL
);
CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    quantity INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL,
    discount_cents INTEGER NOT NULL
);
CREATE TABLE payments (
    payment_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    paid_at TEXT NOT NULL,
    method TEXT NOT NULL CHECK (method IN ('card', 'paypal', 'bank_transfer', 'gift_card')),
    amount_cents INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('captured', 'failed', 'refunded'))
);
CREATE TABLE shipments (
    shipment_id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(order_id),
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(warehouse_id),
    carrier TEXT NOT NULL,
    shipped_at TEXT NOT NULL,
    delivered_at TEXT
);
CREATE TABLE returns (
    return_id INTEGER PRIMARY KEY,
    order_item_id INTEGER NOT NULL REFERENCES order_items(order_item_id),
    returned_at TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    reason TEXT NOT NULL CHECK (reason IN ('damaged', 'wrong_size', 'not_as_described', 'changed_mind')),
    refund_cents INTEGER NOT NULL
);
CREATE TABLE reviews (
    review_id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(product_id),
    customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    reviewed_at TEXT NOT NULL
);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_ordered_at ON orders(ordered_at);
CREATE INDEX idx_items_order ON order_items(order_id);
CREATE INDEX idx_items_product ON order_items(product_id);
CREATE INDEX idx_payments_order ON payments(order_id);
CREATE INDEX idx_shipments_order ON shipments(order_id);
CREATE INDEX idx_returns_item ON returns(order_item_id);
CREATE INDEX idx_reviews_product ON reviews(product_id);
"""

# --- The fixed catalog ---------------------------------------------------------------------------

REGIONS = ["North America", "Europe", "Asia Pacific", "Latin America"]

# code, name, region, weight of customers
COUNTRIES = [
    ("US", "United States", "North America", 30),
    ("CA", "Canada", "North America", 8),
    ("GB", "United Kingdom", "Europe", 9),
    ("DE", "Germany", "Europe", 9),
    ("FR", "France", "Europe", 6),
    ("NL", "Netherlands", "Europe", 3),
    ("ES", "Spain", "Europe", 4),
    ("JP", "Japan", "Asia Pacific", 5),
    ("AU", "Australia", "Asia Pacific", 6),
    ("SG", "Singapore", "Asia Pacific", 2),
    ("IN", "India", "Asia Pacific", 4),
    ("MX", "Mexico", "Latin America", 5),
    ("BR", "Brazil", "Latin America", 6),
    ("AR", "Argentina", "Latin America", 2),
    ("CO", "Colombia", "Latin America", 1),
]

# top-level category -> subcategory -> (product nouns, base price in dollars, return rate)
CATEGORY_TREE: dict[str, dict[str, tuple[list[str], int, float]]] = {
    "Outdoor": {
        "Camping": (
            ["Tent", "Sleeping Bag", "Camp Stove", "Lantern", "Cooler", "Hammock"],
            120,
            0.04,
        ),
        "Hiking": (
            ["Daypack", "Trekking Poles", "Water Filter", "Headlamp", "Map Case", "Gaiters"],
            60,
            0.05,
        ),
        "Cycling": (
            ["Helmet", "Bike Light", "Saddle Bag", "Bike Lock", "Pump", "Jersey"],
            70,
            0.05,
        ),
    },
    "Electronics": {
        "Audio": (
            ["Headphones", "Earbuds", "Speaker", "Soundbar", "Turntable", "Microphone"],
            150,
            0.06,
        ),
        "Phones & Tablets": (
            ["Tablet", "Phone Case", "Charger", "Power Bank", "Stylus", "Screen Guard"],
            90,
            0.05,
        ),
        "Smart Home": (
            ["Smart Plug", "Thermostat", "Doorbell Camera", "Smart Bulb", "Hub", "Sensor Kit"],
            80,
            0.04,
        ),
    },
    "Home": {
        "Kitchen": (
            ["Chef Knife", "Cast Iron Pan", "Kettle", "Blender", "Coffee Grinder", "Cutting Board"],
            70,
            0.03,
        ),
        "Furniture": (
            ["Desk", "Office Chair", "Bookshelf", "Side Table", "Floor Lamp", "Bench"],
            220,
            0.07,
        ),
        "Bedding": (
            ["Duvet", "Pillow", "Sheet Set", "Blanket", "Mattress Topper", "Throw"],
            80,
            0.06,
        ),
    },
    "Apparel": {
        "Outerwear": (
            ["Rain Jacket", "Down Parka", "Fleece", "Softshell", "Vest", "Windbreaker"],
            140,
            0.12,
        ),
        "Footwear": (
            ["Trail Runner", "Hiking Boot", "Sandal", "Sneaker", "Slipper", "Winter Boot"],
            110,
            0.16,
        ),
        "Activewear": (
            ["Leggings", "Running Shorts", "Base Layer", "Sports Bra", "Tee", "Hoodie"],
            45,
            0.10,
        ),
    },
}

# Seasonal demand multiplier by top-level category, per month 1..12
SEASONALITY = {
    "Outdoor": [0.6, 0.7, 0.9, 1.1, 1.3, 1.5, 1.5, 1.3, 1.0, 0.8, 0.8, 0.9],
    "Electronics": [0.8, 0.8, 0.8, 0.8, 0.9, 0.9, 0.9, 0.9, 1.0, 1.1, 1.6, 1.8],
    "Home": [1.1, 1.0, 1.0, 1.0, 0.9, 0.9, 0.9, 1.0, 1.0, 1.1, 1.3, 1.4],
    "Apparel": [1.0, 0.9, 1.0, 1.0, 0.9, 0.8, 0.8, 0.9, 1.1, 1.3, 1.4, 1.3],
}

VARIANTS = ["Lite", "Pro"]
BRAND_WORDS = ["Trailhead", "Northgate", "Summit", "Harbor", "Ember", "Juniper"]

SUPPLIERS = [
    ("Alpine Works", "DE"),
    ("Pacific Goods", "US"),
    ("Maple Supply Co", "CA"),
    ("Sakura Manufacturing", "JP"),
    ("Andes Outfitters", "AR"),
    ("Lion City Trading", "SG"),
    ("Thames & Co", "GB"),
    ("Rio Textiles", "BR"),
]

# name, country, region it serves first
WAREHOUSES = [
    ("Reno", "US", "North America"),
    ("Rotterdam", "NL", "Europe"),
    ("Singapore", "SG", "Asia Pacific"),
    ("Sao Paulo", "BR", "Latin America"),
]

CARRIERS_BY_REGION = {
    "North America": ["UPS", "FedEx"],
    "Europe": ["DHL", "PostNL"],
    "Asia Pacific": ["DHL", "SingPost"],
    "Latin America": ["FedEx", "Correios"],
}

PROMOTIONS = [
    ("WELCOME10", "10% off a first order", 10, "2025-01-01", "2026-06-30"),
    ("SPRING25", "Spring sale 2025", 15, "2025-03-01", "2025-03-31"),
    ("SUMMER25", "Summer outdoor sale 2025", 20, "2025-07-01", "2025-07-14"),
    ("BLACKFRIDAY25", "Black Friday 2025", 25, "2025-11-28", "2025-12-01"),
    ("HOLIDAY25", "Holiday sale 2025", 15, "2025-12-02", "2025-12-24"),
    ("NEWYEAR26", "New year sale 2026", 20, "2026-01-01", "2026-01-07"),
    ("SPRING26", "Spring sale 2026", 15, "2026-03-01", "2026-03-31"),
]

FIRST_NAMES = [
    "Aigerim",
    "Arman",
    "Dana",
    "Timur",
    "Aliya",
    "Nurlan",
    "Maria",
    "James",
    "Sofia",
    "Lucas",
    "Emma",
    "Noah",
    "Olivia",
    "Liam",
    "Mia",
    "Ethan",
    "Yuki",
    "Hiro",
    "Priya",
    "Arjun",
    "Chloe",
    "Leo",
    "Ana",
    "Mateo",
    "Isabel",
    "Diego",
    "Hannah",
    "Felix",
    "Clara",
    "Jonas",
    "Grace",
    "Oscar",
    "Zara",
    "Omar",
    "Lena",
    "Max",
    "Nina",
    "Samuel",
    "Eva",
    "Daniel",
]
LAST_NAMES = [
    "Smith",
    "Garcia",
    "Muller",
    "Tanaka",
    "Kumar",
    "Silva",
    "Brown",
    "Martin",
    "Rossi",
    "Kim",
    "Nguyen",
    "Lopez",
    "Novak",
    "Schmidt",
    "Dubois",
    "Sato",
    "Patel",
    "Costa",
    "Wilson",
    "Fischer",
    "Ivanova",
    "Bekov",
    "Santos",
    "Reyes",
    "Clark",
    "Weber",
    "Moreau",
    "Ito",
    "Shah",
    "Perez",
]


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _iso_date(d: date | datetime) -> str:
    return d.strftime("%Y-%m-%d")


def _catalog_rows():
    """Build the fixed catalog: the same rows whatever the seed."""
    rng = random.Random(20261203)
    region_id = {name: i + 1 for i, name in enumerate(REGIONS)}
    regions = [(i + 1, name) for i, name in enumerate(REGIONS)]
    countries = [(code, name, region_id[region]) for code, name, region, _ in COUNTRIES]

    categories = []
    products = []
    product_meta = []  # (product_id, top category, return rate, quality, popularity)
    next_cat = 1
    sku_n = 0
    for top, subs in CATEGORY_TREE.items():
        top_id = next_cat
        categories.append((top_id, top, None))
        next_cat += 1
        for sub, (nouns, base_price, return_rate) in subs.items():
            sub_id = next_cat
            categories.append((sub_id, sub, top_id))
            next_cat += 1
            for noun in nouns:
                brand = rng.choice(BRAND_WORDS)
                for variant in VARIANTS:
                    sku_n += 1
                    product_id = sku_n
                    factor = rng.uniform(0.6, 1.0) if variant == "Lite" else rng.uniform(1.2, 1.8)
                    price = int(round(base_price * factor)) * 100 - 1  # ends in .99
                    cost = int(price * rng.uniform(0.38, 0.62))
                    launched = date(2023, 1, 1) + timedelta(days=rng.randint(0, 900))
                    discontinued = None
                    if rng.random() < 0.08:
                        discontinued = date(2025, 9, 1) + timedelta(days=rng.randint(0, 240))
                    sku = f"{top[:3].upper()}-{sub[:3].upper()}-{sku_n:03d}"
                    products.append(
                        (
                            product_id,
                            sku,
                            f"{brand} {noun} {variant}",
                            sub_id,
                            rng.randint(1, len(SUPPLIERS)),
                            price,
                            cost,
                            _iso_date(launched),
                            _iso_date(discontinued) if discontinued else None,
                        )
                    )
                    quality = rng.uniform(3.0, 4.7)
                    popularity = rng.uniform(0.3, 2.0) * (1.4 if variant == "Lite" else 1.0)
                    product_meta.append(
                        (product_id, top, return_rate, quality, popularity, launched, discontinued)
                    )

    suppliers = [(i + 1, name, cc) for i, (name, cc) in enumerate(SUPPLIERS)]
    warehouses = [(i + 1, name, cc) for i, (name, cc, _) in enumerate(WAREHOUSES)]
    return regions, countries, categories, suppliers, products, product_meta, warehouses


def build(seed: int, out: Path) -> Path:
    """Write the database for one seed to `out`, replacing any old file, and return the path."""
    out.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    regions, countries, categories, suppliers, products, product_meta, warehouses = _catalog_rows()
    country_region = {code: region for code, _, region, _ in COUNTRIES}
    warehouse_for_region = {region: i + 1 for i, (_, _, region) in enumerate(WAREHOUSES)}
    price_of = {p[0]: p[5] for p in products}
    promo_by_code = {p[0]: p for p in PROMOTIONS}

    # --- customers -------------------------------------------------------------------------------
    n_customers = 2400
    signup_start = datetime(2024, 3, 1)
    span_days = (datetime(2026, 6, 20) - signup_start).days
    signups = sorted(
        signup_start + timedelta(days=rng.random() ** 0.8 * span_days) for _ in range(n_customers)
    )
    country_codes = [c[0] for c in COUNTRIES]
    country_weights = [c[3] for c in COUNTRIES]
    customers = []
    activity = []
    for i, signup in enumerate(signups):
        cid = i + 1
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        email = f"{first}.{last}{cid}@example.com".lower()
        segment = "business" if rng.random() < 0.14 else "consumer"
        referred = rng.randint(1, cid - 1) if cid > 20 and rng.random() < 0.12 else None
        customers.append(
            [
                cid,
                email,
                first,
                last,
                rng.choices(country_codes, country_weights)[0],
                _iso_date(signup),
                segment,
                "standard",  # set after orders are known
                1 if rng.random() < 0.55 else 0,
                referred,
            ]
        )
        weight = rng.paretovariate(1.6) * (2.5 if segment == "business" else 1.0)
        activity.append(min(weight, 25.0))
    cum_activity = []
    total = 0.0
    for w in activity:
        total += w
        cum_activity.append(total)
    signup_dates = [c[5] for c in customers]

    # --- products by demand ----------------------------------------------------------------------
    meta_by_id = {m[0]: m for m in product_meta}

    def product_weights(when: datetime) -> tuple[list[int], list[float]]:
        ids, weights = [], []
        for pid, top, _, _, pop, launched, discontinued in product_meta:
            if when.date() < launched or (discontinued and when.date() >= discontinued):
                continue
            ids.append(pid)
            weights.append(pop * SEASONALITY[top][when.month - 1])
        return ids, weights

    weights_by_month: dict[tuple[int, int], tuple[list[int], list[float]]] = {}

    def unit_price(pid: int, when: datetime) -> int:
        price = price_of[pid]
        if meta_by_id[pid][1] == "Apparel" and when < APPAREL_PRICE_RISE_ON:
            # list_price_cents is today's price; before the rise it was 8% lower
            price = int(round(price / 1.08))
        return price

    # --- orders ----------------------------------------------------------------------------------
    orders, items, payments, shipments, returns, reviews = [], [], [], [], [], []
    order_id = item_id = payment_id = shipment_id = return_id = review_id = 0
    first_order_seen: set[int] = set()
    spend_by_customer: dict[int, int] = {}
    day = DATA_START
    while day <= DATA_END:
        months_in = (day.year - 2025) * 12 + day.month - 1
        base = 22 * (1.015**months_in)
        if day.month in (11, 12):
            base *= 1.5
        if datetime(2025, 11, 28) <= day <= datetime(2025, 12, 1):
            base *= 2.2
        if day.weekday() >= 5:
            base *= 1.15
        n_today = max(0, int(rng.gauss(base, base**0.5)))
        key = (day.year, day.month)
        if key not in weights_by_month:
            weights_by_month[key] = product_weights(day)
        pids, pweights = weights_by_month[key]
        eligible = bisect.bisect_right(signup_dates, _iso_date(day))
        if eligible == 0:
            day += timedelta(days=1)
            continue
        for _ in range(n_today):
            ordered_at = day + timedelta(seconds=rng.randint(0, 86399))
            r = rng.random() * cum_activity[eligible - 1]
            cidx = min(bisect.bisect_left(cum_activity, r), eligible - 1)
            cust = customers[cidx]
            cid = cust[0]
            region = REGIONS[country_region_index(country_region, cust[4])]
            order_id += 1
            channel = rng.choices(["web", "mobile", "marketplace"], [55, 35, 10])[0]

            # promo
            promo = None
            day_iso = _iso_date(ordered_at)
            if cid not in first_order_seen and channel != "marketplace" and rng.random() < 0.45:
                promo = "WELCOME10"
            else:
                live = [p for p in PROMOTIONS[1:] if p[3] <= day_iso <= p[4]]
                if live and rng.random() < 0.5:
                    promo = live[0][0]
            first_order_seen.add(cid)
            pct = promo_by_code[promo][2] if promo else 0

            n_lines = rng.choices([1, 2, 3, 4], [50, 30, 14, 6])[0]
            chosen = set()
            while len(chosen) < n_lines:
                chosen.add(rng.choices(pids, pweights)[0])
            lines = []
            for pid in sorted(chosen):
                qty = rng.choices([1, 2, 3], [78, 17, 5])[0]
                if cust[6] == "business" and rng.random() < 0.3:
                    qty += rng.randint(2, 8)
                up = unit_price(pid, ordered_at)
                disc = int(round(qty * up * pct / 100))
                item_id += 1
                lines.append((item_id, order_id, pid, qty, up, disc))
            net = sum(q * up - d for _, _, _, q, up, d in lines)
            shipping = 0 if channel == "marketplace" or net >= 7500 else 599
            total_due = net + shipping

            # status
            if rng.random() < 0.045:
                status = "cancelled"
            elif ordered_at > DATA_END - timedelta(days=2):
                status = "pending"
            else:
                status = "shipped"  # may become delivered below

            # payments
            method = rng.choices(["card", "paypal", "bank_transfer", "gift_card"], [62, 24, 8, 6])[
                0
            ]
            if cust[6] == "business" and rng.random() < 0.5:
                method = "bank_transfer"
            paid_at = ordered_at + timedelta(minutes=rng.randint(0, 30))
            if rng.random() < 0.05:
                payment_id += 1
                payments.append((payment_id, order_id, _iso(paid_at), method, total_due, "failed"))
                paid_at += timedelta(minutes=rng.randint(5, 600))
                method = "card" if method != "card" else "paypal"
            if status == "cancelled":
                if rng.random() < 0.6:
                    payment_id += 1
                    payments.append(
                        (payment_id, order_id, _iso(paid_at), method, total_due, "captured")
                    )
                    payment_id += 1
                    refund_at = paid_at + timedelta(hours=rng.randint(1, 48))
                    payments.append(
                        (payment_id, order_id, _iso(refund_at), method, total_due, "refunded")
                    )
            else:
                payment_id += 1
                payments.append(
                    (payment_id, order_id, _iso(paid_at), method, total_due, "captured")
                )
                spend_by_customer[cid] = spend_by_customer.get(cid, 0) + net

            # shipments
            last_delivered: datetime | None = None
            all_delivered = False
            if status == "shipped":
                home_wh = warehouse_for_region[region]
                n_ship = 2 if (len(lines) > 1 and rng.random() < 0.18) else 1
                shipped_at = ordered_at + timedelta(hours=rng.randint(8, 96))
                all_delivered = True
                for s in range(n_ship):
                    wh = (
                        home_wh
                        if s == 0 or rng.random() < 0.5
                        else rng.choice([w for w in range(1, 5) if w != home_wh])
                    )
                    if s == 1:
                        shipped_at += timedelta(days=rng.randint(1, 5))
                    carrier = rng.choice(CARRIERS_BY_REGION[region])
                    transit = rng.uniform(1, 4) if wh == home_wh else rng.uniform(4, 11)
                    if carrier in ("Correios", "PostNL", "SingPost"):
                        transit += rng.uniform(0.5, 2.5)
                    delivered_at = shipped_at + timedelta(days=transit)
                    if shipped_at > DATA_END:
                        all_delivered = False
                        continue
                    shipment_id += 1
                    if delivered_at > DATA_END:
                        all_delivered = False
                        shipments.append(
                            (shipment_id, order_id, wh, carrier, _iso(shipped_at), None)
                        )
                    else:
                        shipments.append(
                            (
                                shipment_id,
                                order_id,
                                wh,
                                carrier,
                                _iso(shipped_at),
                                _iso(delivered_at),
                            )
                        )
                        last_delivered = max(last_delivered or delivered_at, delivered_at)
                if not any(s[1] == order_id for s in shipments[-n_ship:]):
                    status = "pending"
                    all_delivered = False
                elif all_delivered:
                    status = "delivered"

            orders.append((order_id, cid, _iso(ordered_at), status, channel, promo, shipping))
            items.extend(lines)

            # returns and reviews, only after delivery
            if status == "delivered" and last_delivered is not None:
                for line in lines:
                    lid, _, pid, qty, up, disc = line
                    rate = meta_by_id[pid][2] * (1.4 if promo else 1.0)
                    if rng.random() < rate:
                        returned_at = last_delivered + timedelta(days=rng.uniform(2, 28))
                        if returned_at <= DATA_END:
                            rq = qty if qty == 1 or rng.random() < 0.6 else rng.randint(1, qty - 1)
                            top = meta_by_id[pid][1]
                            reasons = ["damaged", "wrong_size", "not_as_described", "changed_mind"]
                            rw = [3, 6, 2, 3] if top == "Apparel" else [5, 0, 3, 4]
                            reason = rng.choices(reasons, rw)[0]
                            refund = int(round((qty * up - disc) * rq / qty))
                            return_id += 1
                            returns.append((return_id, lid, _iso(returned_at), rq, reason, refund))
                    if rng.random() < 0.16:
                        reviewed_at = last_delivered + timedelta(days=rng.uniform(1, 40))
                        if reviewed_at <= DATA_END:
                            quality = meta_by_id[pid][3]
                            rating = max(1, min(5, int(round(rng.gauss(quality, 1.0)))))
                            review_id += 1
                            reviews.append((review_id, pid, cid, rating, _iso(reviewed_at)))
        day += timedelta(days=1)

    # loyalty tier from lifetime net spend on non-cancelled orders
    for cust in customers:
        spend = spend_by_customer.get(cust[0], 0)
        cust[7] = "gold" if spend >= 300000 else "silver" if spend >= 100000 else "standard"

    # Write to a private file, then swap it in, so parallel test workers never see half a database.
    tmp = out.with_name(f"{out.name}.{os.getpid()}.tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO regions VALUES (?,?)", regions)
    con.executemany("INSERT INTO countries VALUES (?,?,?)", countries)
    con.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?,?,?)", customers)
    con.executemany("INSERT INTO categories VALUES (?,?,?)", categories)
    con.executemany("INSERT INTO suppliers VALUES (?,?,?)", suppliers)
    con.executemany("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?)", products)
    con.executemany("INSERT INTO warehouses VALUES (?,?,?)", warehouses)
    con.executemany("INSERT INTO promotions VALUES (?,?,?,?,?)", PROMOTIONS)
    con.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?)", orders)
    con.executemany("INSERT INTO order_items VALUES (?,?,?,?,?,?)", items)
    con.executemany("INSERT INTO payments VALUES (?,?,?,?,?,?)", payments)
    con.executemany("INSERT INTO shipments VALUES (?,?,?,?,?,?)", shipments)
    con.executemany("INSERT INTO returns VALUES (?,?,?,?,?,?)", returns)
    con.executemany("INSERT INTO reviews VALUES (?,?,?,?,?)", reviews)
    # the expert-tier tables come from their own random stream, so the rows above never change
    con.executescript(EXTRA_SCHEMA)
    extras = extra_rows(seed, DATA_END, orders, items, shipments, returns, payments, len(customers))
    for table, rows in extras.items():
        marks = ",".join("?" * len(rows[0]))
        con.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
    con.commit()
    con.close()
    os.replace(tmp, out)
    return out


def country_region_index(country_region: dict[str, str], code: str) -> int:
    """Index into REGIONS for a country code."""
    return REGIONS.index(country_region[code])


def db_path(seed: int) -> Path:
    """Where the database for a seed lives by default."""
    return DEFAULT_DATA_DIR / f"shop_seed{seed}.sqlite"


def ensure_db(seed: int) -> Path:
    """Return the database for a seed, building it first if it is missing or older than this script."""
    path = db_path(seed)
    newest = max(Path(__file__).stat().st_mtime, (HERE / "build_extras.py").stat().st_mtime)
    if not path.exists() or path.stat().st_mtime < newest:
        build(seed, path)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--seed", type=int, default=1, help="1 is the practice data; the hidden run uses another"
    )
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    out = build(args.seed, args.out or db_path(args.seed))
    con = sqlite3.connect(out)
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        (n,) = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        print(f"{table:12} {n:>7}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
