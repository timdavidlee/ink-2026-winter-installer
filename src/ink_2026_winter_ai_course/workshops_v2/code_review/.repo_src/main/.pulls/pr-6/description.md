# Partial refunds, plus a rename and dependency bumps

Branch: `pr-6-partial-refunds`

Support can now refund part of a payment, by line items or by percentage
(`POST /support/payments/{id}/partial-refunds`). See `docs/partial-refunds.md`.

While I was in there:
- renamed `Caller` to `ApiCaller` (the webhook caller arrives next release)
- renamed `refund_rules.py` to `refund_policy.py`, `check_refund` to `evaluate_refund`
- bumped fastapi, httpx, pydantic, pytest and ruff, and regenerated `uv.lock`

All tests pass.
