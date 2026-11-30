"""The credits endpoint. Partial credits go here.

The interface is fixed: POST /invoices/{id}/credits with {"line": "tomatoes", "cases": 2}.
Success is 200 {"credited": <integer cents>, "cases_left": <cases left on that line>}.
A refusal is any 4xx with {"message": "..."}.
"""

from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from invoices.store import Store, get_now, get_store
from pydantic import BaseModel

router = APIRouter()


class CreditRequest(BaseModel):
    line: str
    cases: int


@router.post("/invoices/{invoice_id}/credits")
def request_credit(
    invoice_id: str,
    body: CreditRequest,
    store: Store = Depends(get_store),
    now: datetime = Depends(get_now),
):
    return JSONResponse({"message": "Not implemented"}, status_code=501)
