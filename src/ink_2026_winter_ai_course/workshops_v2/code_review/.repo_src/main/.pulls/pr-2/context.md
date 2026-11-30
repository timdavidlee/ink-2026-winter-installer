# Context: FX quotes (payments/api/fx_quotes.py)

- **Who uses it:** the hosted checkout page, for foreign card holders
- **Traffic:** about 5 calls a second at peak
- **Data:** amounts and currency codes only
- **If it fails:** the checkout page shows the price in tenge only; the payment still works
- **Rollout:** checkout page change behind the `fx_quotes` flag
- **Urgency:** normal
