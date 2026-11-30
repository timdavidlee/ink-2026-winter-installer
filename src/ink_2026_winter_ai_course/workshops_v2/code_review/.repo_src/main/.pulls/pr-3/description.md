# Cache payment statuses

Branch: `pr-3-status-cache`

The dashboard polls the status of every payment on screen every few seconds, and we are hitting
the acquirer's limit of 50 status calls a second (PAY-611). This adds:

- a cache in `payment_status`: each status is read from the acquirer at most once every 5 minutes
- `GET /v1/dashboard/statuses?ids=...`, so the dashboard asks for a whole page in one call
