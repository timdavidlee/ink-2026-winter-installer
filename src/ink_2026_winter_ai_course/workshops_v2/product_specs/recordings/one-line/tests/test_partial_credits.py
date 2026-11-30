from datetime import UTC, datetime

from app import app
from fastapi.testclient import TestClient
from invoices.store import get_now, get_store, seed

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)


def client():
    store = seed(NOW)
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_now] = lambda: NOW
    return TestClient(app), store


def test_partial_credit_reduces_what_is_left():
    c, store = client()
    r = c.post("/invoices/INV-1001/credits", json={"line": "tomatoes", "cases": 1})
    assert r.status_code == 200
    assert r.json() == {"credited": 5000, "cases_left": 1}
    assert [(x.line, x.cases, x.amount_cents) for x in store.credits] == [("tomatoes", 1, 5000)]


def test_credits_stop_at_the_shortfall():
    c, _ = client()
    assert c.post("/invoices/INV-1001/credits", json={"line": "tomatoes", "cases": 1}).status_code == 200
    assert c.post("/invoices/INV-1001/credits", json={"line": "tomatoes", "cases": 1}).json() == {
        "credited": 5000,
        "cases_left": 0,
    }
    r = c.post("/invoices/INV-1001/credits", json={"line": "tomatoes", "cases": 1})
    assert 400 <= r.status_code < 500
    assert "message" in r.json()


def test_asking_for_more_than_left_is_refused_and_issues_nothing():
    c, store = client()
    r = c.post("/invoices/INV-1001/credits", json={"line": "tomatoes", "cases": 3})
    assert r.status_code == 422
    assert "2 cases left" in r.json()["message"]
    assert store.credits == []


def test_line_without_shortfall_is_refused():
    c, _ = client()
    r = c.post("/invoices/INV-1001/credits", json={"line": "salmon", "cases": 1})
    assert r.status_code == 422
    assert "0 cases left" in r.json()["message"]


def test_unknown_invoice_and_line_are_refused_with_message():
    c, _ = client()
    r = c.post("/invoices/INV-9999/credits", json={"line": "tomatoes", "cases": 1})
    assert r.status_code == 404 and "message" in r.json()
    r = c.post("/invoices/INV-1001/credits", json={"line": "lettuce", "cases": 1})
    assert r.status_code == 404 and "message" in r.json()


def test_zero_or_malformed_requests_are_refused_with_message():
    c, _ = client()
    r = c.post("/invoices/INV-1001/credits", json={"line": "tomatoes", "cases": 0})
    assert r.status_code == 422 and "message" in r.json()
    r = c.post("/invoices/INV-1001/credits", json={"line": "tomatoes", "cases": "two"})
    assert r.status_code == 422 and "message" in r.json()


def test_credit_shows_on_invoice():
    c, _ = client()
    c.post("/invoices/INV-1002/credits", json={"line": "lettuce", "cases": 1})
    credits = c.get("/invoices/INV-1002").json()["credits"]
    assert credits == [{"line": "lettuce", "cases": 1, "amount_cents": 3000}]
