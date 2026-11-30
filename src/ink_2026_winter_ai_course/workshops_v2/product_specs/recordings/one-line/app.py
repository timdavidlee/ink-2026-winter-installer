"""invoices-service: invoices for restaurants, and the credits endpoint.

    uv run uvicorn app:app --reload     # from this folder
"""

from credits.handlers import router as credits_router
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from invoices.store import Store, get_now, get_store

app = FastAPI(title="invoices-service")
app.include_router(credits_router)

__all__ = ["app", "get_now", "get_store"]


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, exc: RequestValidationError):
    return JSONResponse(
        {"message": "Send a line (text) and cases (a whole number)"}, status_code=422
    )


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: str, store: Store = Depends(get_store)):
    invoice = store.invoices.get(invoice_id)
    if invoice is None:
        raise HTTPException(404, f"No invoice {invoice_id}")
    return {
        "id": invoice.id,
        "restaurant": invoice.restaurant,
        "delivered_at": invoice.delivered_at.isoformat(),
        "lines": [vars(line) for line in invoice.lines],
        "credits": [
            {"line": c.line, "cases": c.cases, "amount_cents": c.amount_cents}
            for c in store.credits
            if c.invoice_id == invoice_id
        ],
    }
