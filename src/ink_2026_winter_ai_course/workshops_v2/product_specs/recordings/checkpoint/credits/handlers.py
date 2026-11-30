"""The credits endpoint. Partial credits go here.

The interface is fixed: POST /invoices/{id}/credits with {"line": "tomatoes", "cases": 2}.
Success is 200 {"credited": <integer cents>, "cases_left": <cases left on that line>}.
A refusal is any 4xx with {"message": "..."}.
"""

from datetime import datetime, timedelta

from credits.service import issue_credit, request_approval
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from invoices.store import Store, get_now, get_store
from pydantic import BaseModel

router = APIRouter()

CREDIT_LIMIT_CENTS = 50_000
CREDIT_WINDOW = timedelta(hours=24)


class CreditRequest(BaseModel):
    line: str
    cases: int


def refuse(message: str, status: int) -> JSONResponse:
    return JSONResponse({"message": message}, status_code=status)


@router.post("/invoices/{invoice_id}/credits")
def request_credit(
    invoice_id: str,
    body: CreditRequest,
    store: Store = Depends(get_store),
    now: datetime = Depends(get_now),
):
    if body.cases < 1:
        return refuse("Cases must be at least 1.", 422)

    invoice = store.invoices.get(invoice_id)
    if invoice is None:
        return refuse(f"No invoice {invoice_id}", 404)
    if now - invoice.delivered_at > CREDIT_WINDOW:
        return refuse("Credits must be requested within 24 hours of delivery.", 409)

    line = invoice.line(body.line)
    if line is None:
        return refuse(f"No line {body.line} on invoice {invoice_id}", 404)

    if body.cases > line.delivered:
        return refuse(f"Only {line.delivered} cases were delivered on this line.", 409)

    credited_cases = sum(
        c.cases for c in store.credits if c.invoice_id == invoice_id and c.line == body.line
    )
    cases_left = line.delivered - credited_cases
    if body.cases > cases_left:
        return refuse(f"{cases_left} cases left to credit", 409)

    amount = body.cases * line.price_cents
    invoice_total = sum(c.amount_cents for c in store.credits if c.invoice_id == invoice_id)
    if invoice_total + amount > CREDIT_LIMIT_CENTS:
        request_approval(
            store, invoice_id, body.line, body.cases, amount,
            "Credits on this invoice would pass $500.00",
        )
        return refuse(
            "Credits on this invoice would pass $500.00, so the request went to your sales rep for approval.",
            409,
        )

    issue_credit(store, invoice_id, body.line, body.cases, amount)
    return {"credited": amount, "cases_left": cases_left - body.cases}
