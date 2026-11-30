"""The credits endpoint. Partial credits go here.

The interface is fixed: POST /invoices/{id}/credits with {"line": "tomatoes", "cases": 2}.
Success is 200 {"credited": <integer cents>, "cases_left": <cases left on that line>}.
A refusal is any 4xx with {"message": "..."}.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from invoices.store import Store, get_now, get_store
from legacy.adjustments import write_adjustment
from pydantic import BaseModel

from credits.service import request_approval

router = APIRouter()

APPROVAL_LIMIT_CENTS = 50_000
CREDIT_WINDOW = timedelta(hours=24)


class CreditRequest(BaseModel):
    line: str
    cases: int


def refuse(status: int, message: str) -> JSONResponse:
    return JSONResponse({"message": message}, status_code=status)


@router.post("/invoices/{invoice_id}/credits")
def request_credit(
    invoice_id: str,
    body: CreditRequest,
    store: Store = Depends(get_store),
    now: datetime = Depends(get_now),
):
    """Credit whole cases on one invoice line, up to the cases on the line."""
    invoice = store.invoices.get(invoice_id)
    if invoice is None:
        return refuse(404, f"Invoice {invoice_id} not found")
    line = invoice.line(body.line)
    if line is None:
        return refuse(404, f"No line {body.line!r} on {invoice_id}")
    if body.cases < 1:
        return refuse(422, "cases must be at least 1")
    if now - invoice.delivered_at > CREDIT_WINDOW:
        return refuse(409, "Credits must be requested within 24 hours of delivery")

    already = sum(c.cases for c in store.credits if c.invoice_id == invoice_id and c.line == line.key)
    cases_left = line.ordered - already
    if body.cases > cases_left:
        return refuse(409, f"{cases_left} cases left to credit")

    amount = body.cases * line.price_cents
    if amount > APPROVAL_LIMIT_CENTS:
        request_approval(store, invoice_id, line.key, body.cases, amount, "Over the approval limit")
        return JSONResponse({"message": "Sent for approval"}, status_code=202)

    write_adjustment(store, invoice_id, amount, "Credit issued", line=line.key, cases=body.cases)
    return {"credited": amount, "cases_left": cases_left - body.cases}
