# Payments export as CSV

Branch: `pr-1-settlement-export`

Adds `GET /v1/merchants/me/export?start=...&end=...`, which returns every captured payment in
the date range as a CSV file: amount, fee, refunded amount, net, and status.

Tested with the Altyn Books sandbox data (40 payments).
