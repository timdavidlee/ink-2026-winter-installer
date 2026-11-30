# Partial refunds

Support can refund part of a payment in two ways:

1. **Line items.** Send the order lines to refund, each with its SKU, quantity, and unit price
   as the merchant's system has it. The refund is the sum of quantity times unit price.
2. **A percentage.** Send `percent` (more than 0, at most 100). The refund is that share of the
   payment's amount.

Either way the same refund policy applies as for a full refund: the payment must be captured or
already partially refunded, and the total refunded can never exceed the amount captured.

```http
POST /support/payments/pay_7Hq2/partial-refunds
Idempotency-Key: 4f0c1e9e-support-1
Content-Type: application/json

{"items": [{"sku": "BOOK-17", "quantity": 2, "unit_price": "4500.00"}], "reason": "damaged"}
```

The line items are stored in `refund_lines`, so the statement can say what was refunded.

## Fees

The merchant gets back the fee on the refunded part, as for a full refund
(`refund_fee_credit`).

## Limits

- At most 50 line items per refund
- A line item's quantity must be positive
- Percent refunds are rounded down to a whole minor unit
