"""Steppe Freight's exception emails, their answer keys, the policy, and how an answer is scored.

Each email in data/emails.jsonl has an id, the text, the five facts an operator would pull from
it, whether the goods were lost, a note on what the case tests, and sometimes the account. The
action and severity are worked out from policy.md and company_rules.md (Email.action, Email.severity).
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
COMPANY = "Steppe Freight"
EMAILS = HERE / "data" / "emails.jsonl"
POLICY = (HERE / "policy.md").read_text(encoding="utf-8")
COMPANY_RULES = (HERE / "company_rules.md").read_text(encoding="utf-8")  # in no prompt at the start

FACTS = ("shipment_id", "weight_kg", "days_late", "claim_usd", "po_number")
ACTIONS = ("reship", "carrier_claim", "refund", "apology_only")
SEVERITIES = ("None", "Minor", "Major", "Critical")
CLAIM_LIMIT_USD = 500


@dataclass(frozen=True)
class Email:
    """One exception email and its answer key."""

    id: str
    text: str
    facts: dict[str, Any]  # the five facts; None where the email does not say
    lost: bool  # the goods never arrived (or not all of them, or the receiver refused them)
    note: str  # what this case tests (not shown to the models)
    account: str | None = None  # the customer's account number, when the email gives one

    @property
    def action(self) -> str:
        """The action the policy and the company rules give for this email."""
        return policy_action(self.facts, self.lost, self.account)

    @property
    def severity(self) -> str:
        """The severity the policy gives for this email."""
        return policy_severity(self.facts, self.lost)


def policy_action(facts: dict[str, Any], lost: bool, account: str | None = None) -> str:
    """Apply the five rules in policy.md and the P-account rule in company_rules.md. Damage
    decides over a delay."""
    if lost:
        return "reship"
    claim = facts.get("claim_usd")
    if claim is not None and (account or "").upper().startswith("P"):
        return "reship"
    if claim is not None:
        return "carrier_claim" if claim >= CLAIM_LIMIT_USD else "refund"
    return "refund" if (facts.get("days_late") or 0) > 2 else "apology_only"


def policy_severity(facts: dict[str, Any], lost: bool) -> str:
    """Apply the severity table in policy.md."""
    if lost:
        return "Critical"
    claim = facts.get("claim_usd")
    if claim is not None:
        return "Major" if claim >= CLAIM_LIMIT_USD else "Minor"
    return "Minor" if (facts.get("days_late") or 0) > 2 else "None"


def load_emails(path: Path = EMAILS) -> list[Email]:
    """Read the emails and their answer keys."""
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return [Email(**row) for row in rows]


def fact_right(name: str, got: Any, want: Any) -> bool:
    """Whether one extracted fact matches the answer key. Numbers may be off by 0.5%."""
    if want is None or got is None:
        return want is None and _empty(got)
    if name in ("shipment_id", "po_number"):
        return _norm(str(got)) == _norm(str(want))
    try:
        number = float(got)
    except (TypeError, ValueError):
        return False
    return abs(number - float(want)) <= max(0.005 * abs(float(want)), 0.01)


def facts_right(got: dict[str, Any], want: dict[str, Any]) -> int:
    """How many of the five facts match the answer key."""
    return sum(fact_right(name, got.get(name), want.get(name)) for name in FACTS)


def _empty(value: Any) -> bool:
    return value is None or (
        isinstance(value, str) and value.strip().lower() in ("", "null", "none")
    )


def _norm(text: str) -> str:
    return "".join(text.upper().split()).removeprefix("PO").strip(":#-")
