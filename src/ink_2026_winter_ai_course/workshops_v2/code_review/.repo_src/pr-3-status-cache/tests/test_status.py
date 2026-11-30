from datetime import datetime
from unittest.mock import patch

from payments import status
from payments.models import Payment

PAYMENT = Payment("pay_1", "m_altyn", 1000, "KZT", "captured", "acq_1", datetime(2026, 11, 2, 9))


def setup_function():
    status._cache.clear()


@patch("payments.status.acquirer.get_status", return_value="captured")
def test_second_read_comes_from_the_cache(get_status):
    assert status.payment_status(PAYMENT) == "captured"
    assert status.payment_status(PAYMENT) == "captured"
    assert get_status.call_count == 1


@patch("payments.status.time.monotonic", side_effect=[0.0, 0.0, 301.0, 301.0])
@patch("payments.status.acquirer.get_status", side_effect=["authorized", "captured"])
def test_cache_expires(get_status, _monotonic):
    assert status.payment_status(PAYMENT) == "authorized"
    assert status.payment_status(PAYMENT) == "captured"
