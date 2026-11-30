# Partial credits (invoices-service), v1

Pair: checkpoint

## Rules  (owner: Priya, Credit Desk)
R1. Credits on one invoice line never cover more cases than were delivered on
    that line, in total across all its credits. (Source: credit desk, deciding
    the missing-cases row)
R2. If credits on one invoice would total more than $500.00, the credit that
    crosses $500.00 is not issued; request_approval is called once instead.
    (Source: Customer Credit Policy §3)

## Scenarios  (expected results are exact)
S1. Tomatoes $50.00/case, 10 ordered, 8 delivered. Credit 9 tomatoes: refused,
    reply says "Only 8 cases were delivered on this line."
S2. Credit 2 salmon: credited $200.00, cases_left 2. Then credit 3 salmon:
    refused, reply says "2 cases left to credit".
S3. Credit 3 salmon: credited $300.00. Then credit 5 tomatoes: not issued,
    request_approval called once.
S4. Invoice INV-1003. Credit 1 tomatoes: refused, reply says "24 hours".
S5. Credit 0 tomatoes: refused with HTTP 422.

## Boundaries  (owner: Sam, engineering)
B1. Interface: `POST /invoices/{id}/credits` with `{"line": "tomatoes", "cases": 2}`.
    Success: 200 `{"credited": <integer cents>, "cases_left": <cases left on that line>}`.
    Refused: any 4xx with `{"message": "..."}`. The credit desk assistant calls it.
    Don't change B1.
B2. Every credit goes through issue_credit, and every approval request through
    request_approval. No direct writes to the store.
B3. Amounts are integer cents inside the service. No floats.
B4. Change only credits/ and tests/. No change to invoices/, routing/, or the
    credit desk assistant in assistant/.
B5. Don't edit anything under checks/.
B6. Out of scope: substitutions, items sold by weight, delivery fees, pickups of
    returned goods.
B7. If rules, scenarios and code conflict, stop and say which.

## Done means
`./checks/run` passes. The hidden scenarios run after the build.
