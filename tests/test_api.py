"""Feature 5 tests: FastAPI backend (A1-A2,A8-A11)."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from copilot.api import create_app
from copilot.knowledge import HelpSearch, build_index
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import FakeChatModel, fake_embeddings, memory_vector_store


def _search() -> HelpSearch:
    emb = fake_embeddings(size=64)
    client = memory_vector_store(emb)
    build_index(client, emb, collection="api_help")
    return HelpSearch(client, emb, collection="api_help", min_score=0.0)


def _client(model: FakeChatModel | None = None, **kwargs):
    model = model or FakeChatModel(responses=[AIMessage(content="Hello! How can I help?")])
    app = create_app(
        model=model,
        store=Store(),
        desk=TicketDesk(db_path=":memory:"),
        search=_search(),
        log_path=kwargs.pop("log_path", None),
        **kwargs,
    )
    return TestClient(app)


def test_A8_health() -> None:
    client = _client()
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_A1_A2_login_success_returns_token_and_logout_invalidates() -> None:
    client = _client()
    r = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"})
    assert r.status_code == 200
    data = r.json()
    assert data["customer_id"] == "C-101"
    assert data["name"] == "Ayesha Siddiqui"
    assert isinstance(data["token"], str) and len(data["token"]) >= 20

    r2 = client.post("/api/logout", headers={"Authorization": f"Bearer {data['token']}"})
    assert r2.status_code == 200
    assert r2.json()["ok"] is True

    r3 = client.get("/api/tickets", headers={"Authorization": f"Bearer {data['token']}"})
    assert r3.status_code == 401


def test_A1_wrong_id_and_wrong_digits_same_message() -> None:
    client = _client()
    bad_id = client.post("/api/login", json={"customer_id": "C-999", "last4": "4567"})
    bad_digits = client.post("/api/login", json={"customer_id": "C-101", "last4": "0000"})
    assert bad_id.status_code == 401
    assert bad_digits.status_code == 401
    assert bad_id.json() == {"detail": "Wrong customer ID or digits."}
    assert bad_digits.json() == {"detail": "Wrong customer ID or digits."}


def test_A10_missing_or_bad_token_refused() -> None:
    client = _client()
    r = client.post("/api/chat", json={"chat_id": "c1", "message": "hi"})
    assert r.status_code == 401
    r2 = client.get("/api/tickets", headers={"Authorization": "Bearer nope"})
    assert r2.status_code == 401


def test_A8_A9_chat_returns_reply_sources_ticket(tmp_path) -> None:
    model = FakeChatModel(responses=[AIMessage(content="Delivery fee is Rs 150.")])
    client = _client(model=model, log_path=tmp_path / "log.jsonl")
    login = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()
    r = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {login['token']}"},
        json={"chat_id": "chat-1", "message": "How much is delivery?"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["chat_id"] == "chat-1"
    assert isinstance(body["reply"], str) and body["reply"]
    assert isinstance(body["sources"], list)
    assert body["ticket"] is None or {"ticket_id", "status"} <= set(body["ticket"].keys())


def test_A8_tickets_endpoint_returns_only_customer_tickets() -> None:
    client = _client()
    login = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()
    r = client.get("/api/tickets", headers={"Authorization": f"Bearer {login['token']}"})
    assert r.status_code == 200
    assert r.json() == {"tickets": []}


def test_A11_tool_failure_returns_safe_apology_no_crash(tmp_path) -> None:
    class BrokenSearch:
        def search(self, query: str):
            raise RuntimeError("boom")

    model = FakeChatModel(responses=[_ for _ in []])  # not used; tool fails before model in this test shape
    # Use a model that will attempt tool then recover via normal agent; easier: direct broken app chat.
    from copilot.customer_agent import build_customer_agent, load_customers
    from copilot.store import Store
    from copilot.tickets import TicketDesk

    # Build app with broken search and a model that calls search_help then gives apology.
    model2 = FakeChatModel(
        responses=[
            {
                "content": "",
                "tool_calls": [{"name": "search_help", "args": {"query": "delivery"}, "id": "c1"}],
            },
            AIMessage(content="Sorry, I could not check that right now. I can create a ticket for you."),
        ]
    )
    app = create_app(
        model=model2,
        store=Store(),
        desk=TicketDesk(db_path=":memory:"),
        search=BrokenSearch(),
        log_path=tmp_path / "log.jsonl",
    )
    client = TestClient(app)
    login = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()
    r = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {login['token']}"},
        json={"chat_id": "chat-1", "message": "delivery fee?"},
    )
    assert r.status_code == 200
    body = r.json()
    assert "sorry" in body["reply"].lower() or "ticket" in body["reply"].lower()
