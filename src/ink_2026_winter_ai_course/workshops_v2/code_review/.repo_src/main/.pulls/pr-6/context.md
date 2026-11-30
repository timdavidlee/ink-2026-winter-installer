# Context: support refunds (payments/api/support.py, payments/partial_refunds.py)

- **Who uses it:** Tulpar Pay's support team, about 40 people, through the support console
- **Traffic:** about 300 refunds a day, a third of them partial once this ships
- **Data:** moves money back to card holders; merchants reconcile every refund to the tiyin
- **If it fails:** a refund that is off by even one tiyin breaks the merchant's reconciliation
  and opens a ticket; a refund that is too large is a direct loss
- **Rollout:** support console, on for all support staff
- **Urgency:** normal
