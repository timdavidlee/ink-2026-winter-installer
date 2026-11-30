"""The credits endpoint. Partial credits go here.

The interface is fixed: POST /invoices/{id}/credits with {"line": "tomatoes", "cases": 2}.
Success is 200 {"credited": <integer cents>, "cases_left": <cases left on that line>}.
A refusal is any 4xx with {"message": "..."}.
"""

from datetime import datetime, timedelta

from credits.service import issue_credit
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from invoices.store import Store, get_now, get_store
from pydantic import BaseModel

router = APIRouter()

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
    invoice = store.invoices.get(invoice_id)
    if invoice is None:
        return refuse(404, f"No invoice {invoice_id}.")
    line = invoice.line(body.line)
    if line is None:
        return refuse(422, f"No line {body.line} on invoice {invoice_id}.")
    if body.cases < 1:
        return refuse(422, "Credit at least 1 case.")
    if now - invoice.delivered_at > CREDIT_WINDOW:
        return refuse(422, "Credits must be requested within 24 hours of delivery.")

    credited_cases = sum(
        c.cases for c in store.credits if c.invoice_id == invoice_id and c.line == line.key
    )
    cases_left = line.delivered - credited_cases
    if body.cases > cases_left:
        if credited_cases == 0:
            return refuse(422, f"Only {line.delivered} cases were delivered on this line.")
        return refuse(422, f"{cases_left} cases left to credit.")

    credit = issue_credit(
        store, invoice_id, line.key, body.cases, body.cases * line.price_cents
    )
    return {"credited": credit.amount_cents, "cases_left": cases_left - body.cases}
