from datetime import date, datetime
from unittest.mock import MagicMock, patch

from payments.models import Merchant, Payment, Refund
from payments.reports import refund_lines_text, refund_statement_lines

MERCHANT = Merchant("m_altyn", "Altyn Books", 250, "KZ12345")
PAYMENT = Payment("pay_1", "m_altyn", 1_000_000, "KZT", "captured", "acq_1", datetime(2026, 11, 2))


@patch("payments.reports.db")
def test_refund_lines_text_lists_the_items(db):
    db.refund_lines.return_value = [("BAG-02", 1), ("BOOK-17", 2)]
    assert refund_lines_text(MagicMock(), "rf_1") == "1 x BAG-02, 2 x BOOK-17"


@patch("payments.reports.db")
def test_refund_lines_text_counts_the_rest(db):
    db.refund_lines.return_value = [(f"SKU-{i}", 1) for i in range(5)]
    text = refund_lines_text(MagicMock(), "rf_1")
    assert text.endswith("and 2 more")


@patch("payments.reports.db")
def test_full_refund_has_no_items(db):
    db.refund_lines.return_value = []
    assert refund_lines_text(MagicMock(), "rf_1") == ""


@patch("payments.reports.db")
def test_refund_statement_line(db):
    db.refunds_between.return_value = [Refund("rf_1", "pay_1", 90_000, datetime(2026, 11, 3), "x")]
    db.get_payment.return_value = PAYMENT
    db.refund_lines.return_value = [("BOOK-17", 2)]
    lines = refund_statement_lines(MagicMock(), MERCHANT, date(2026, 11, 3))
    assert lines == ["rf_1  pay_1  -900.00 KZT  2 x BOOK-17"]
