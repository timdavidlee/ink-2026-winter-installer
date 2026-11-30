# payments-service

Tulpar Pay's payments API. Online merchants in Kazakhstan use it to take card payments,
refund them, and receive daily payouts. The card acquirer (the bank that moves the money)
is called over HTTP from `payments/acquirer.py`.

- `payments/api/`: the HTTP endpoints, one module per resource
- `payments/`: the domain code: money, fees, refund rules, payouts, reports
- `tests/`: pytest, run in CI on every pull request

Run the tests with `uv run pytest`. Lint with `uv run ruff check`.
