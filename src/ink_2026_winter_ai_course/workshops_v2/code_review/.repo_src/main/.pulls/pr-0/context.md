# Context: money parsing (payments/money.py)

- **Who uses it:** every endpoint that takes an amount
- **Traffic:** every payment request, about 40 a second at peak
- **Data:** amounts only, no personal data
- **If it fails:** a payment in that currency is refused with 422
- **Rollout:** normal deploy; a new currency is unused until a merchant enables it
- **Urgency:** normal
