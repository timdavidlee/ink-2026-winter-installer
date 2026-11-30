# Context: fees (payments/fees.py)

- **Who uses it:** daily payouts (`settlement.py`), monthly statements (`reports.py`), and now
  the pricing page
- **Traffic:** payouts run once a day for every merchant; statements on demand
- **Data:** fees and payout amounts
- **If it fails:** a wrong fee makes every merchant's payout wrong
- **Rollout:** normal deploy
- **Urgency:** low
