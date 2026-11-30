# Steppe Freight: company rules

These are Steppe Freight's own rules and codes. They are true for this company only, so no model learned them in training. **At the start of the lab they are in no prompt:** neither pipeline knows them. Part 4 writes them in.

| Rule | What it means |
|---|---|
| **P accounts** | An account number that starts with P (for example P-0417) is a platinum customer. Any damage on a P account gets a **reship**, whatever the quote |
| **Quotes in tenge** | A quote in tenge (KZT) is converted at the company rate, **520 KZT per USD**, before the 500 USD rule. 210,000 KZT is about 404 USD |
| **Status code DNR** | "Delivery not received": the receiver refused the goods at the gate. The goods count as **not delivered** |

The rules in `policy.md` still apply. Where a rule here and a rule there both fit, the rule here decides.
