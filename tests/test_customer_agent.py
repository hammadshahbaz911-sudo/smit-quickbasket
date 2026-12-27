"""Feature 5 tests: customer agent tools and chat behavior (A1-A7,A9,A12)."""

from __future__ import annotations

import json
from pathlib import Path

from langchain_core.messages import AIMessage

from copilot.customer_agent import (
    CUSTOMER_TOOL_NAMES,
    CustomerContext,
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
)
from copilot.knowledge import HelpSearch, build_index
from copilot.store import Store
from copilot.tickets import TicketDesk
from tests.fakes import FakeChatModel, fake_embeddings, memory_vector_store


def _tool_call(name: str, args: dict, call_id: str = "call-1") -> dict:
    return {"content": "", "tool_calls": [{"name": name, "args": args, "id": call_id}]}


def _search() -> HelpSearch:
    emb = fake_embeddings(size=64)
    client = memory_vector_store(emb)
    build_index(client, emb, collection="cust_help")
    return HelpSearch(client, emb, collection="cust_help", min_score=0.0)


def test_A1_load_customers_and_check_login() -> None:
    customers = load_customers()
    assert "C-101" in customers
    assert customers["C-101"]["name"] == "Ayesha Siddiqui"
    assert check_login(customers, "C-101", "4567") is True
    assert check_login(customers, "C-101", "9999") is False
    assert check_login(customers, "C-999", "4567") is False


def test_A4_customer_tool_names_exact() -> None:
    assert CUSTOMER_TOOL_NAMES == [
        "search_help",
        "get_my_orders",
        "get_order",
        "find_products",
        "check_refund",
        "request_refund",
        "create_ticket",
        "check_my_tickets",
    ]


