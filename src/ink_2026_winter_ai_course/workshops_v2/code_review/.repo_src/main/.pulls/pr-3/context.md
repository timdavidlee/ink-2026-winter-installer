# Context: payment status (payments/status.py)

- **Who uses it:** the merchant dashboard, and the capture and refund endpoints, which check the
  status before they move money
- **Traffic:** about 120 status reads a second at peak, most from dashboards
- **Data:** payment status only
- **If it fails:** a stale status can let a capture or a refund go ahead on a payment that has
  already changed
- **Rollout:** normal deploy to all 6 API replicas behind a load balancer; a merchant's
  requests can land on any replica, and the acquirer also changes statuses on its side
  (refunds from its own console, chargebacks)
- **Urgency:** high: 429s are failing dashboard loads today
