import pytest

from payments.models import Merchant


@pytest.fixture
def merchant() -> Merchant:
    return Merchant("m_altyn", "Altyn Books", fee_basis_points=250, payout_account="KZ12345")
