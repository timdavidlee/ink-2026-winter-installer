# Context: merchant refunds (payments/api/refunds.py)

- **Who uses it:** merchants' servers, with the merchant's API key
- **Traffic:** about 2 refunds a second at peak
- **Data:** moves money back to card holders
- **If it fails:** a wrong refund is a direct loss; the acquirer does not reverse refunds
- **Rollout:** on for all merchants at release
- **Urgency:** normal
