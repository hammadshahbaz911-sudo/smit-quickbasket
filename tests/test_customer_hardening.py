"""Feature 5 hardening tests (A1/A7/A10/A11/G15/G16)."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from copilot.api import create_app
from copilot.customer_agent import build_customer_agent, chat_once, load_customers
from copilot.knowledge import HelpSearch, build_index
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import FakeChatModel, fake_embeddings, memory_vector_store


def _tool_call(name: str, args: dict, call_id: str = "call-1") -> dict:
    return {"content": "", "tool_calls": [{"name": name, "args": args, "id": call_id}]}


def _search() -> HelpSearch:
    emb = fake_embeddings(size=64)
    client = memory_vector_store(emb)
    build_index(client, emb, collection="hard_help")
    return HelpSearch(client, emb, collection="hard_help", min_score=0.0)


def test_A7_check_refund_and_request_refund_hide_other_customer_order(tmp_path) -> None:
    model = FakeChatModel(
        responses=[
            _tool_call("check_refund", {"order_id": "QB-1002", "sku": "G-202", "reason": "damaged"}, "c1"),
            AIMessage(content="No order found with ID QB-1002."),
            _tool_call("request_refund", {"order_id": "QB-1002", "sku": "G-202", "reason": "damaged"}, "c2"),
            AIMessage(content="No order found with ID QB-1002."),
        ]
    )
    agent = build_customer_agent(
        model=model,
        store=Store(),
        desk=TicketDesk(db_path=":memory:"),
        search=_search(),
        customers=load_customers(),
        log_path=tmp_path / "log.jsonl",
    )

    r1 = chat_once(agent, "C-101", "chat-1", "check refund for QB-1002")
    r2 = chat_once(agent, "C-101", "chat-1", "request refund for QB-1002")

    assert "No order found with ID QB-1002" in r1["reply"]
    assert "No order found with ID QB-1002" in r2["reply"]
    # ensure no other-customer identity leaked
    joined = r1["reply"] + r2["reply"]
    assert "Bilal" not in joined
    assert "0373" not in joined


def test_A1_login_lockout_after_five_bad_attempts() -> None:
    model = FakeChatModel(responses=[AIMessage(content="hi")])
    client = TestClient(create_app(model=model, store=Store(), desk=TicketDesk(db_path=":memory:"), search=_search()))

    for _ in range(5):
        r = client.post("/api/login", json={"customer_id": "C-101", "last4": "0000"})
        assert r.status_code == 401
    locked = client.post("/api/login", json={"customer_id": "C-101", "last4": "0000"})
    assert locked.status_code == 429
    assert "Too many login attempts" in locked.json()["detail"]


def test_G16_chat_rate_limit_returns_429() -> None:
    model = FakeChatModel(responses=[AIMessage(content="ok") for _ in range(25)])
    client = TestClient(
        create_app(
            model=model,
            store=Store(),
            desk=TicketDesk(db_path=":memory:"),
            search=_search(),
            max_messages=2,
        )
    )
    login = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()
    h = {"Authorization": f"Bearer {login['token']}"}
    assert client.post("/api/chat", headers=h, json={"chat_id": "c1", "message": "hi"}).status_code == 200
    assert client.post("/api/chat", headers=h, json={"chat_id": "c1", "message": "hi again"}).status_code == 200
    third = client.post("/api/chat", headers=h, json={"chat_id": "c1", "message": "too much"})
    assert third.status_code == 429


def test_A12_session_token_not_logged(tmp_path) -> None:
    log_path = tmp_path / "log.jsonl"
    model = FakeChatModel(responses=[AIMessage(content="Hello")])
    client = TestClient(
        create_app(model=model, store=Store(), desk=TicketDesk(db_path=":memory:"), search=_search(), log_path=log_path)
    )
    login = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()
    token = login["token"]
    client.post("/api/chat", headers={"Authorization": f"Bearer {token}"}, json={"chat_id": "c1", "message": "hello"})
    content = log_path.read_text(encoding="utf-8")
    assert token not in content
    assert "C-101" in content


def test_A11_agent_exception_returns_safe_reply(tmp_path) -> None:
    class BoomAgent:
        def invoke(self, *args, **kwargs):
            raise RuntimeError("model down")

    # build app then swap agent
    app = create_app(model=FakeChatModel(responses=[AIMessage(content="unused")]), store=Store(), desk=TicketDesk(db_path=":memory:"), search=_search(), log_path=tmp_path/"log.jsonl")
    app.state.agent = BoomAgent()
    client = TestClient(app)
    login = client.post("/api/login", json={"customer_id": "C-101", "last4": "4567"}).json()
    r = client.post("/api/chat", headers={"Authorization": f"Bearer {login['token']}"}, json={"chat_id": "c1", "message": "hello"})
    assert r.status_code == 200
    body = r.json()
    assert "sorry" in body["reply"].lower()
    assert body["ticket"] is not None
    assert body["ticket"]["ticket_id"].startswith("T-")


def test_A11_handover_ticket_failure_returns_safe_reply(tmp_path) -> None:
    class BrokenHandoverDesk:
        def create(self, *args, **kwargs):
            raise RuntimeError("ticket database unavailable")

    app = create_app(
        model=FakeChatModel(responses=[AIMessage(content="Hello")]),
        store=Store(),
        desk=BrokenHandoverDesk(),
        search=_search(),
        log_path=tmp_path / "log.jsonl",
    )
    client = TestClient(app, raise_server_exceptions=False)
    login = client.post(
        "/api/login",
        json={"customer_id": "C-101", "last4": "4567"},
    ).json()

    response = client.post(
        "/api/chat",
        headers={"Authorization": f"Bearer {login['token']}"},
        json={"chat_id": "c1", "message": "I want to talk to a person"},
    )

    assert response.status_code == 200
    assert "sorry" in response.json()["reply"].lower()
    assert response.json()["ticket"] is None


def test_A10_cors_only_configured_origin() -> None:
    model = FakeChatModel(responses=[AIMessage(content="ok")])
    client = TestClient(create_app(model=model, store=Store(), desk=TicketDesk(db_path=":memory:"), search=_search(), frontend_origin="http://localhost:3000"))
    # preflight from allowed origin
    r = client.options(
        "/api/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"
    # disallowed origin should not be echoed
    r2 = client.options(
        "/api/login",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert r2.headers.get("access-control-allow-origin") != "http://evil.example"
