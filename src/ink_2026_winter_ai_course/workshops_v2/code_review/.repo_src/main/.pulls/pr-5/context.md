# Context: refund rules (payments/refund_rules.py)

- **Who uses it:** every refund path: the support console and the merchant API
- **Traffic:** about 2 refund requests a second at peak
- **Data:** payments and their refunds
- **If it fails:** a wrong refusal blocks a refund the card holder is owed; a wrong approval is
  rejected by the acquirer later and fixed by hand
- **Rollout:** normal deploy
- **Urgency:** normal
