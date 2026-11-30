from decimal import Decimal

from payments.fees import merchant_fee, refund_fee_credit


def test_fee_is_a_share_of_the_amount(merchant):
    assert merchant_fee(merchant, 1_000_000) == Decimal("250.00")


def test_small_payments_pay_the_minimum_fee(merchant):
    assert merchant_fee(merchant, 1000) == Decimal("50.00")


def test_refund_credit(merchant):
    assert refund_fee_credit(merchant, 1_000_000) == 25_000


def test_fee_in_dollars(merchant):
    assert merchant_fee(merchant, 400_000, "USD") == Decimal("100.00")
