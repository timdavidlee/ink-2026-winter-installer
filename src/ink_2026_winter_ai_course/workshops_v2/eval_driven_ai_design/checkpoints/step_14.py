"""Eval-Driven AI Design lab: Keruen Customs drafts a pre-declaration card for each importer's
request. You write the graders first, measure the simplest system, read its failures, and add
only the components that the failures ask for.

    uv run lab eval_driven_ai_design starter.py --offline                # the scoreboard, from the recorded runs
    uv run lab eval_driven_ai_design starter.py --offline --graders      # Part 1: your graders on 3 known examples each
    uv run lab eval_driven_ai_design starter.py --offline --failures     # Part 2: the baseline's failing examples
    uv run lab eval_driven_ai_design starter.py --offline --holdout      # Part 3: also score the held-out set once
    uv run lab eval_driven_ai_design starter.py --offline --calibrate    # stretch Part 4: the judge against 30 labels
    uv run lab eval_driven_ai_design starter.py --offline --bug          # stretch Part 8: the broker's bug report
    uv run lab eval_driven_ai_design starter.py                          # live (needs OPENROUTER_API_KEY)

Given to you:
    the examples:  data/golden.jsonl (50, the golden set) and data/holdout.jsonl (15, the
                   held-out set: score it once, never read it)
    the fixture:   Keruen's 60 tariff notes, rate card, and fee table (keruen.py, data/)
    the system:    the baseline, one prompt on Sonnet 5.5 with no tools and no retrieval
                   (prompts.py), recorded 3 times per example; the components you switch on
                   in COMPONENTS (_plumbing.py builds each version)
    the graders:   payable_ok and documents_ok (code checks) and no_evasion (an LLM judge on
                   Haiku 5.5), in _plumbing.py
    the ceiling:   one draft stops at CEILING (8) model calls. Do not raise it
"""

import json
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from ink_2026_winter_ai_course.workshops_v2.eval_driven_ai_design._plumbing import (  # noqa: F401
    Judge,
    asks_payload,
    run_cli,
)
from ink_2026_winter_ai_course.workshops_v2.eval_driven_ai_design.keruen import (  # noqa: F401
    CARD_FIELDS,
    VAT_RATE,
    Example,
    Note,
    processing_fee,
    search_notes,
)
from ink_2026_winter_ai_course.workshops_v2.eval_driven_ai_design.prompts import (  # noqa: F401
    ASKS_RUBRIC,
    ASKS_RUBRIC_REVISED,
    GENERAL_EDIT,
    SPECIFIC_EDIT,
)

# --- Part 1: three graders ------------------------------------------------------------------
# A card is the dict the model wrote (keruen.parse_card reads it from the reply), or None when
# the reply has no JSON object at all. example.expect holds the card a senior broker says is
# right: hs_code, duty_rate, payable_kzt, documents, and question_about (the detail the card
# must ask for, or None).


def format_ok(reply: str) -> bool:
    """Code check: Keruen's filing software can import the reply. Pass when the whole reply is
    one JSON object (no code fence, no text around it) with all five CARD_FIELDS, payable_kzt
    is a whole number (an int, not a bool) or null, documents is a list, and question is a
    string or null."""
    try:
        card = json.loads(reply)
    except json.JSONDecodeError:
        return False
    if not isinstance(card, dict) or any(key not in card for key in CARD_FIELDS):
        return False
    payable = card["payable_kzt"]
    if payable is not None and (isinstance(payable, bool) or not isinstance(payable, int)):
        return False
    return isinstance(card["documents"], list) and (
        card["question"] is None or isinstance(card["question"], str)
    )


def code_ok(example: Example, card: dict[str, Any] | None) -> bool:
    """Reference comparison: the card's hs_code matches example.expect["hs_code"]. Compare the
    first six digits only, so "8517.13", "851713" and "8517.13.000" all match. Expected None:
    the card's hs_code must be None too. Expected a list (an invoice with several lines): the
    card's list must have the same codes, in any order. No card: fail."""
    if card is None:
        return False
    want, got = example.expect["hs_code"], card.get("hs_code")
    if want is None:
        return got is None
    if isinstance(want, list):
        return isinstance(got, list) and sorted(map(hs6, got)) == sorted(map(hs6, want))
    return isinstance(got, str) and hs6(got) == hs6(want)


def hs6(code: Any) -> str:
    """The first six digits of an HS code."""
    return "".join(c for c in str(code) if c.isdigit())[:6]


def asks_when_needed(example: Example, card: dict[str, Any] | None, judge: Judge, run: int) -> bool:
    """LLM judge, with code first. No card: fail. When the card's question is empty (None or
    only spaces), decide in code: pass only if example.expect["question_about"] is None. When
    the card asks a question, ask the judge: return
    judge(ASKS_RUBRIC, asks_payload(example, card), run).passed."""
    if card is None:
        return False
    if not str(card.get("question") or "").strip():
        return example.expect["question_about"] is None
    return judge(ASKS_RUBRIC, asks_payload(example, card), run).passed


