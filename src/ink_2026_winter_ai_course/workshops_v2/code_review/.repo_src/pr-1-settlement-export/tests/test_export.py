import csv
import io
from datetime import date, datetime
from unittest.mock import MagicMock, patch

from payments.api.merchants import EXPORT_COLUMNS, export_payments
from payments.auth import Caller
from payments.models import Merchant, Payment, Refund

MERCHANT = Merchant("m_altyn", "Altyn Books", 250, "KZ12345")
CAPTURED = datetime(2026, 11, 2, 9)
PAYMENT = Payment("pay_1", "m_altyn", 1_000_000, "KZT", "captured", "acq_1", CAPTURED)
CALLER = Caller("m_altyn", frozenset())


@patch("payments.api.merchants.db")
def test_export_has_one_row_per_payment(db):
    db.get_merchant.return_value = MERCHANT
    db.payments_between.return_value = [PAYMENT]
    refund = Refund("rf_1", "pay_1", 100_000, datetime(2026, 11, 3), "damaged")
    db.refunds_for.return_value = [refund]
    response = export_payments(date(2026, 11, 1), date(2026, 11, 30), CALLER, MagicMock())
    rows = list(csv.reader(io.StringIO(response.body.decode())))
    assert rows[0] == EXPORT_COLUMNS
    assert rows[1][2:6] == ["10000.00 KZT", "250.00 KZT", "1000.00 KZT", "8750.00 KZT"]
