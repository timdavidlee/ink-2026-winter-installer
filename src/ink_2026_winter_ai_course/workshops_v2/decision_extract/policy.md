# Steppe Freight: exception policy

Steppe Freight is a road carrier between Almaty, Astana, and Shymkent. When a shipment goes wrong, the receiver or the driver emails operations. Operations pulls five facts from the email, then takes one action under the rules below.

## The five facts

| Fact | Type | What it is |
|---|---|---|
| `shipment_id` | text | The shipment number, for example FX-40817 |
| `weight_kg` | number, kilograms | The shipment's total weight. Convert tonnes to kilograms (1 tonne = 1,000 kg) |
| `days_late` | whole number | Days after the promised delivery date that the goods arrived. 0 if on time. Empty if the goods never arrived |
| `claim_usd` | number, US dollars | The receiver's quote to replace or repair damaged goods. Empty if nothing is damaged |
| `po_number` | text | The receiver's purchase order (PO) number. Empty if the email gives none. An invoice or order reference is not a PO number |

## The rules

1. Goods lost, or not delivered: **reship**.
2. Goods damaged, with a replacement quote of 500 USD or more: **carrier claim**.
3. Goods damaged, quote under 500 USD: **refund** the quote as a credit.
4. Late only, more than 2 days: **refund** 10% of the freight charge.
5. Late only, 2 days or less: **apology only**.

When an email has both damage and a delay, the damage rule decides.

## Severity

| Level | When |
|---|---|
| None | Late 2 days or less, nothing damaged or lost |
| Minor | Late more than 2 days, or damage quoted under 500 USD |
| Major | Damage quoted at 500 USD or more |
| Critical | Goods lost or not delivered |
