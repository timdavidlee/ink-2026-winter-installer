"""The service starts, answers, and its assistant runs. No network, no key."""

from datetime import UTC, datetime

from app import app
from assistant.graph import build_graph
from fastapi.testclient import TestClient
from invoices.store import get_now, get_store, seed
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

NOW = datetime(2026, 3, 2, 12, 0, tzinfo=UTC)


def client() -> TestClient:
    store = seed(NOW)
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_now] = lambda: NOW
    return TestClient(app)


def test_health():
    assert client().get("/health").json() == {"ok": True}


def test_invoice_has_two_lines():
    r = client().get("/invoices/INV-1001")
    assert r.status_code == 200
    assert [line["key"] for line in r.json()["lines"]] == ["tomatoes", "salmon"]


class FakeModel(GenericFakeChatModel):
    """Replays scripted replies; accepts the tools and ignores them."""

    def bind_tools(self, tools, **kwargs):
        return self


def test_assistant_calls_get_invoice_and_answers():
    replies = [
        AIMessage(
            "",
            tool_calls=[{"name": "get_invoice", "args": {"invoice_id": "INV-1001"}, "id": "c1"}],
        ),
        AIMessage("INV-1001 has tomatoes and salmon. Which line was short?"),
    ]
    graph = build_graph(FakeModel(messages=iter(replies)), client())
    out = graph.invoke({"messages": [("user", "Something was wrong on INV-1001.")]})
    tool_results = [m for m in out["messages"] if m.type == "tool"]
    assert tool_results and "Roma tomatoes" in tool_results[0].content
    assert out["messages"][-1].content.endswith("Which line was short?")
