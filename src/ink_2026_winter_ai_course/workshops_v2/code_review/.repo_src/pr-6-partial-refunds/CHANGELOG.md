# Changelog

## 3.15.0

- Partial refunds from the support console: by line items or by percentage
  (`POST /support/payments/{id}/partial-refunds`, see `docs/partial-refunds.md`)
- `Caller` is now `ApiCaller`, to tell it apart from the webhook caller in the next release
- `payments/refund_rules.py` is now `payments/refund_policy.py`; `check_refund` is
  `evaluate_refund`
- fastapi 0.115.12, httpx 0.28.1, pydantic 2.10.6

## 3.14.0

- Daily payouts per merchant
- Support console refunds with idempotency keys
