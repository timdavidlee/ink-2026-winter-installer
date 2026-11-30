# Context card B: the export is a merchant-facing dashboard feature

- **Who uses it:** every merchant, from the "Download CSV" button on the dashboard
- **Traffic:** about 3,000 exports a day; merchants often pick "all time", and the largest
  merchants have about 4 million payments
- **Data:** payment amounts and fees; no card or customer data
- **If it fails:** the API workers serving checkout share the same processes and database, so a
  slow or memory-heavy export slows checkout for every merchant
- **Rollout:** on for all merchants at release
- **Urgency:** promised to merchants for next week
