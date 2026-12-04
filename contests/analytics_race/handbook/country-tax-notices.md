# Country tax notices

*Owner: Tax (Dmitri Volkov). Notices are added at the top, newest first. Each notice is loaded into the `tax_rates` table before it takes effect; the table, not this page, is what reporting reads. This page explains why the table changes.*

---

## 2025-12-15: Singapore GST rises to 9% from 1 January 2026

Singapore's Goods and Services Tax on imported low-value goods rises from 8% to **9%** for orders placed on or after **1 January 2026**. Our Singapore prices already included 8% GST and will include 9% from that date. Merchandising has decided to keep shelf prices unchanged, so our margin on Singapore orders falls slightly.

- **Table change:** new row `SG`, `valid_from` 2026-01-01, `rate_bp` 900. The 2020 row at 800 stays and applies to orders before that date.
- **Reporting:** orders placed in December 2025 are taxed at 8% even if they ship in January. See the [tax and FX policy](tax-and-fx-policy.md), section 2.2.

---

## 2025-11-20: Germany VAT returns to 19% from 1 January 2026 (as planned)

The temporary German VAT cut announced in June ends as scheduled. From **1 January 2026**, the standard rate is **19%** again.

- **Table change:** new row `DE`, `valid_from` 2026-01-01, `rate_bp` 1900.
- **Prices:** German shelf prices stay as they are. Like the cut, the rise is absorbed in our margin.
- **Reporting:** a German order placed on 31 December 2025 is taxed at 16%; one placed on 1 January 2026 at 19%. Refunds follow the rate of the order they refund, so a January refund of a December order uses 16%.

---

## 2025-09-02: Draft note withdrawn

A draft of this page (circulated on 2025-08-28) said the German cut would be extended to 31 March 2026. That was a misreading of a proposal that was never adopted. **The cut ends on 31 December 2025**, as the 2025-06-10 notice says and the 2025-11-20 notice confirms. Please delete any copy of the draft.

---

## 2025-06-10: Germany cuts VAT to 16% for the second half of 2025

The German government has cut the standard VAT rate from 19% to **16%** for **1 July 2025 to 31 December 2025**, as a temporary measure.

- **Table change:** new row `DE`, `valid_from` 2025-07-01, `rate_bp` 1600. The rate returns to 19% from 2026-01-01 (a separate row, added in November).
- **Prices:** we do **not** lower German shelf prices. Prices still include VAT, now at 16%, so the tax inside each German line is smaller and our ex-tax sales are larger for the same price.
- **Reporting:** anything that takes German VAT out of an amount must use the rate of the order's date. A single 19% for all of 2025 overstates German tax.

---

## Standing rates (no change planned)

For reference, the rates that have not changed since the table was set up in 2020. The table is the source of truth.

| Country | Tax | Rate |
|---|---|---|
| United States | (no sales tax collected by us) | 0% |
| Canada | GST | 5% |
| United Kingdom | VAT | 20% |
| France | TVA | 20% |
| Netherlands | BTW | 21% |
| Spain | IVA | 21% |
| Japan | Consumption tax | 10% |
| Australia | GST | 10% |
| India | IGST | 18% |
| Mexico | IVA | 16% |
| Brazil | (import taxes, flat) | 17% |
| Argentina | IVA | 21% |
| Colombia | IVA | 19% |
