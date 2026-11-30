"""Decision, Extract, and Other LLMs lab: Steppe Freight's exception emails, run through an
LLM-only pipeline and a mixed pipeline, and compared in one table.

    uv run lab decision_extract starter.py --offline                  # every pipeline written so far, replayed
    uv run lab decision_extract starter.py                            # decision and extraction calls live (~$0.03)
    uv run lab decision_extract starter.py --offline --only FX-40817  # one email (ids are in data/emails.jsonl)
    uv run lab decision_extract starter.py --offline --runs 1         # one run per email instead of 5

Given to you:
    the emails:    24 exception emails, each with an answer key (data/emails.jsonl)
    the policy:    the five facts, the five rules, and the severity levels (policy.md)
    the company:   Steppe Freight's own rules and codes (company_rules.md). In no prompt at the
                   start: Part 4 writes them in
    the prompts:   ACTION_QUESTION, ACTION_OPTIONS, SEVERITY_QUESTION, SEVERITY_LEVELS, and the
                   LLM-only pipeline's LLM_PROMPT (prompts.py)
    the baseline:  the LLM-only pipeline, Haiku 5.5 with thinking on and off, recorded
                   (recordings/llm.json; _plumbing.py runs it)
    the harness:   runs each email 5 times and prints cost per 1,000 emails, waiting time, facts
                   right, action right, severity right, and stability, with a band per score
                   (_plumbing.py)
    the models:    lab.forward.extract(model, text, fields, run) calls an extraction model, and
                   lab.forward.decide(model, text, questions, run) a decision model, through
                   OpenRouter. lab.llm.facts_and_decision(email, run) is the LLM-only step

Yours: the parts below marked TODO.
"""

from operator import itemgetter
from typing import Any

from langchain_core.runnables import Runnable, RunnableLambda, RunnableParallel

from ink_2026_winter_ai_course.workshops_v2.decision_extract._plumbing import Call, Lab, run_cli
from ink_2026_winter_ai_course.workshops_v2.decision_extract.freight import Email
from ink_2026_winter_ai_course.workshops_v2.decision_extract.prompts import (
    ACTION_OPTIONS,
    ACTION_QUESTION,
    SEVERITY_LEVELS,  # noqa: F401
    SEVERITY_QUESTION,  # noqa: F401
)

EXTRACT_MODEL = "cloudflare/clairic"  # an extraction model: typed fields from text, in one pass
DECIDE_MODEL = "cloudflare/clef"  # a decision model: a probability per option, in one pass

# Step 1: the five facts in policy.md, as typed fields for the extraction model.
# Field types: "text", "number" (with "unit", "decimals", "integer"), and an optional
# "instructions" sentence. A field the email does not give comes back empty (None).
EXTRACT_FIELDS: dict[str, dict[str, Any]] = {
    "shipment_id": {"type": "text", "instructions": "The shipment number, for example FX-40817"},
    "weight_kg": {
        "type": "number",
        "unit": "kg",
        "instructions": "Total weight in kilograms; 1 tonne = 1,000 kg",
    },
    "days_late": {
        "type": "number",
        "integer": True,
        "instructions": "Days after the promised delivery date that the goods arrived; "
        "0 if on time; empty if they never arrived",
    },
    "claim_usd": {
        "type": "number",
        "decimals": 2,
        "unit": "USD",
        "instructions": "The receiver's quote to replace or repair damaged goods, in USD. "
        "A quote in tenge (KZT): divide by 520",
    },
    "po_number": {
        "type": "text",
        "instructions": "The purchase order (PO) number. An invoice or order reference is not a PO number",
    },
}

# Part 4: the option text the decision model reads for the action: {option: description}. At
# the start it is the plain policy options from prompts.py, with no company rules.
ACTION_CRITERIA: dict[str, str] = {
    **ACTION_OPTIONS,
    "reship": ACTION_OPTIONS["reship"]
    + ". Also: any damage on an account whose number starts with P, whatever the quote; and "
    "status code DNR, which means the receiver refused the goods at the gate",
    "carrier_claim": ACTION_OPTIONS["carrier_claim"]
    + ". A quote in tenge (KZT) is in USD after dividing by 520",
    "refund": ACTION_OPTIONS["refund"] + ". A quote in tenge (KZT) is in USD after dividing by 520",
}

# Step 2: the questions for the decision model. A "choice" question picks one option;
# a "score" question rates on an ordered list of levels, lowest first.
DECIDE_QUESTIONS: dict[str, dict[str, Any]] = {
    "action": {"type": "choice", "instructions": ACTION_QUESTION, "criteria": ACTION_CRITERIA},
    "severity": {"type": "score", "instructions": SEVERITY_QUESTION, "criteria": SEVERITY_LEVELS},
}

# Part 3: an email whose action has a top probability below this goes to the LLM. None: no cascade.
CASCADE_AT: float = 0.8

# Stretch, Part 5: more decision models to compare, each with the same questions.
DECIDE_MODELS: list[str] = []  # TODO Part 5


def extract(lab: Lab, email: Email, run: int) -> Call:
    """Pull the five facts from one email with the extraction model."""
    return lab.forward.extract(EXTRACT_MODEL, email.text, EXTRACT_FIELDS, run)


def decide(lab: Lab, email: Email, run: int, model: str = DECIDE_MODEL) -> Call:
    """Decide the action (and severity) for one email with a decision model."""
    return lab.forward.decide(model, email.text, DECIDE_QUESTIONS, run)


def decide_or_hand_on(lab: Lab, email: Email, run: int, decision: Call) -> Call:
    """Part 3: keep the decision model's answer when its top probability for the action is at
    least CASCADE_AT. Otherwise hand the email to the LLM: return
    lab.llm.facts_and_decision(email, run, thinking="off"), the LLM-only request (it reads the
    company rules too, once Part 4 is written)."""
    if decision.top_probability("action") >= CASCADE_AT:
        return decision
    return lab.llm.facts_and_decision(email, run, thinking="off")


def mixed_pipeline(lab: Lab, model: str = DECIDE_MODEL, cascade: bool = False) -> Runnable:
    """The mixed pipeline: extract and decide side by side, then (with `cascade`) hand an unsure
    email on to the LLM. Input: {"email": Email, "run": int}. The reply step is added by the
    harness, the same for every pipeline."""
    side_by_side = RunnableParallel(
        facts=RunnableLambda(lambda x: extract(lab, x["email"], x["run"])),
        decision=RunnableLambda(lambda x: decide(lab, x["email"], x["run"], model)),
        email=itemgetter("email"),
        run=itemgetter("run"),
    )

    def hand_on(x: dict) -> dict:
        final = (
            decide_or_hand_on(lab, x["email"], x["run"], x["decision"])
            if cascade
            else x["decision"]
        )
        return {**x, "final": final}

    return side_by_side | RunnableLambda(hand_on)


if __name__ == "__main__":
    import sys

    sys.exit(run_cli(sys.modules[__name__], __doc__))
