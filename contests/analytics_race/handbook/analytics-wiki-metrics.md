# Analytics wiki: metric definitions

*Owner: Data team, with Finance Reporting. Last edited 2026-05-28. This page defines the metrics on the company dashboards. Database definitions (valid order, line amount, net sales, order value, units sold, refunds, gross margin, and so on) are in the database guide and are not repeated here.*

> **Before you start:** read the [finance onboarding notes](finance-onboarding-for-analysts.md) for the fiscal calendar, tax-inclusive prices, and which orders count. Every order-based metric on this page counts **valid orders only**.

## Contents

- Shipping and margin
- Recognized revenue
- Marketing and acquisition
- Customer health
- Support
- Reporting conventions
- SQL tips
- Change log

---

## Shipping and margin

### Allocated shipping

A shipping fee belongs to the whole order, but margin reports are by product, so we share the fee out over the order's lines in proportion to their line amounts.

- For each line of a valid order: **allocated shipping = `shipping_fee_cents` × line amount ÷ order value**, where order value is the sum of the order's line amounts (as in the database guide).
- The allocations of an order's lines add up to its shipping fee.
- Allocated shipping includes tax, like the fee it comes from.

### Marketplace commission

What we owe the marketplace on valid marketplace-channel orders: a percentage of each line amount, **12% for orders placed before 2026-01-01 and 15% for orders placed from 2026-01-01**. See the [agreement summary](marketplace-agreement-summary.md) and the [amendment](marketplace-amendment-2025-11.md) for the detail (no commission on shipping fees; returns do not reduce it). Orders on the web and mobile channels owe no commission.

### Contribution margin

What an order line contributes after its direct costs. Summed over **lines of valid orders**:

**contribution margin = line amount + allocated shipping − `quantity` × `products.unit_cost_cents` − marketplace commission**

- Tax is **not** taken out: line amount and allocated shipping are used as stored, tax included. (Finance asked for this so the metric ties to cash. Yes, we know.)
- Returns are not subtracted.
- For web and mobile lines the commission is zero.
- "Contribution margin in" a period goes by order date, like net sales.
- "Contribution margin per unit" divides a group's contribution margin by its units sold.

---

## Recognized revenue

Revenue as Finance books it, which differs from net sales in three ways: it is **ex-tax**, it is booked when the order **ships** rather than when it is placed, and it is reduced by returns in the period the return is made.

**Recognized revenue in a period** =

- the **ex-tax line amounts** of valid orders whose **first parcel** shipped in the period (the order's earliest `shipments.shipped_at`),
- **minus** the **ex-tax refunds** (`returns.refund_cents`) of returns **made** in the period (by `returned_at`).

Notes:

- Ex-tax uses each order's own tax rate (see the [tax and FX policy](tax-and-fx-policy.md)); a refund uses the rate of the order it refunds.
- An order split into several parcels is recognized in full when its **first** parcel ships.
- An order with no shipment yet is not recognized at all (it will be in a later period).
- A return reduces the period in which it was made, even if the order was recognized in an earlier period.
- Shipping fees are not revenue in this metric.
- For a group of customers (a country, say), both parts are limited to that group: their orders first shipped in the period, minus their returns made in the period.
- In local currency, convert each order's ex-tax amounts, and each refund, at the rate on the date of the order (see the tax and FX policy), whatever the ship or return date.

> **Retired definition.** Until the 2025 audit, dashboards booked revenue by **order date**, tax included. The auditors asked us to change, and from April 2025 the definition above applies to **every period, including periods before the change**. Do not use the order-date version for anything.

---

## Marketing and acquisition

### Marketing spend

The sum of current `marketing_spend` rows in a period, in US dollars, by `spend_date`. The rules (which rows are current, euro cents before 2025-10-01, dividing by the EUR rate) are in the summary at the end of the [agency handover thread](marketing-agency-handover-thread.md). Please read it: the table cannot be summed as it is.

### Customer acquisition cost (CAC)

**CAC for a period = marketing spend in the period ÷ the number of new customers in the period.**

- A new customer in a period is a customer whose **first valid order** falls in the period.
- Spend and new customers are counted over the **same** period (a month, a quarter, a fiscal quarter, a year). We do not lag spend.
- CAC is in US dollars.

---

## Customer health

### Lapsed customer

A customer **lapsed as of date D** has at least one valid order on or before D, and the **date** of their **latest** valid order on or before D was **more than 120 days** before D, counting whole days between dates:

`julianday(D) - julianday(date(latest ordered_at)) > 120`

- Exactly 120 days is **not** lapsed.
- Customers with no valid order on or before D are not lapsed (they never started).
- Orders after D are ignored: "lapsed as of 2025-12-31" uses only orders up to that day.

> **Changed definition.** Until October 2025 the wiki used **90 days**. Growth and Finance agreed to move to **120 days** because our outdoor buyers are seasonal. The 120-day rule now applies to **every as-of date**, including dates before October 2025. The 90-day version is retired.

### 90-day repeat customer and repeat rate

- **90-day repeat customer:** a customer whose **second** valid order came within 90 days of their **first** valid order: `julianday(second ordered_at) - julianday(first ordered_at) <= 90`, on the full timestamps.
- **90-day repeat rate of a cohort:** among the customers whose first valid order falls in the cohort's period, the percentage that are 90-day repeat customers. The second order may fall after the period ends; it still counts if it is within 90 days of the first.
- Cohorts are named by the period of the first valid order ("the FQ1 FY2026 cohort").
- Do not confuse this with the 120-day lapse window above; they answer different questions.

---

## Support

Ticket metrics follow the reporting notes on the [helpdesk migration](helpdesk-migration.md) page. In short:

- **Ticket count:** never count merged duplicates (code 6).
- **Resolved:** code 4, or code 5 closed before 2026-03-01. **Abandoned:** code 5 closed on or after 2026-03-01. Both "in a period" by `closed_at`.
- **Resolution time:** hours from `opened_at` to `closed_at`, resolved tickets only.

---

## Reporting conventions

| What | How we report it |
|---|---|
| Money | US dollars, rounded to 2 decimals at the end |
| Local currency | In units of the currency (euros, yen, pesos), not cents, rounded to 2 decimals |
| Percentages and rates | As a percentage (12.34, not 0.1234), rounded to 2 decimals |
| Hours | Rounded to 2 decimals |
| Fiscal quarters | `FQ1` to `FQ4`. Add the fiscal year (`FQ2 FY2027`) only when the question covers more than one fiscal year |

Round only the final number. No rounding along the way.

## SQL tips

- **Integer division:** in SQLite, `7 / 2` is 3. Multiply by `1.0` before dividing integers.
- **Day differences:** use `julianday()`, as in the definitions above.
- **Dates:** `date(ordered_at)` gives the UTC date of a timestamp; compare dates as `YYYY-MM-DD` strings.
- **Rates on a day:** for "the latest row on or before a date", a correlated subquery with `ORDER BY ... DESC LIMIT 1` is the simplest form.

---

## Change log

- **2026-05-28:** added SQL tips; no definition changed.
- **2026-03-16:** support definitions updated for the new helpdesk (code 5).
- **2025-11-14:** marketplace commission updated for the amendment (15% from 2026-01-01).
- **2025-10-20:** lapsed customer moved from 90 to 120 days, for all as-of dates.
- **2025-04-02:** recognized revenue moved to the first-shipment, ex-tax definition for all periods.
