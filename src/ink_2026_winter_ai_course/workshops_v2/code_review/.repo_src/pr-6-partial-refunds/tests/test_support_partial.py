from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from payments.api.support import PartialRefundBody, support_partial_refund
from payments.auth import ApiCaller
from payments.errors import Invalid
from payments.models import Payment
from payments.partial_refunds import LineItem

SUPPORT = ApiCaller("m_altyn", frozenset({"support"}))
PAYMENT = Payment("pay_1", "m_altyn", 1_000_000, "KZT", "captured", "acq_1", datetime(2026, 11, 2))


def test_needs_items_or_percent():
    with pytest.raises(Invalid):
        support_partial_refund("pay_1", PartialRefundBody(reason="x"), "k1", SUPPORT, MagicMock())


def test_not_both():
    body = PartialRefundBody(
        items=[LineItem(sku="A", quantity=1, unit_price="1.00")], percent=10, reason="x"
    )
    with pytest.raises(Invalid):
        support_partial_refund("pay_1", body, "k1", SUPPORT, MagicMock())


@patch("payments.api.support.idempotency.run_once", side_effect=lambda c, m, k, r, work: r)
@patch("payments.api.support.db")
@patch("payments.api.support.load_owned_payment", return_value=PAYMENT)
def test_percent_refund_amount(_load, db, _once):
    db.refunds_for.return_value = []
    body = PartialRefundBody(percent=10, reason="damaged")
    request = support_partial_refund("pay_1", body, "k1", SUPPORT, MagicMock())
    assert request["amount_minor"] == 100_000
