# Fee quotes for the pricing page

Branch: `pr-7-fee-quotes`

The new pricing page shows merchants the fee on an example payment. `merchant_fee` now returns
the fee in major units (`Decimal("250.00")`) so the page can show it as is, and it takes the
currency. Adds `GET /v1/pricing/fee?amount=10000.00&currency=KZT`.

Tests updated for the new return value.
