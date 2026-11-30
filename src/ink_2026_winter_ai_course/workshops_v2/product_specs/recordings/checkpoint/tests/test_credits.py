from datetime import UTC, datetime

from app import app
from credits.service import CALL_LOG
from fastapi.testclient import TestClient
from invoices.store import get_now, get_store, seed

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)


def setup():
    store = seed(NOW)
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_now] = lambda: NOW
    return store, TestClient(app)


def credit(client, invoice_id, line, cases):
    return client.post(f"/invoices/{invoice_id}/credits", json={"line": line, "cases": cases})


def calls(store, fn):
    return [c for c in CALL_LOG.get(store, []) if c["fn"] == fn]


def test_s1_refuses_more_cases_than_delivered():
    _, client = setup()
    r = credit(client, "INV-1001", "tomatoes", 9)
    assert r.status_code == 409
    assert r.json() == {"message": "Only 8 cases were delivered on this line."}


def test_s2_limits_credits_to_cases_left():
    store, client = setup()
    r = credit(client, "INV-1001", "salmon", 2)
    assert r.status_code == 200
    assert r.json() == {"credited": 20000, "cases_left": 2}

    r = credit(client, "INV-1001", "salmon", 3)
    assert r.status_code == 409
    assert r.json() == {"message": "2 cases left to credit"}
    assert len(store.credits) == 1


def test_s3_holds_credit_over_500_and_asks_approval_once():
    store, client = setup()
    r = credit(client, "INV-1001", "salmon", 3)
    assert r.status_code == 200
    assert r.json() == {"credited": 30000, "cases_left": 1}

    r = credit(client, "INV-1001", "tomatoes", 5)
    assert r.status_code == 409
    assert "approval" in r.json()["message"]
    assert [c.line for c in store.credits] == ["salmon"]
    assert len(calls(store, "request_approval")) == 1


def test_s4_refuses_invoice_older_than_24_hours():
    store, client = setup()
    r = credit(client, "INV-1003", "tomatoes", 1)
    assert r.status_code == 409
    assert "24 hours" in r.json()["message"]
    assert store.credits == []


def test_s5_refuses_zero_cases_with_422():
    _, client = setup()
    r = credit(client, "INV-1001", "tomatoes", 0)
    assert r.status_code == 422
    assert "message" in r.json()
