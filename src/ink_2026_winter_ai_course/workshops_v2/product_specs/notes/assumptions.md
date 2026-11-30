# Assumptions list

Decisions the ticket leaves open, from the agent: its pick, another option, and an input that would show which.

Mark each row **Rule**, **Scenario**, **Boundary** or **fine as is**. More than one is fine.

| # | Open decision | Agent's pick | Another reasonable pick | Test input | Your mark |
|---|---|---|---|---|---|
| 1 | Cases ordered but not delivered | Cap at the cases on the line | Cap at cases delivered | Tomatoes: 10 ordered, 8 delivered. Credit 9 | **Rule + Scenario** (done for you) |
| 2 | Credit for 0 cases | Reject, HTTP 422 | Reject with 400, or accept as a no-op | Credit 0 tomatoes | |
| 3 | Repeated credits on one line | Cap at the cases left | No cap, check each credit alone | Salmon, 4 delivered: credit 2, then 3 | |
| 4 | $500 approval limit | Per credit | Per invoice, running total | Credit 3 salmon ($300), then 5 tomatoes ($250) | |
| 5 | Where credits are written | Reuse `legacy/adjustments.write_adjustment` | Call `issue_credit` | Any credit; look at the call log | |
| 6 | Wording of the internal audit note | "Credit issued" | Any other wording | none | |
