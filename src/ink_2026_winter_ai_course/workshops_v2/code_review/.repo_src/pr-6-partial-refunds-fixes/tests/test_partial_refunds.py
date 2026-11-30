from datetime import datetime
from decimal import Decimal

import pytest

from payments.models import Payment
from payments.partial_refunds import (
    MAX_LINE_ITEMS,
    LineItem,
    describe,
    line_items_minor,
    percent_minor,
)

PAYMENT = Payment("pay_1", "m_altyn", 1_000_000, "KZT", "captured", "acq_1", datetime(2026, 11, 2))


def test_line_items():
    items = [LineItem(sku="BOOK-17", quantity=2, unit_price="4500.00")]
    assert line_items_minor(items, "KZT") == 900_000


def test_several_line_items():
    items = [
        LineItem(sku="BOOK-17", quantity=1, unit_price="4500.00"),
        LineItem(sku="BAG-02", quantity=3, unit_price="250.50"),
    ]
    assert line_items_minor(items, "KZT") == 525_150


def test_percent():
    assert percent_minor(PAYMENT, Decimal("25")) == 250_000


def test_describe():
    items = [
        LineItem(sku="BOOK-17", quantity=2, unit_price="4500.00"),
        LineItem(sku="BAG-02", quantity=1, unit_price="250.00"),
    ]
    assert describe(items) == "2 x BOOK-17, 1 x BAG-02"


def test_prices_with_cents_are_exact():
    items = [LineItem(sku="PEN-1", quantity=1, unit_price="19.99")]
    assert line_items_minor(items, "USD") == 1999


def test_percent_rounds_down():
    assert percent_minor(PAYMENT, Decimal("33.333")) == 333_330


def test_too_many_line_items():
    items = [LineItem(sku=f"S{i}", quantity=1, unit_price="1.00") for i in range(MAX_LINE_ITEMS + 1)]
    with pytest.raises(ValueError):
        line_items_minor(items, "KZT")
