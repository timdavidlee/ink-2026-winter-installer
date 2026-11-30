from dataclasses import replace
from datetime import datetime, timedelta

from payments.clock import now
from payments.models import Payment, Refund
from payments.refund_rules import check_refund


def _payment(status="captured", amount=100000) -> Payment:
    captured = now() - timedelta(days=3)
    return Payment("pay_1", "m_altyn", amount, "KZT", status, "acq_1", captured)


def test_full_refund_is_allowed():
    assert check_refund(_payment(), [], 100000).ok


def test_refund_over_the_remaining_balance_is_refused():
    earlier = [Refund("rf_1", "pay_1", 60000, datetime(2026, 11, 3), "damaged")]
    decision = check_refund(_payment(), earlier, 50000)
    assert not decision.ok


def test_failed_payment_cannot_be_refunded():
    assert not check_refund(_payment(status="failed"), [], 100).ok


def test_refund_inside_the_window_is_allowed():
    recent = replace(_payment(), captured_at=now() - timedelta(days=29))
    assert check_refund(recent, [], 100).ok


def test_refund_after_the_window_is_refused():
    old = replace(_payment(), captured_at=now() - timedelta(days=31))
    decision = check_refund(old, [], 100)
    assert not decision.ok
    assert "window" in decision.reason
