# Welcome to Finance: onboarding notes for analysts

*Owner: Finance Operations. Last updated 2026-05-12.*

Hi, and welcome! This page is the first thing we send every new analyst who works with finance numbers, whether you sit in Finance, in Growth, or in the data team. It is not a full manual. It tells you how we think about the calendar, about prices, and about which orders count, and it points you to the pages that hold the detailed rules.

Please read it end to end once. Most of the questions we get in our first weeks with a new analyst are answered somewhere below.

## Who we are

Finance Operations is eleven people across Accounts Payable, Accounts Receivable, Tax, and Reporting. Reporting (four people) owns the monthly close pack and the definitions that the analytics wiki repeats. When the wiki and this page disagree, tell us: one of them is out of date, and we will fix it. (As of the date above, they agree.)

- **Reporting lead:** Priya Raman
- **Tax:** Dmitri Volkov (indirect tax, all countries)
- **Treasury and FX:** Ana Lucía Ferreira
- **Close calendar questions:** the #fin-close channel

## The fiscal calendar

Kestrel does not use the calendar year for its financial year. Our fiscal year starts on **1 February** and ends on **31 January** of the following calendar year. We moved to this calendar in 2024 so that the whole holiday peak, including January returns, falls inside one fiscal year.

A fiscal year is named after the calendar year in which it **ends**. So the year that started on 1 February 2025 and ended on 31 January 2026 is **FY2026**, not FY2025. New analysts get this wrong more than anything else on this page, so it is worth reading twice. FY2027 started on 1 February 2026.

Each fiscal year has four fiscal quarters of three calendar months:

| Fiscal quarter | Months |
|---|---|
| FQ1 | February, March, April |
| FQ2 | May, June, July |
| FQ3 | August, September, October |
| FQ4 | November, December, January |

So "FQ4 FY2026" means 1 November 2025 to 31 January 2026, and "FQ1 FY2027" means 1 February 2026 to 30 April 2026. We always write the fiscal quarter as FQ1 to FQ4, with the fiscal year after it.

When someone says plain "Q1", "Q2", "Q3", or "Q4" with no "F", they mean a **calendar** quarter (Q1 is January to March, and so on), the same as everywhere else in the business. Likewise a plain year ("2025", "in 2026") is a **calendar** year; a fiscal year always carries "FY". Older slide decks from before 2024 sometimes say "FY" for a January-to-December year; that usage is retired and nothing in current reporting uses it.

## Prices include tax

Every amount a customer sees at Kestrel already includes the tax of the customer's country. That is true of the list price on a product page, of the price stored on an order line, of discounts, of the shipping fee, and of refunds. When you see a line amount in the data, the tax is inside it. (The US is no exception in principle: its rate in our tax table is simply zero.)

This matters every time someone asks about tax or about sales "before tax". You cannot get the tax by multiplying an amount by the rate, because the amount already contains the tax. The [tax and FX policy](tax-and-fx-policy.md) shows how to take the tax out.

**Words people use for the same thing.** You will hear several names for amounts with the tax taken out. They all mean the same thing, and we use **ex-tax** in reports:

- ex-tax
- ex-VAT (the Europeans on the team say this, even for non-VAT countries)
- net of tax
- pre-tax
- tax-exclusive

The amounts as stored (tax included) are called "tax-inclusive". (Do not call them "gross": gross sales is a different measure in the database guide, before discounts.) Careful: "net sales" in our reporting is **not** "net of tax". Net sales is the measure defined in the database guide (line amounts of valid orders), and it **includes** tax. Ex-tax net sales is net sales with the tax taken out.

## Which orders count

Every finance measure that is built from orders counts **valid orders only**: orders whose status is not `cancelled`, exactly as the database guide defines a valid order. That includes tax collected, allocated shipping, marketplace commission, contribution margin, and recognized revenue, as well as plain net sales. Nobody in Finance ever wants a cancelled order in a number. If a definition somewhere forgets to say "valid orders", it still means valid orders.

All the definitions in the database guide (valid order, line amount, net sales, order value, and so on) keep their meaning in finance reporting. The finance pages add measures on top; they never redefine those.

## Dates and periods

- **Which date:** when a measure is "in" a period (a month, a quarter, a fiscal year), we use the date of the timestamp the measure is about. For anything about orders, that is the order date (`ordered_at`), unless the definition names another timestamp (recognized revenue uses the shipment date, for example, and support tickets use their own timestamps).
- **Time zone:** all our timestamps are stored in UTC, and the date part in UTC is the date. We do not shift anything to local time.
- **Snapshot:** the data we report from is a snapshot that ends on **30 June 2026**. "Up to the snapshot" means up to and including that day.

## Customers

- **A customer's country** is the country on the customer record (`customers.country_code`) as it stands in the snapshot. We do not track country history, so a customer who moved is counted in their current country for all past orders too. The same goes for the other customer attributes, such as loyalty tier.
- **A new customer in a period** is a customer whose **first valid order** falls in that period, whether the period is a month, a calendar quarter, a fiscal quarter, or a fiscal year. Sign-up date does not matter.

## Precision

Keep full precision through every step of a calculation and round only the number you report. Do not round tax line by line, do not round converted amounts order by order, and do not round a rate before you use it. The close pack reports money in US dollars to 2 decimal places and percentages to 2 decimal places.

## Where the detailed rules live

| Topic | Page |
|---|---|
| Tax rates, taking tax out, exchange rates, local currency | [Tax and FX policy](tax-and-fx-policy.md) |
| Tax rate changes in particular countries | [Country tax notices](country-tax-notices.md) |
| Marketplace commission | [Marketplace agreement summary](marketplace-agreement-summary.md) and its [amendment](marketplace-amendment-2025-11.md) |
| Marketing spend and its billing currency | [Agency handover thread](marketing-agency-handover-thread.md) |
| Support tickets and status codes | [Helpdesk migration](helpdesk-migration.md) |
| Metric definitions (margin, recognized revenue, CAC, lapsed and repeat customers) | [Analytics wiki: metric definitions](analytics-wiki-metrics.md) |

## Your first two weeks

- **Week 1:** shadow the month-end close with Reporting. You will see the close checklist, the reconciliation between the order data and the payment processor, and the review meeting with the CFO on the fifth working day.
- **Week 2:** build the "net sales by fiscal quarter" table from scratch and compare it with the last close pack. If your numbers differ, the usual causes are (in order): calendar quarters used in place of fiscal quarters, cancelled orders left in, and rounding along the way.
- **Access:** request read access to the analytics database through the IT access form (see the IT page). Finance does not grant database access itself.

Welcome aboard, and ask questions early. Nobody minds.
