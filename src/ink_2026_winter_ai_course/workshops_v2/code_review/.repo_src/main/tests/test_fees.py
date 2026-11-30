from payments.fees import MIN_FEE_MINOR, merchant_fee, refund_fee_credit


def test_fee_is_a_share_of_the_amount(merchant):
    assert merchant_fee(merchant, 1_000_000) == 25_000


def test_small_payments_pay_the_minimum_fee(merchant):
    assert merchant_fee(merchant, 1000) == MIN_FEE_MINOR


def test_refund_credit(merchant):
    assert refund_fee_credit(merchant, 1_000_000) == 25_000
