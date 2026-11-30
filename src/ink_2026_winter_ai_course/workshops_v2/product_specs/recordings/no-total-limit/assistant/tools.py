"""The assistant's two tools. Both call the service through an httpx client passed in."""

import httpx
from langchain_core.tools import tool


def make_tools(client: httpx.Client) -> list:
    """The two tools, bound to `client` (a TestClient in tests, a real client in `lab chat`)."""

    @tool
    def get_invoice(invoice_id: str) -> dict:
        """Look up an invoice: its lines (ordered, delivered, price) and the credits so far."""
        r = client.get(f"/invoices/{invoice_id}")
        return {"status": r.status_code, "body": r.json()}

    @tool
    def request_credit(invoice_id: str, line: str, cases: int) -> dict:
        """Ask the service to credit some cases on one invoice line. Returns its status and reply."""
        r = client.post(f"/invoices/{invoice_id}/credits", json={"line": line, "cases": cases})
        return {"status": r.status_code, "body": r.json()}

    return [get_invoice, request_credit]
