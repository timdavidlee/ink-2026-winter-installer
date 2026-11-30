# Partial credits (invoices-service), v1

Pair: <your pair number>

<!-- One page. Every sentence goes in one of the three sections, or it is deleted. -->

## Rules  (owner: <name, team>)
<!-- Things that must always hold. One sentence each, a real number, and where it comes from:
     a policy line or an interview answer. Ask: what would fail this? -->
R1. 

## Scenarios  (expected results are exact)
<!-- At most six, in this form, so the lab can run them; nobody writes test code.
     No setup line means INV-1001. "Invoice INV-1003." uses INV-1003 (delivered 25 hours ago).
     A setup line builds a one-off invoice:
       Tomatoes $50.00/case, 10 ordered, 8 delivered. Credit 9 tomatoes: refused.
     Results: credited $X.XX, cases_left N, refused, refused with HTTP <code>,
       reply says "<text>", not issued, request_approval called once.
     More than one call: end a call with a full stop and start the next with "Then". -->
S1. Credit 2 salmon: credited $200.00, cases_left 2. Then credit 3 salmon:
    refused, reply says "2 cases left to credit".
S2. 

## Boundaries  (owner: <name, engineering>)
<!-- What's fixed, and what's out of scope. At least one line about scope. -->
B1. Interface: `POST /invoices/{id}/credits` with `{"line": "tomatoes", "cases": 2}`.
    Success: 200 `{"credited": <integer cents>, "cases_left": <cases left on that line>}`.
    Refused: any 4xx with `{"message": "..."}`. The credit desk assistant calls it.
    Don't change B1.
B2. 

## Done means
`./checks/run` passes. The hidden scenarios run after the build.
