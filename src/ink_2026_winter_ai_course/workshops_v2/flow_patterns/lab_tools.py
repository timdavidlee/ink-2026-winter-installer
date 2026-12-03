"""The agent loop's tools, bound to one run's store, and the three searches Part 3 fans out over.

Every tool only reads. A tool that finds nothing says so in text the model can read, never as an
exception, so the agent can explain it.
"""

import json
import time
from dataclasses import dataclass

from langchain_core.tools import BaseTool, StructuredTool

from ink_2026_winter_ai_course.workshops_v2.flow_patterns.insurer import Store, dollars

# --- The agent loop's tools -----------------------------------------------------------------


def make_tools(store: Store) -> list[BaseTool]:
    """Return the eight back-office tools, bound to one run's store."""

    def get_claim(claim_id: str) -> str:
        """Look up one claim by its id (like C-1042): policyholder, policy, provider, status,
        description, amount, and the date it was filed."""
        claim = store.claim(claim_id)
        if claim is None:
            return f"No claim {claim_id}. Do not guess another id."
        return json.dumps({**claim, "amount": dollars(claim.pop("amount_cents"))})

    def search_claims(
        holder: str = "", policy_id: str = "", words: str = "", limit: int = 10
    ) -> str:
        """Find claims by the policyholder's name (or part of it), the policy id, and words
        that must all appear in the claim's description. Newest first, at most `limit`."""
        rows = store.find_claims(holder or None, policy_id or None, words.split() or None, limit)
        if not rows:
            return "No claims match."
        keep = ("claim_id", "holder", "policy_id", "filed_at", "status", "description")
        return json.dumps([{k: r[k] for k in keep} for r in rows])

    def get_policy(policy_id: str) -> str:
        """Look up one policy by its id (like P-77): holder, line, status, limit, renewal date."""
        policy = store.policy(policy_id)
        if policy is None:
            return f"No policy {policy_id}."
        return json.dumps({**policy, "limit": dollars(policy.pop("limit_cents"))})

    def get_payments(claim_id: str) -> str:
        """Every payment and invoice on a claim. A reversed payment was taken back."""
        payments = [
            {**p, "amount": dollars(p.pop("amount_cents")), "reversed": bool(p["reversed"])}
            for p in store.payments(claim_id)
        ]
        invoices = [
            {**i, "amount": dollars(i.pop("amount_cents"))} for i in store.invoices(claim_id)
        ]
        return json.dumps({"payments": payments, "invoices": invoices})

    def get_adjustments(claim_id: str) -> str:
        """Adjustments on a claim: why a payment is lower or higher than the invoice."""
        rows = [
            {**a, "amount": dollars(a.pop("amount_cents"))} for a in store.adjustments(claim_id)
        ]
        return json.dumps(rows) if rows else f"No adjustments on {claim_id}."

    def total_paid(provider: str, start: str, end: str) -> str:
        """Total paid to one provider (its name or id, like Acme Clinic or PR-01) from `start`
        to `end`, both YYYY-MM-DD and included. Reversed payments are left out."""
        found = store.provider(provider)
        if found is None:
            return f"No single provider matches {provider!r}."
        t = store.total_paid(found["provider_id"], start, end)
        return json.dumps(
            {"provider": found["name"], "start": start, "end": end,
             "total": dollars(t["total_cents"]), "payments": t["payments"],
             "reversed_left_out": t["reversed"]}
        )  # fmt: skip

    def search_notes(query: str) -> str:
        """Search the staff's claim notes by words. Returns at most 5 notes, best match first."""
        rows = store.search_notes(query)
        return json.dumps(rows) if rows else "No notes match."

    def search_policy_docs(query: str) -> str:
        """Search the payment rules by words. Returns at most 5 rules, best match first."""
        rows = store.search_policy_docs(query)
        return json.dumps(rows) if rows else "No rules match."

    funcs = [
        get_claim, search_claims, get_policy, get_payments, get_adjustments, total_paid,
        search_notes, search_policy_docs,
    ]  # fmt: skip
    return [StructuredTool.from_function(f) for f in funcs]


# --- Part 3: the three searches -------------------------------------------------------------

# Each search stands for a separate service with its own wait: a document index, a payments
# database, and a rules library. The wait is fixed so the fan out's timing is the same on
# every computer.
SEARCH_SECONDS = {"notes": 0.30, "payments": 0.20, "policy_docs": 0.10}


@dataclass(frozen=True)
class Hit:
    """One search result: which search found it, its id, and the text the ranker reads."""

    source: str
    id: str
    text: str


def search_notes(store: Store, question: str) -> list[Hit]:
    """Search 1: claim notes, by full-text search. At most 5 hits."""
    time.sleep(SEARCH_SECONDS["notes"])
    return [
        Hit("notes", n["note_id"], f"{n['claim_id']}, {n['written_at']}: {n['text']}")
        for n in store.search_notes(question)
    ]


def search_payments(store: Store, question: str) -> list[Hit]:
    """Search 2: payments to the providers the question names, by SQL. At most 5 hits."""
    time.sleep(SEARCH_SECONDS["payments"])
    hits = []
    for p in store.search_payments(question):
        reversed_ = f", REVERSED on {p['reversed_at']}" if p["reversed"] else ""
        text = (
            f"{dollars(p['amount_cents'])} to {p['provider']} for {p['claim_id']}, "
            f"paid {p['paid_at']}{reversed_}"
        )
        hits.append(Hit("payments", p["payment_id"], text))
    return hits


def search_policy_docs(store: Store, question: str) -> list[Hit]:
    """Search 3: the payment rules, by full-text search. At most 5 hits."""
    time.sleep(SEARCH_SECONDS["policy_docs"])
    return [
        Hit("policy_docs", d["doc_id"], f"{d['title']}: {d['text']}")
        for d in store.search_policy_docs(question)
    ]


SEARCHES = [search_notes, search_payments, search_policy_docs]  # the order results are kept in


def hits_text(hits: list[Hit]) -> str:
    """The hits as the rank and answer calls read them: one line each, `id | source | text`."""
    return "\n".join(f"{h.id} | {h.source} | {h.text}" for h in hits)
