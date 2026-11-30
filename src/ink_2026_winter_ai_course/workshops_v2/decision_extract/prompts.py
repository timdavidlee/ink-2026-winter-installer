"""The text the models read. Both pipelines use the same option descriptions and the same policy,
so the only difference between them is the model behind each step. Don't edit this file: the
LLM-only rows replay recordings of this exact text. Your changes go in starter.py.

    ACTION_QUESTION, ACTION_OPTIONS        the decide step's question and its four options
    SEVERITY_QUESTION, SEVERITY_LEVELS     the severity question and its four levels, lowest first
    LLM_PROMPT, FactsAndDecision           the LLM-only pipeline: one Haiku call for both steps
    COMPANY_RULES_TEXT                     company_rules.md as the models would read it. In no
                                           prompt at the start; Part 4 writes the rules in
    LLM_PROMPT_WITH_RULES                  LLM_PROMPT with COMPANY_RULES_TEXT added (recorded,
                                           for the comparison row in Part 4)
    REPLY_PROMPT                           the reply to the customer (both pipelines)
"""

from typing import Literal

from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.workshops_v2.decision_extract.freight import POLICY

ACTION_QUESTION = "What should Steppe Freight operations do about this shipment, under the policy?"
ACTION_OPTIONS = {
    "reship": "Goods lost, or not delivered: send the goods again",
    "carrier_claim": "Goods damaged, replacement quote 500 USD or more: file a damage claim with the carrier",
    "refund": "Goods damaged with a quote under 500 USD, or late more than 2 days with no damage: refund the customer",
    "apology_only": "Late 2 days or less, nothing damaged or lost: apologize, no money back",
}

SEVERITY_QUESTION = "How severe is this shipment exception, under the policy?"
SEVERITY_LEVELS = [
    "None: late 2 days or less, nothing damaged or lost",
    "Minor: late more than 2 days, or damage quoted under 500 USD",
    "Major: damage quoted at 500 USD or more",
    "Critical: goods lost or not delivered",
]


def _options() -> str:
    return "\n".join(f"- {key}: {text}" for key, text in ACTION_OPTIONS.items())


def _levels() -> str:
    return "\n".join(f"- {level}" for level in SEVERITY_LEVELS)


LLM_PROMPT = f"""You read exception emails for Steppe Freight, a road carrier.

{POLICY}

From the email, fill in the five facts. Use null for a fact the email does not give.

Then answer: {ACTION_QUESTION}
Pick one action:
{_options()}

And: {SEVERITY_QUESTION}
Pick one level (the word before the colon):
{_levels()}
"""


COMPANY_RULES_TEXT = """Steppe Freight's own rules. Where one of these fits, it decides:
- An account number that starts with P is a platinum customer. Any damage on a P account gets a
  reship, whatever the quote.
- A quote in tenge (KZT) is converted at 520 KZT per USD before the 500 USD rule.
- Status code DNR means the receiver refused the goods at the gate: they count as not delivered.
"""

LLM_PROMPT_WITH_RULES = LLM_PROMPT + "\n" + COMPANY_RULES_TEXT


class FactsAndDecision(BaseModel):
    """The five facts from one exception email, and the decision under the policy."""

    shipment_id: str | None = Field(description="The shipment number, for example FX-40817")
    weight_kg: float | None = Field(description="Total weight in kilograms")
    days_late: int | None = Field(description="Days late; 0 if on time; null if never delivered")
    claim_usd: float | None = Field(description="Quote to replace damaged goods, in USD")
    po_number: str | None = Field(description="The purchase order (PO) number")
    action: Literal["reship", "carrier_claim", "refund", "apology_only"]
    severity: Literal["None", "Minor", "Major", "Critical"]


REPLY_PROMPT = """You write short, polite replies to Steppe Freight's customers about a shipment
exception. Say what happened and what Steppe Freight will do. Three sentences at most.

Shipment: {shipment_id}
What happened: {what}
What we will do: {action}
"""
