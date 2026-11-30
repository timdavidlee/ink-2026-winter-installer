from decimal import Decimal
from unittest.mock import MagicMock, patch

from payments.api.fx_quotes import getQuote
from payments.auth import Caller


@patch("payments.api.fx_quotes.fx.get_rate")
def test_quote(get_rate):
    get_rate.return_value = Decimal("0.0021")
    result = getQuote("kzt", "usd", "10000.00", Caller("m_altyn", frozenset()), MagicMock())
    assert result["quote"] == "USD"
    assert result["quote_amount_minor"] == 2132
