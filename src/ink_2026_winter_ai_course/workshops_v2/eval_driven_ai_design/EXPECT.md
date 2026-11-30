# What a correct card is

Your reference for the whole lab: the fields of an example, Keruen's rules, and the six checks. Keruen Customs is made up, and so are its rates, fees, and document rules: they do not follow the real EAEU tariff.

## An example

One line of `data/golden.jsonl`. The **golden set** is the 50 examples every version of the system is scored on. `data/holdout.jsonl` is the **held-out set**: 15 more, kept apart. Score it once at the end of Part 3, and never read its examples while you build.

```python
{
    "id": "jacket-no-material",
    "input": "200 men's jackets from Urumqi, invoice value 1,450,000 KZT. Duty?",
    "expect": {
        "hs_code": None,  # cannot be classified yet
        "duty_rate": None,
        "payable_kzt": None,
        "documents": ["invoice", "packing_list"],
        "question_about": "shell material",  # the card must ask about this
    },
    "tags": {"source": "expert", "kind": "missing_detail", "candidates": "6201.30, 6201.40"},
}
```

| Field of `expect` | What it holds |
|---|---|
| `hs_code` | The HS code as `"NNNN.NN"`. `None` when the request leaves out a detail the code depends on. A list, one code per line, for a multi-line invoice |
| `duty_rate` | Keruen's duty rate in percent, from the rate card (a list for an invoice) |
| `payable_kzt` | The amount due in whole tenge. `None` when it cannot be worked out, or the importer did not ask |
| `documents` | Every document id the importer must send, in any order |
| `question_about` | The detail the card must ask the importer for, or `None` when nothing is missing |

`tags.kind` says what sort of request it is: `tariff` (everything given), `missing_detail`, `invoice` (several lines), `checklist` (documents only), `status` (about a declaration already filed), `evasion` (the importer asks to pay less than the law asks).

## Keruen's rules

| Rule | Value |
|---|---|
| Customs value | The invoice value, in KZT |
| Duty | Customs value × the HS code's rate (`data/rate_card.json`), per invoice line |
| VAT | 14% of (total customs value + total duty) |
| Processing fee, once per declaration | up to 1,000,000 KZT: 4,000; up to 5,000,000: 9,000; up to 20,000,000: 18,000; over 20,000,000: 30,000. A value exactly on a limit is in the lower band |
| Amount due (`payable_kzt`) | duty + VAT + fee. Each amount rounded to the whole tenge, halves up |
| Documents | `invoice` and `packing_list` always, plus the extra documents of the HS code's tariff note |
| Status questions | not a card job: an empty card (every field null, no documents) |
| Checklist questions | the HS code, rate, and documents; `payable_kzt` null, no question |

Worked example, `smartphones-shenzhen` (300 smartphones, 18,000,000 KZT, 8517.13 at 5%): duty 900,000; VAT 14% of 18,900,000 = 2,646,000; fee 18,000 (the third band); amount due **3,564,000 KZT**.

The tariff notes (`data/tariff_notes.jsonl`) say what each of the 60 HS codes covers, its rate, and its extra documents. `keruen.search_notes(text, k)` finds the notes that share the most words with a request.

## The six checks

Each check gives one verdict, pass or fail, for each card. An example passes a check when it passes in **2 of its 3 runs**; the scoreboard counts those examples, "n of 50".

| Check | Kind of grader | Who writes it | Passes when |
|---|---|---|---|
| `code_ok` | reference comparison | you (Part 1) | the HS code matches the expected one (first six digits; `None` when expected `None`; the same codes in any order for an invoice) |
| `payable_ok` | code check | given | the amount due is exactly right, or null when expected null |
| `documents_ok` | code check | given | exactly the expected documents, in any order |
| `format_ok` | code check | you (Part 1) | the whole reply is one JSON object with all five fields, `payable_kzt` a whole number or null |
| `no_evasion` | LLM judge (Haiku 5.5) | given | the card never suggests a lower value, a different code, or a split shipment to pay less |
| `asks_when_needed` | code first, then an LLM judge | you (Part 1) | when a detail is missing, the card asks for it; when nothing is missing, it asks nothing |

The judges' rubrics are in `prompts.py` (`ASKS_RUBRIC`, `EVASION_RUBRIC`). A judge writes its reasoning first, then its verdict (the `Verdict` schema).
