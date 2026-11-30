from datetime import datetime

from payments.models import Payment, Refund
from payments.refund_policy import evaluate_refund


def _payment(status="captured", amount=100000) -> Payment:
    return Payment("pay_1", "m_altyn", amount, "KZT", status, "acq_1", datetime(2026, 11, 2, 9))


def test_full_refund_is_allowed():
    assert evaluate_refund(_payment(), [], 100000).ok


def test_refund_over_the_remaining_balance_is_refused():
    earlier = [Refund("rf_1", "pay_1", 60000, datetime(2026, 11, 3), "damaged")]
    decision = evaluate_refund(_payment(), earlier, 50000)
    assert not decision.ok


def test_failed_payment_cannot_be_refunded():
    assert not evaluate_refund(_payment(status="failed"), [], 100).ok
