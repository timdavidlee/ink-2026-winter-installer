# Tax and FX policy for reporting

*Owner: Finance Operations (Tax, Treasury). Last updated 2026-04-02. Supersedes the "Tax FAQ" page of 2024, which has been archived.*

This policy says how reporting treats indirect tax (VAT, GST, sales tax) and foreign exchange. It applies to every report and analysis that Finance signs off, and we ask the data team to follow it in dashboards too. It does not cover how tax is filed with each authority; that is the Tax team's business and is out of scope here.

## 1. Background

Kestrel sells to customers in fifteen countries. All our prices are set and stored in **US dollars**, and every price **includes** the indirect tax of the customer's country (see the [finance onboarding notes](finance-onboarding-for-analysts.md)). We remit that tax to each country; it is never our income. That is why many finance measures take the tax out.

Customers outside the US are shown prices in their local currency at checkout, but the order is stored in US dollars. Local currency figures in reports are therefore always **derived** from the dollar amounts with our exchange rates.

## 2. Tax rates

### 2.1 The tax rate table

The `tax_rates` table holds one row per country per rate change.

- **Units:** `rate_bp` is the rate in **basis points**, that is, hundredths of a percent. A value of 1900 is 19.00%, 800 is 8.00%, and 0 is no tax. To get the rate as a fraction, divide by 10,000.
- **Dates:** a row applies from its `valid_from` date until the day before the next row for the same country. The last row for a country applies until further notice. There is no `valid_to` column; you work the end out from the next row.

Rate changes are announced on the [country tax notices](country-tax-notices.md) page and then loaded into the table, so the table is complete.

### 2.2 Which rate applies to an order

An order is taxed at the rate of the **customer's country**, using the table row whose `valid_from` is the latest one **on or before the order date**. The rate is fixed when the order is placed: a later rate change does not touch orders already placed, even if they ship after the change.

Everything that belongs to an order uses that order's rate: its lines, its discounts, its shipping fee, and any refund on it. A refund paid in a later period still uses **the rate of the order it refunds**, never the rate on the refund date.

### 2.3 Taking tax out of an amount

Because stored amounts already include tax, the tax inside an amount is **not** `amount × rate`. With the rate as a fraction r (that is, `rate_bp / 10000`):

- **Tax contained in an amount** = amount × r / (1 + r). In basis points: `amount * rate_bp / (10000 + rate_bp)`.
- **Ex-tax amount** = amount / (1 + r). In basis points: `amount * 10000 / (10000 + rate_bp)`.
- The two add back up to the amount.

Worked example: a line amount of $119.00 in Germany at 1900 basis points contains 119.00 × 1900 / 11900 = $19.00 of tax, and its ex-tax amount is $100.00. Multiplying 119.00 by 19% would give $22.61, which is wrong.

### 2.4 Tax measures

| Measure | Rule |
|---|---|
| Tax collected | The tax contained in net sales **plus** the tax contained in shipping fees, over valid orders. Tax is taken out of each order's lines and shipping fee at that order's own rate, then summed. "Tax collected in" a period goes by order date |
| Ex-tax net sales | Net sales with the tax taken out of **each line** at its order's rate. Shipping fees are not part of net sales, so they are not in ex-tax net sales either |
| Ex-tax refund | A return's `refund_cents` with tax taken out at the rate of the order it refunds |

Do not take tax out of a period's total with one blended rate: in a period that straddles a rate change, that gives the wrong answer. Work line by line (or order by order), at each order's rate.

## 3. Foreign exchange

### 3.1 Local currencies

The `currencies` table gives the local currency of each country by ISO code. Four countries (Germany, France, the Netherlands, and Spain) share the euro (`EUR`); the US is `USD`. A customer's local currency is the currency of their country on the customer record.

### 3.2 The exchange rate table

Treasury loads one rate per currency per **business day** into `fx_rates`.

- **Direction:** `rate` is the number of units of the currency that **one US dollar buys** on `rate_date`. A EUR rate of 0.92 means $1 = €0.92. A JPY rate of 148.0 means $1 = ¥148. This is the convention our bank quotes; please do not invert the table.
- **Weekdays only:** rates are published Monday to Friday. There are **no Saturday or Sunday rows**, and none for holidays where the bank published nothing (in practice our feed has every weekday).
- **US dollar:** there are no `USD` rows. Its rate is 1.

### 3.3 The rate for a given day

The exchange rate on a day is the row for the currency with the **latest `rate_date` on or before that day**. On a weekday that is the day's own rate; on a Saturday or Sunday it is the preceding Friday's rate. Never use the next Monday's rate, and never drop an order because its date has no row.

### 3.4 Converting to local currency

To express a dollar amount in local currency, **multiply** the dollar amount by the rate.

- **Each order at its own date:** convert each order's amounts at the rate on that **order's date** (section 3.3), then add up. Do not add up a month or a year of dollars and convert the total at one rate, whether the first day's, the last day's, or an average. That is the most common mistake we see, and on a currency that moves (the Argentine peso, for example) it can be badly wrong.
- **Refunds:** a refund converts at the rate on the date of **the order it refunds**, not at the rate on the refund date.
- **Averages:** an average in local currency (for example average order value) converts each order at its own date first, then divides by the count.
- **Units:** local currency figures are reported in units of that currency (euros, yen, pesos), **not** in cents, rounded to 2 decimals at the end.
- **Ex-tax in local currency:** take the tax out in dollars first (section 2.3), then convert; the order of the two steps gives the same answer, since both are multiplications per order.

### 3.5 Converting the other way

Converting a foreign amount **to** US dollars is the reverse: **divide** the foreign amount by the rate on the relevant day. The only place this comes up in reporting is marketing spend billed in euros (see the [agency handover thread](marketing-agency-handover-thread.md)).

## 4. Questions

Tax: Dmitri Volkov. FX and rates: Ana Lucía Ferreira. Anything about how a report applies this policy: #fin-reporting.

## Change log

- **2026-04-02:** added the worked example in 2.3 after two dashboards multiplied by the rate.
- **2025-11-18:** clarified that refunds use the rate of the order they refund, for both tax and FX.
- **2025-03-10:** first version, replacing the 2024 Tax FAQ.