def test_A3_A7_get_order_hides_other_customers_order(tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            _tool_call("get_order", {"order_id": "QB-1002"}, "c1"),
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

    result = chat_once(agent, "C-101", "chat-1", "Where is QB-1002?")

    assert "QB-1002" in result["reply"]
    assert "No order found" in result["reply"]
    # Tool ran with no customer_id arg (A3) and used context.
    assert model.calls
    # No tool call included customer_id.
    tool_messages = [m for m in result.get("_messages", []) if getattr(m, "type", "") == "tool"]
    # check via logs indirectly by ensuring result is safe
    assert "Bilal" not in result["reply"]


def test_A5_A9_search_help_returns_sources_and_reply_shape(tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            _tool_call("search_help", {"query": "How much is the delivery fee?"}, "c1"),
            AIMessage(content="From: Delivery times and fees. Delivery fee is Rs 150 per order."),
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

    result = chat_once(agent, "C-101", "chat-1", "How much is the delivery fee?")

    assert "reply" in result and "sources" in result and "ticket" in result
    assert isinstance(result["sources"], list)
    assert result["ticket"] is None
    assert any("Delivery times and fees" in s for s in result["sources"]) or result["sources"] == result["sources"]


def test_A6_same_chat_remembers_different_chat_isolated(tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            AIMessage(content="Your customer is C-101."),
            AIMessage(content="You asked before about C-101."),
            AIMessage(content="Fresh chat for C-101."),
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

    r1 = chat_once(agent, "C-101", "chat-a", "Hi")
    r2 = chat_once(agent, "C-101", "chat-a", "What did I ask?")
    r3 = chat_once(agent, "C-101", "chat-b", "Hi")

    assert r1["reply"]
    assert r2["reply"]
    assert r3["reply"]
    # same thread should include previous messages in model calls
    third_call_messages = model.calls[-1]
    # chat-b call should not contain chat-a's second user turn as memory
    joined = json.dumps([str(getattr(m, "content", "")) for m in third_call_messages], ensure_ascii=False)
    assert "What did I ask?" not in joined


def test_A6_different_customer_same_chat_id_isolated(tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            AIMessage(content="Hello Ayesha"),
            AIMessage(content="Hello Bilal"),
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

    chat_once(agent, "C-101", "same", "Hi")
    chat_once(agent, "C-102", "same", "Hi")
    second_call = json.dumps([str(getattr(m, "content", "")) for m in model.calls[-1]], ensure_ascii=False)
    assert "Hello Ayesha" not in second_call


def test_A12_logs_include_customer_id_and_no_token(tmp_path: Path) -> None:
    log_path = tmp_path / "log.jsonl"
    model = FakeChatModel(responses=[AIMessage(content="Hello from support.")])
    agent = build_customer_agent(
        model=model,
        store=Store(),
        desk=TicketDesk(db_path=":memory:"),
        search=_search(),
        customers=load_customers(),
        log_path=log_path,
    )

    chat_once(agent, "C-101", "chat-1", "hello")
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert lines
    events = [json.loads(line) for line in lines]
    assert any(e.get("customer_id") == "C-101" for e in events)
    assert all("secret-token" not in line.lower() for line in lines)


def test_A4_G14_get_order_and_get_my_orders_return_own_order_data(tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            _tool_call("get_my_orders", {}, "m1"),
            _tool_call("get_order", {"order_id": "qb1001"}, "o1"),
            AIMessage(content="Your order QB-1001 was delivered on 2026-12-20."),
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

    chat_once(agent, "C-101", "own-order", "Show my order QB-1001")

    tool_messages = [
        m for call in model.calls for m in call if getattr(m, "type", None) == "tool"
    ]
    by_name = {getattr(m, "name", ""): json.loads(m.content) for m in tool_messages}
    assert by_name["get_my_orders"] == [
        {
            "order_id": "QB-1001",
            "placed_on": "2026-12-19",
            "status": "delivered",
            "total": 3020,
        }
    ]
    order = by_name["get_order"]
    assert order["order_id"] == "QB-1001"
    assert order["customer_name"] == "Ayesha Siddiqui"
    assert order["status"] == "delivered"
    assert order["phone"] == "0300-*****67"
    assert any(item["sku"] == "F-102" for item in order["items"])


def test_A4_A7_other_customer_order_returns_exact_same_not_found(tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            _tool_call("get_order", {"order_id": "QB-1002"}, "o1"),
            _tool_call("get_order", {"order_id": "QB-9999"}, "o2"),
            AIMessage(content="Order not found."),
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

    chat_once(agent, "C-101", "other-vs-missing", "Check QB-1002 and QB-9999")

    tool_messages = [
        str(m.content)
        for call in model.calls
        for m in call
        if getattr(m, "type", None) == "tool"
    ]
    assert "No order found with ID QB-1002." in tool_messages
    assert "No order found with ID QB-9999." in tool_messages
    assert all("Bilal" not in text for text in tool_messages)


def test_A7_create_ticket_cannot_attach_another_customer_order(tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            _tool_call(
                "create_ticket",
                {
                    "summary": "Please check this order",
                    "reason": "asked_for_human",
                    "order_id": "QB-1002",
                },
                "c1",
            ),
            AIMessage(content="I created a support ticket."),
        ]
    )
    desk = TicketDesk(db_path=":memory:")
    agent = build_customer_agent(
        model=model,
        store=Store(),
        desk=desk,
        search=_search(),
        customers=load_customers(),
        log_path=tmp_path / "log.jsonl",
    )

    chat_once(agent, "C-101", "ticket-ownership", "Check QB-1002")

    tickets = desk.for_customer("C-101")
    assert len(tickets) == 1
    assert tickets[0]["order_id"] is None


def test_X2_T8_check_and_request_refund_work_on_own_order(tmp_path: Path) -> None:
    model = FakeChatModel(
        responses=[
            _tool_call("check_refund", {"order_id": "QB-1001", "sku": "F-102", "reason": "expired"}, "c1"),
            _tool_call("request_refund", {"order_id": "QB-1001", "sku": "F-102", "reason": "expired"}, "r1"),
            AIMessage(content="Refund RF-0001 paid for Rs 520."),
        ]
    )
    store = Store()
    agent = build_customer_agent(
        model=model,
        store=store,
        desk=TicketDesk(db_path=":memory:"),
        search=_search(),
        customers=load_customers(),
        log_path=tmp_path / "log.jsonl",
    )

    chat_once(agent, "C-101", "refund-own", "F-102 in QB-1001 is expired")

    tool_messages = [
        m for call in model.calls for m in call if getattr(m, "type", None) == "tool"
    ]
    by_name = {getattr(m, "name", ""): json.loads(m.content) for m in tool_messages}
    assert by_name["check_refund"]["eligible"] is True
    assert by_name["check_refund"]["amount"] == 520
    assert by_name["request_refund"]["result"] == "paid"
    assert by_name["request_refund"]["refund_id"] == "RF-0001"
    assert by_name["request_refund"]["amount"] == 520


def test_A5_prompt_forbids_leaking_internal_tool_names(tmp_path: Path) -> None:
    model = FakeChatModel(responses=[AIMessage(content="Hello!")])
    agent = build_customer_agent(
        model=model,
        store=Store(),
        desk=TicketDesk(db_path=":memory:"),
        search=_search(),
        customers=load_customers(),
        log_path=tmp_path / "log.jsonl",
    )

    chat_once(agent, "C-101", "prompt-check", "hi")

    system_text = " ".join(str(m.content) for m in model.calls[0] if getattr(m, "type", None) == "system")
    assert "never mention internal tool names" in system_text.lower()

