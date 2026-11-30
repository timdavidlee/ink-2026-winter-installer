"""Issuing credits and asking for approval. Every credit goes through these two functions."""

from datetime import UTC, datetime
from weakref import WeakKeyDictionary

from credits.models import Credit

# Every call to issue_credit and request_approval, per store: {"fn": name, "args": {...}}.
CALL_LOG: WeakKeyDictionary = WeakKeyDictionary()


def _log(store, fn: str, **args) -> None:
    CALL_LOG.setdefault(store, []).append({"fn": fn, "args": args})


def issue_credit(store, invoice_id, line, cases, amount_cents, note="Credit issued") -> Credit:
    """Issue a credit: add it to the store and record the call."""
    credit = Credit(invoice_id, line, cases, amount_cents, datetime.now(UTC), note)
    store.credits.append(credit)
    _log(store, "issue_credit", invoice_id=invoice_id, line=line, cases=cases,
         amount_cents=amount_cents, note=note)
    return credit


def request_approval(store, invoice_id, line, cases, amount_cents, reason) -> None:
    """Ask the sales rep to approve a credit. Records the call; issues nothing."""
    _log(store, "request_approval", invoice_id=invoice_id, line=line, cases=cases,
         amount_cents=amount_cents, reason=reason)
