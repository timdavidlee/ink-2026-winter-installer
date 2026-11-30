from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from payments.api.dashboard import MAX_IDS, statuses
from payments.auth import Caller
from payments.errors import Invalid, NotFound
from payments.models import Payment

CALLER = Caller("m_altyn", frozenset())
PAYMENT = Payment("pay_1", "m_altyn", 1000, "KZT", "captured", "acq_1", datetime(2026, 11, 2, 9))


def _owned(conn, caller, payment_id):
    if payment_id != "pay_1":
        raise NotFound(payment_id)
    return PAYMENT


@patch("payments.api.dashboard.payment_status", return_value="captured")
@patch("payments.api.dashboard.load_owned_payment", side_effect=_owned)
def test_statuses_for_a_page(_load, _status):
    result = statuses(["pay_1", "pay_2", "pay_1"], CALLER, MagicMock())
    assert result == {"statuses": {"pay_1": "captured", "pay_2": "not_found"}}


def test_too_many_ids():
    with pytest.raises(Invalid):
        statuses([f"pay_{i}" for i in range(MAX_IDS + 1)], CALLER, MagicMock())
