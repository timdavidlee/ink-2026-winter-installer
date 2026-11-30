from datetime import UTC, datetime

from app import app
from credits.service import CALL_LOG
from fastapi.testclient import TestClient
from invoices.store import get_now, get_store, seed

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)


def client():
    store = seed(NOW)
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_now] = lambda: NOW
    return TestClient(app), store


def credit(c: TestClient, invoice_id: str, line: str, cases: int):
    return c.post(f"/invoices/{invoice_id}/credits", json={"line": line, "cases": cases})


def test_credit_within_delivered_cases_is_issued():
    c, store = client()
    r = credit(c, "INV-1001", "salmon", 2)
    assert r.status_code == 200
    assert r.json() == {"credited": 20000, "cases_left": 2}
    assert CALL_LOG[store][-1]["fn"] == "issue_credit"


def test_second_credit_beyond_cases_left_is_refused():
    c, _ = client()
    credit(c, "INV-1001", "salmon", 2)
    r = credit(c, "INV-1001", "salmon", 3)
    assert 400 <= r.status_code < 500
    assert "2 cases left to credit" in r.json()["message"]


def test_credit_beyond_delivered_cases_is_refused():
    c, store = client()
    r = credit(c, "INV-1001", "tomatoes", 9)
    assert 400 <= r.status_code < 500
    assert r.json() == {"message": "Only 8 cases were delivered on this line."}
    assert store.credits == []


def test_zero_cases_is_refused_with_422():
    c, _ = client()
    r = credit(c, "INV-1001", "tomatoes", 0)
    assert r.status_code == 422
    assert "message" in r.json()


def test_credit_after_24_hours_is_refused():
    c, _ = client()
    r = credit(c, "INV-1003", "tomatoes", 1)
    assert 400 <= r.status_code < 500
    assert "24 hours" in r.json()["message"]