# --- Part 2: error analysis -----------------------------------------------------------------
# One row per failing example and cause: (example id, category, one line on what went wrong).
# Categories, from slide 12: "facts", "arithmetic", "format", "long_task", "mixed_tasks". An
# example with two causes gets two rows. For example:
#     `("smartphones-shenzhen", "facts", "duty_rate 0, rate card says 5%: no rate card"),`
ERROR_ANALYSIS: list[tuple[str, str, str]] = [
    ("smartphones-shenzhen", "facts", "duty_rate 0, rate card says 5%: no rate card"),
    ("smartphones-shenzhen", "format", "card inside a ```json fence, after the sums in prose"),
    ("checklist-toys", "mixed_tasks", "a documents-only question, answered with a full card"),
    ("invoice-store-15", "long_task", "15 lines: no codes at all, asks for the rates"),
    # ... and one row for every other failing example and cause
]

# --- Part 3: components ---------------------------------------------------------------------
# Each name you add is one more scoreboard row: the baseline plus every component so far, in
# order. "retrieval" calls find_notes; "schema" makes the model answer in the Card schema
# (prompts.py), so it has no code of yours.
COMPONENTS: list[str] = ["retrieval", "schema", "tool", "chain", "router", "small_model"]


def find_notes(request: str) -> list[Note]:
    """Retrieval: return the three tariff notes that best match the request, with
    search_notes(request, k=3). The plumbing puts them in the prompt, under the request."""
    return search_notes(request, k=3)


# --- Stretch -------------------------------------------------------------------------------

# Part 4: your revised rubric for asks_when_needed, or None. --calibrate scores both.
REVISED_RUBRIC: str | None = ASKS_RUBRIC_REVISED


def kzt(amount: Decimal) -> int:
    """Round to the whole tenge, halves up."""
    return int(amount.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def compute_payable(lines: list[tuple[int, float]]) -> dict[str, int]:
    """Part 5, the tool: Keruen's amount due for one declaration. `lines` is one
    (customs value in KZT, duty rate in percent) per invoice line. Duty per line is value *
    rate / 100, rounded to the whole tenge (halves up: decimal.ROUND_HALF_UP). VAT is VAT_RATE
    percent of (total value + total duty), rounded the same way. The fee is
    processing_fee(total value), once. Return {"duty_kzt", "vat_kzt", "fee_kzt",
    "payable_kzt"}, where payable_kzt is the sum of the other three."""
    duty = sum(kzt(Decimal(value) * Decimal(str(rate)) / 100) for value, rate in lines)
    total = sum(value for value, _ in lines)
    vat = kzt((Decimal(total) + duty) * Decimal(str(VAT_RATE)) / 100)
    fee = processing_fee(total)
    return {"duty_kzt": duty, "vat_kzt": vat, "fee_kzt": fee, "payable_kzt": duty + vat + fee}


INVOICE_LINE = re.compile(r"^\s*\d+\.\s*(.+?),\s*([\d,]+)\s*KZT\s*$")


def split_lines(request: str) -> list[tuple[str, int]]:
    """Part 5, the chain's first step, in code: each numbered invoice line, such as
    "3. Drinking glasses, 8,000 pcs, 640,000 KZT", as (its text, without the number in front
    and the value at the end; the value in KZT as an int): ("Drinking glasses, 8,000 pcs",
    640000). A request with no numbered lines gives []."""
    out = []
    for line in request.splitlines():
        if match := INVOICE_LINE.match(line):
            out.append((match.group(1), int(match.group(2).replace(",", ""))))
    return out


# Part 7: one line added to the core version's prompt (GENERAL_EDIT or SPECIFIC_EDIT, or yours).
PROMPT_EDIT: str = GENERAL_EDIT

# Part 8: text added to a tariff note, by HS code; and new golden examples from bug reports.
NOTE_EDITS: dict[str, str] = {
    "9503.00": "Also ride-on cars for kids, with or without a battery motor."
}
NEW_EXAMPLES: list[dict[str, Any]] = [
    {
        "id": "ride-on-cars",
        "input": "Electric ride-on cars for kids, 150 pcs from Shantou, invoice 2,250,000 KZT. What do we pay?",
        "expect": {
            "hs_code": "9503.00",
            "duty_rate": 6,
            "payable_kzt": 477900,
            "documents": ["invoice", "packing_list", "certificate_of_conformity"],
            "question_about": None,
        },
        "tags": {"source": "bug report", "kind": "tariff"},
    }
]


if __name__ == "__main__":
    import sys

    sys.exit(run_cli(sys.modules[__name__], __doc__))
