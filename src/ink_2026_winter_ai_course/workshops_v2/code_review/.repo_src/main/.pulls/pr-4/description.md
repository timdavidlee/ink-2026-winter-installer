# Merchant refunds endpoint

Branch: `pr-4-merchant-refunds`

Merchants can now refund their own payments through the API, in full or in part:
`POST /v1/payments/{payment_id}/refunds` with `{"amount": "400.00", "reason": "..."}`.

The rules are the same as the support console's (`check_refund`). Tested with a partial refund.
