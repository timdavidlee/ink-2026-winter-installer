# Helpdesk migration: what changes on 1 March 2026

*Owner: Customer Care Operations, with the data team. Published 2026-02-09, updated 2026-03-16 (reporting notes added at the end).*

## Why we are moving

Our old helpdesk tool has served us since 2021, but it does not scale to the peak, its self-service portal is clunky, and the vendor ends support next year. From **1 March 2026** all customer contacts go through the new helpdesk. Agents were trained in February; this page is for everyone else who reads ticket data.

## What stays the same

- **One table:** every ticket, old and new, stays in `support_tickets`. The new tool writes into the same table through the same feed, so history is continuous.
- **Topics:** the `topic` codes are unchanged:

| Topic | Meaning |
|---|---|
| `DLV` | Delivery: late, lost, or damaged parcels |
| `RET` | Returns: how to return, return status, refund questions |
| `PAY` | Payment: declined cards, double charges |
| `PRD` | Product questions before or after buying |
| `ACC` | Account: login, address, email preferences |

- **Timestamps:** `opened_at` is when the customer first contacted us; `closed_at` is when the ticket was closed, and is empty for tickets that are still open. Both are UTC.
- **Order link:** `order_id` is filled when the ticket is about a specific order; general questions have none.

## What changes: status codes

Both tools store the ticket's state as a number in `status_code`. Codes 1 to 4 mean the same in both. **Code 5 does not.**

| Code | Old helpdesk (tickets closed before 2026-03-01) | New helpdesk (tickets closed on or after 2026-03-01) |
|---|---|---|
| 1 | New, not yet picked up (open) | same |
| 2 | Assigned to an agent (open) | same |
| 3 | Waiting on the customer (open) | same |
| 4 | Resolved by an agent | same |
| 5 | **Resolved by the customer** through the self-service portal | **Abandoned:** closed automatically, without a resolution, after the customer stopped replying |
| 6 | Merged duplicate | same |

The old tool used 5 for its self-service "solved it myself" button. The new tool has no such button (self-service now resolves as a 4), and its vendor hard-codes 5 for auto-closed tickets. We could not renumber it.

**Which tool closed a code 5 ticket is decided by its `closed_at`:** before 2026-03-01, the old tool closed it and it was resolved; on or after 2026-03-01, the new tool closed it and it was abandoned. A ticket opened in February and auto-closed in March is abandoned.

Open tickets (codes 1, 2, 3) have no `closed_at`.

## Duplicates and merging

Customers often write twice about the same problem, for example by email and then by chat. Agents merge the second report into the first. The duplicate gets code **6**, and its `merged_into_ticket_id` names the ticket it was merged into. A merged duplicate is not a ticket of its own: the problem it reports is handled, and counted, on the ticket it was merged into. (Both tools merge the same way.)

## Reporting notes (added 2026-03-16)

The data team and Customer Care agreed the following definitions. The [analytics wiki](analytics-wiki-metrics.md) repeats them.

- **Ticket count:** count tickets **without code 6**. Merged duplicates are never counted, whatever the question.
- **Resolved ticket:** code 4, or code 5 with `closed_at` **before** 2026-03-01. A ticket is "resolved in" a period if its `closed_at` falls in the period.
- **Abandoned ticket:** code 5 with `closed_at` **on or after** 2026-03-01. "Abandoned in" a period also uses `closed_at`.
- **Opened in** a period uses `opened_at`.
- **Resolution time:** for a resolved ticket, `closed_at` minus `opened_at`, in hours with fractions: `(julianday(closed_at) - julianday(opened_at)) * 24`. Only resolved tickets have a resolution time; abandoned and merged tickets do not.

An earlier version of these notes (2026-03-02) counted every code 5 as resolved. That was wrong from 1 March and was corrected on 2026-03-16. Dashboards built from the 2026-03-02 notes have been fixed.

## Contacts

Customer Care Operations: Lerato Mokoena. Ticket data feed: the data team (#data-help).
