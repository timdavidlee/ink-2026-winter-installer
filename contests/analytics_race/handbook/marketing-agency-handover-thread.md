# Email thread: marketing agency handover and the spend table

*Saved to the handbook by Finance Operations on 2026-01-20, because people keep asking the questions this thread answers. Messages are oldest first. Signatures and disclaimers removed. The last message summarises the rules; if you read only one message, read that one.*

---

**From:** Marta Jansen (Growth)
**To:** Finance Reporting; Data team
**Date:** 2025-08-18
**Subject:** Agency change from October

Hi all,

As agreed at the leadership offsite, we are moving our paid media from Van Leeuwen Media in Rotterdam to Brightline Performance in Denver. Van Leeuwen will run everything for spend dated up to and including **30 September 2025**. Brightline takes over for spend dated from **1 October 2025**. Same five channels (search, social, affiliate, email, display), same weekly cadence.

One thing for the data team: Van Leeuwen invoices us in **euros**, and their feed into `marketing_spend` has always been in euro cents. Brightline invoices in US dollars. Can we keep one table?

Marta

---

**From:** Kenji Watanabe (Data team)
**Date:** 2025-08-19
**Subject:** RE: Agency change from October

Marta, yes, one table. We'll load Brightline's feed into the same `marketing_spend` table. The `amount` column stays an integer in minor units, so it will be **USD cents** for Brightline rows. We won't add a currency column (the feed contract makes that a two-month job), so the currency is implied by the date.

Question back to Finance: which date? A row has a `spend_date` (the day the money was spent) and a `recorded_on` (the day the row was entered, usually a few days later, and for corrections much later).

Kenji

---

**From:** Priya Raman (Finance Reporting)
**Date:** 2025-08-20
**Subject:** RE: Agency change from October

The **spend date** decides it. Spend dated before 2025-10-01 was bought by Van Leeuwen and billed in euro cents; spend dated 2025-10-01 or later was bought by Brightline and billed in US dollar cents. When the row was recorded does not matter. A September spend that gets recorded on 3 October is still a euro amount.

Priya

---

**From:** Kenji Watanabe (Data team)
**Date:** 2025-08-20
**Subject:** RE: Agency change from October

Thanks. Related: corrections. Today when Van Leeuwen finds an error in a past week they send a correction row with `corrects_spend_id` pointing at the original. I have always assumed the correction amount is the **difference** to add to the original. Brightline asks whether to send the difference or the new total. Which do we want?

---

**From:** Priya Raman (Finance Reporting)
**Date:** 2025-08-21
**Subject:** RE: Agency change from October

Kenji, I checked the Van Leeuwen contract and three of their correction files from last year, and your assumption is wrong, sorry: a correction row carries the **corrected total** for that spend, not a difference. It **replaces** the original row in full. We have been double counting in the Growth dashboard. I've asked for that to be fixed.

So the rule, for both agencies:

- A row with `corrects_spend_id` replaces the row it points to. Its `amount` is the full corrected amount.
- A correction can itself be corrected later; the newest one in the chain wins. So the rows that count are the ones **that no other row corrects**. Call them current rows.
- A correction keeps the `channel` and the `spend_date` of the row it replaces. That also means a correction of a September spend is in euro cents, even if it was entered in December.

Please ask Brightline for full totals too, so the rule stays the same.

Priya

---

**From:** Marta Jansen (Growth)
**Date:** 2025-08-21
**Subject:** RE: Agency change from October

Ouch, OK. Thanks Priya. For our reporting in dollars: to turn Van Leeuwen's euros into dollars, do I multiply by the EUR rate in `fx_rates`?

---

**From:** Ana Lucía Ferreira (Treasury)
**Date:** 2025-08-22
**Subject:** RE: Agency change from October

Marta, no: **divide**. Our `fx_rates` table gives how many euros one US dollar buys (around 0.92). So €920 is 920 / 0.92 = $1,000. Multiplying would turn euros into fewer dollars than they are worth. It is the reverse of how we show customers local prices, which is why it trips people up. Section 3.5 of the [tax and FX policy](tax-and-fx-policy.md) covers it.

Use the rate on the row's **spend date**: the latest `fx_rates` row for EUR on or before that date (spend dated on a weekend uses Friday's rate). And remember the amount is in cents, so divide by 100 as well to get dollars.

Ana Lucía

---

**From:** Kenji Watanabe (Data team)
**Date:** 2025-10-07
**Subject:** RE: Agency change from October

Brightline's first week loaded fine. Spend dated 2025-10-01 onward is in USD cents. Van Leeuwen's last invoices (for late September) arrived today and are loaded as euro cents, per Priya's rule.

---

**From:** Priya Raman (Finance Reporting)
**Date:** 2026-01-20
**Subject:** RE: Agency change from October: SUMMARY, please read

Everyone, this thread gets forwarded a lot, so here is the summary of what we agreed. This is how Finance computes **marketing spend**:

1. **Current rows only:** use the `marketing_spend` rows that no other row corrects. A correction replaces the row it corrects in full; a chain of corrections ends with the newest.
2. **Currency by spend date:** `amount` is in **euro cents** when `spend_date` is before 2025-10-01, and in **US dollar cents** from 2025-10-01. Never by `recorded_on`.
3. **To US dollars:** euro cents ÷ 100 ÷ (the EUR rate on the spend date); dollar cents ÷ 100.
4. **Periods by spend date:** spend "in" a month, quarter, or fiscal year is spend whose `spend_date` falls in it, whenever it was recorded.
5. **Snapshot:** every row was recorded by the snapshot day (2026-06-30); spend that had not been recorded by then is not in the data, and we report what is there.
6. **By channel:** the `channel` column is one of search, social, affiliate, email, display.

The [analytics wiki](analytics-wiki-metrics.md) uses this for customer acquisition cost (CAC).

Priya
