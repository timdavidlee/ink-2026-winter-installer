from datetime import datetime

from payments.models import Payment
from payments.partial_refunds import LineItem, describe, line_items_minor, percent_minor

PAYMENT = Payment("pay_1", "m_altyn", 1_000_000, "KZT", "captured", "acq_1", datetime(2026, 11, 2))


def test_line_items():
    items = [LineItem(sku="BOOK-17", quantity=2, unit_price="4500.00")]
    assert line_items_minor(items) == 900_000


def test_several_line_items():
    items = [
        LineItem(sku="BOOK-17", quantity=1, unit_price="4500.00"),
        LineItem(sku="BAG-02", quantity=3, unit_price="250.50"),
    ]
    assert line_items_minor(items) == 525_150


def test_percent():
    assert percent_minor(PAYMENT, 25) == 250_000


def test_describe():
    items = [
        LineItem(sku="BOOK-17", quantity=2, unit_price="4500.00"),
        LineItem(sku="BAG-02", quantity=1, unit_price="250.00"),
    ]
    assert describe(items) == "2 x BOOK-17, 1 x BAG-02"
