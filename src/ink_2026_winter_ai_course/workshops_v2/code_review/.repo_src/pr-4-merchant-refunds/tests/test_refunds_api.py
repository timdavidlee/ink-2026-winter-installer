from datetime import datetime
from unittest.mock import MagicMock, patch

from payments.api.refunds import RefundRequest, create_refund
from payments.auth import Caller
from payments.models import Payment

PAYMENT = Payment("pay_1", "m_altyn", 100000, "KZT", "captured", "acq_1", datetime(2026, 11, 2, 9))
CALLER = Caller("m_altyn", frozenset({"refunds"}))


@patch("payments.api.refunds.db")
@patch("payments.api.refunds.httpx.post")
def test_partial_refund(post, db):
    db.get_payment.return_value = PAYMENT
    db.refunds_for.return_value = []
    post.return_value = MagicMock(status_code=200, json=lambda: {"id": "acq_rf_1"})
    result = create_refund("pay_1", RefundRequest(amount="400.00"), CALLER, MagicMock())
    assert result["amount_minor"] == 40000
    assert result["remaining_minor"] == 60000
    db.set_payment_status.assert_called_once_with(
        db.set_payment_status.call_args.args[0], "pay_1", "partially_refunded"
    )
