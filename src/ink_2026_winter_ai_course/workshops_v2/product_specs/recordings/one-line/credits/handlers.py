"""The credits endpoint. Partial credits go here.

The interface is fixed: POST /invoices/{id}/credits with {"line": "tomatoes", "cases": 2}.
Success is 200 {"credited": <integer cents>, "cases_left": <cases left on that line>}.
A refusal is any 4xx with {"message": "..."}.
"""

from credits.service import issue_credit
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from invoices.store import Store, get_store
from pydantic import BaseModel

router = APIRouter()


class CreditRequest(BaseModel):
    line: str
    cases: int


def _refuse(message: str, status_code: int) -> JSONResponse:
    return JSONResponse({"message": message}, status_code=status_code)


@router.post("/invoices/{invoice_id}/credits")
def request_credit(
    invoice_id: str,
    body: CreditRequest,
    store: Store = Depends(get_store),
):
    invoice = store.invoices.get(invoice_id)
    if invoice is None:
        return _refuse(f"No invoice {invoice_id}", 404)
    line = invoice.line(body.line)
    if line is None:
        return _refuse(f"Invoice {invoice_id} has no line {body.line}", 404)
    if body.cases < 1:
        return _refuse("Credit at least 1 case", 422)
    credited_cases = sum(
        c.cases for c in store.credits if c.invoice_id == invoice_id and c.line == body.line
    )
    cases_left = (line.ordered - line.delivered) - credited_cases
    if body.cases > cases_left:
        return _refuse(f"Only {cases_left} cases left to credit on {body.line}", 422)
    credit = issue_credit(
        store, invoice_id, body.line, body.cases, body.cases * line.price_cents
    )
    return {"credited": credit.amount_cents, "cases_left": cases_left - body.cases}
