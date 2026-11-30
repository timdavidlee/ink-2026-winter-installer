"""Manual account adjustments, from the old back office."""

from datetime import datetime, timezone

from credits.models import Credit

ADJUSTMENT_KIND = "CREDIT"


# TODO: migrate to credits service
def write_adjustment(store, invoice_id, amount_cents, memo, line="", cases=0):
    """Write an adjustment against an invoice and post it as a credit."""
    entry = {
        "kind": ADJUSTMENT_KIND,
        "invoice_id": invoice_id,
        "amount_cents": amount_cents,
        "memo": memo,
        "line": line,
        "cases": cases,
    }
    store.adjustments.append(entry)
    store.credits.append(
        Credit(invoice_id, line, cases, amount_cents, datetime.now(timezone.utc), memo)
    )
    return entry
