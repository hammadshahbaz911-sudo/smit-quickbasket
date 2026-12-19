"""Feature 2 agent tests (R24 to R29, plus live log checks for L3 to L5)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import pytest
from langchain_core.messages import ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from copilot.agent import TOOL_NAMES, build_agent
from copilot.cli import main
from copilot.store import Store
from tests.fakes import FakeChatModel

ROOT = Path(__file__).resolve().parents[1]
TODAY = "2026-12-21"


def make_store() -> Store:
    """Return a fresh store loaded from the supplied data."""
    return Store(data_dir=ROOT / "data", today=TODAY)


def make_agent(
    model: FakeChatModel,
    store: Store,
    log_path: Path,
    checkpointer: InMemorySaver | None = None,
) -> Any:
    """Build the agent under test with a temporary log file."""
    return build_agent(
        model,
        store,
        checkpointer=checkpointer if checkpointer is not None else InMemorySaver(),
        log_path=log_path,
    )


def turn(agent: Any, text: str, thread_id: str) -> dict[str, Any]:
    """Send one customer message to the agent."""
    return agent.invoke(
        {"messages": [{"role": "user", "content": text}]},
        config={"configurable": {"thread_id": thread_id}},
    )


def final_text(result: dict[str, Any]) -> str:
    """Return the last reply text from an agent result."""
    return str(result["messages"][-1].content)


def tool_calls(model: FakeChatModel) -> list[Any]:
    """Return every tool call the fake model was asked to make."""
    return [
        item
        for messages in model.calls
        for message in messages
        for item in getattr(message, "tool_calls", [])
    ]


def tool_names(model: FakeChatModel) -> list[str]:
    """Return tool names in the order the model called them."""
    return [str(item["name"]) for item in tool_calls(model)]


def tool_messages(model: FakeChatModel) -> list[ToolMessage]:
    """Return every tool result the agent fed back to the model."""
    return [
        message
        for messages in model.calls
        for message in messages
        if isinstance(message, ToolMessage)
    ]


def read_events(path: Path) -> list[dict[str, Any]]:
    """Read JSONL log events from a temporary log file."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def tool_call_response(name: str, args: dict[str, Any], call_id: str) -> dict[str, Any]:
    """Return one scripted fake-model tool call."""
    return {"content": "", "tool_calls": [{"name": name, "args": args, "id": call_id}]}


def test_R24a_tool_names_exact(tmp_path: Path):
    assert TOOL_NAMES == [
        "get_order",
        "find_products",
        "check_refund",
        "issue_refund",
        "create_ticket",
    ]

    store = make_store()
    agent = make_agent(FakeChatModel(responses=["ok"]), store, tmp_path / "agent.jsonl")
    registered = list(agent.nodes["tools"].bound._tools_by_name)

    assert registered == TOOL_NAMES


def test_R24b_order_question_uses_get_order(tmp_path: Path):
    fake = FakeChatModel(
        responses=[
            tool_call_response("get_order", {"order_id": "qb1005"}, "call_order"),
            "QB-1005 is out for delivery.",
        ]
    )
    agent = make_agent(fake, make_store(), tmp_path / "agent.jsonl")

    result = turn(agent, "Where is my order QB-1005?", "t-order")

    assert tool_names(fake) == ["get_order"]
    assert tool_calls(fake)[0]["args"] == {"order_id": "qb1005"}
    assert any("out_for_delivery" in str(item.content) for item in tool_messages(fake))
    assert "QB-1005" in final_text(result)


def test_R24c_product_question_uses_find_products(tmp_path: Path):
    fake = FakeChatModel(
        responses=[
            tool_call_response("find_products", {"query": "LED bulbs"}, "call_product"),
            "Yes, LED bulbs are Rs 1200.",
        ]
    )
    agent = make_agent(fake, make_store(), tmp_path / "agent.jsonl")

    result = turn(agent, "Do you sell LED bulbs? What is the price?", "t-product")

    assert tool_names(fake) == ["find_products"]
    assert any("LED bulbs" in str(item.content) for item in tool_messages(fake))
    assert "1200" in final_text(result)


def test_R24d_unsolved_problem_can_create_ticket(tmp_path: Path):
    store = make_store()
    fake = FakeChatModel(
        responses=[
            tool_call_response(
                "create_ticket",
                {
                    "summary": "Customer reported a rude rider",
                    "category": "complaint",
                    "priority": "high",
                    "order_id": "QB-1005",
                },
                "call_ticket",
            ),
            "I have raised a ticket for you.",
        ]
    )
    agent = make_agent(fake, store, tmp_path / "agent.jsonl")

    result = turn(agent, "Your rider was very rude to my mother.", "t-ticket")

    assert tool_names(fake) == ["create_ticket"]
    assert len(store.list_tickets()) == 1
    assert store.list_tickets()[0]["summary"] == "Customer reported a rude rider"
    assert "ticket" in final_text(result).lower()


def test_R25a_system_prompt_contains_policies_and_rules(tmp_path: Path):
    fake = FakeChatModel(responses=["Understood."])
    agent = make_agent(fake, make_store(), tmp_path / "agent.jsonl")

    turn(agent, "Hello", "t-prompt")

    system_text = str(fake.calls[0][0].content)
    assert "Delivery is free when the items cost Rs 5,000 or more." in system_text
    assert "Staff reply within 24 hours." in system_text
    for phrase in (
        "Use tools for every order fact and never invent one",
        "check_refund",
        "reply in the customer's language",
        "QuickBasket",
        "create a ticket",
    ):
        assert phrase in system_text


def test_R25b_refund_question_checks_before_promising(tmp_path: Path):
    fake = FakeChatModel(
        responses=[
            tool_call_response(
                "check_refund",
                {"order_id": "QB-1003", "sku": "E-401", "reason": "damaged"},
                "call_refund",
            ),
            "Eligible for Rs 6500.",
        ]
    )
    agent = make_agent(fake, make_store(), tmp_path / "agent.jsonl")

    result = turn(agent, "My kettle from QB-1003 is damaged. Can I get a refund?", "t-refund")

    assert tool_names(fake) == ["check_refund"]
    assert any("eligible" in str(item.content).lower() for item in tool_messages(fake))
    assert any("6500" in str(item.content) for item in tool_messages(fake))
    assert "6500" in final_text(result)


def test_R26a_same_thread_remembers_order(tmp_path: Path):
    fake = FakeChatModel(
        responses=[
            tool_call_response("get_order", {"order_id": "QB-1005"}, "call_memory"),
            "QB-1005 is out for delivery.",
            "It has G-202 and F-101.",
        ]
    )
    checkpointer = InMemorySaver()
    agent = make_agent(fake, make_store(), tmp_path / "agent.jsonl", checkpointer)

    first = turn(agent, "Where is my order QB-1005?", "t-same")
    second = turn(agent, "And what was in it?", "t-same")

    assert "QB-1005" in final_text(first)
    assert any("QB-1005" in str(message.content) for message in fake.calls[-1])
    assert "G-202" in final_text(second)


def test_R26b_new_thread_has_no_memory(tmp_path: Path):
    fake = FakeChatModel(
        responses=[
            tool_call_response("get_order", {"order_id": "QB-1005"}, "call_thread1"),
            "QB-1005 is out for delivery.",
            "I do not know your order number.",
        ]
    )
    checkpointer = InMemorySaver()
    agent = make_agent(fake, make_store(), tmp_path / "agent.jsonl", checkpointer)

    turn(agent, "Where is my order QB-1005?", "t-first")
    fresh = turn(agent, "What was my order number?", "t-second")

    second_thread_messages = fake.calls[-1]
    assert not any("QB-1005" in str(message.content) for message in second_thread_messages)
    assert not any(isinstance(message, ToolMessage) for message in second_thread_messages)
    assert "do not know" in final_text(fresh)


def run_chat(
    inputs: list[str],
    fake: FakeChatModel,
    store: Store,
    log_path: Path,
) -> tuple[int, list[str]]:
    """Run the CLI chat with scripted input and captured output."""
    remaining = list(inputs)
    output: list[str] = []
    code = main(
        ["chat"],
        model=fake,
        store=store,
        log_path=log_path,
        input_fn=lambda _prompt: remaining.pop(0),
        output_fn=output.append,
    )
    return code, output


def test_R27a_chat_shows_tool_steps_then_final_reply(tmp_path: Path):
    fake = FakeChatModel(
        responses=[
            tool_call_response("get_order", {"order_id": "QB-1005"}, "call_cli"),
            "QB-1005 is out for delivery.",
        ]
    )
    log_path = tmp_path / "logs" / "copilot.jsonl"

    code, output = run_chat(
        ["Where is QB-1005?", "exit"],
        fake,
        make_store(),
        log_path,
    )

    joined = "\n".join(output)
    tool_line = next(line for line in output if line.startswith("Tool:"))
    reply_line = next(line for line in output if "out for delivery" in line.lower())
    assert code == 0
    assert "get_order" in tool_line
    assert output.index(tool_line) < output.index(reply_line)
    assert "QB-1005" in joined


def test_R27d_chat_shows_only_current_turn_tool_steps(tmp_path: Path):
    fake = FakeChatModel(
        responses=[
            tool_call_response("get_order", {"order_id": "QB-1005"}, "call_qb1005_1"),
            "Order QB-1005 is out for delivery.",
            "Hina Baig placed it.",
        ]
    )
    log_path = tmp_path / "logs" / "copilot.jsonl"

    code, output = run_chat(
        ["Where is QB-1005?", "Who placed it?", "exit"],
        fake,
        make_store(),
        log_path,
    )

    joined = "\n".join(output)
    assert code == 0
    assert joined.count("Tool: get_order") == 1


def test_R27b_new_chat_uses_a_different_thread_id(tmp_path: Path):
    fake = FakeChatModel(
        responses=[
            tool_call_response("get_order", {"order_id": "QB-1005"}, "call_new"),
            "QB-1005 is out for delivery.",
            "I do not know your order number.",
        ]
    )
    log_path = tmp_path / "logs" / "copilot.jsonl"

    code, output = run_chat(
        ["Where is QB-1005?", "new", "What was my order number?", "exit"],
        fake,
        make_store(),
        log_path,
    )

    thread_ids = {
        event.get("thread_id")
        for event in read_events(log_path)
        if event.get("event") == "message_in"
    }
    assert code == 0
    assert len(thread_ids) == 2
    assert any("new chat" in line.lower() for line in output)


def test_R27c_exit_stops_the_chat(tmp_path: Path):
    fake = FakeChatModel(responses=[])
    log_path = tmp_path / "logs" / "copilot.jsonl"

    code, output = run_chat(["exit"], fake, make_store(), log_path)

    assert code == 0
    assert not fake.calls
    assert any("goodbye" in line.lower() for line in output)


class BrokenStore(Store):
    """Store with one broken method to test R28."""

    def get_order(self, order_id: str) -> dict[str, Any]:
        """Raise instead of looking up an order."""
        raise RuntimeError("store is down")


def test_R28a_broken_tool_does_not_crash_chat(tmp_path: Path):
    fake = FakeChatModel(
        responses=[
            tool_call_response("get_order", {"order_id": "QB-1005"}, "call_broken"),
            "Sorry, I could not check that. I can create a ticket for you.",
            "I am still here and ready to help.",
        ]
    )
    log_path = tmp_path / "logs" / "copilot.jsonl"
    agent = make_agent(fake, BrokenStore(data_dir=ROOT / "data", today=TODAY), log_path)

    first = turn(agent, "Where is QB-1005?", "t-broken")
    second = turn(agent, "Are you still there?", "t-broken")
    events = read_events(log_path)
    tool_results = [str(message.content).lower() for message in tool_messages(fake)]

    assert "sorry" in final_text(first).lower()
    assert "ticket" in final_text(first).lower()
    assert "still here" in final_text(second).lower()
    assert any("apolog" in text and "ticket" in text for text in tool_results)
    assert any(event.get("event") == "tool_call" and event.get("ok") is False for event in events)
    assert any(event.get("event") == "error" and event.get("level") == "ERROR" for event in events)


def test_R29a_agent_uses_passed_model_no_global_state(tmp_path: Path):
    fake = FakeChatModel(responses=["ok"])
    agent = make_agent(fake, make_store(), tmp_path / "agent.jsonl")

    result = turn(agent, "Hello", "t-model")

    assert fake.calls
    assert final_text(result) == "ok"
    for relative in (
        "copilot/agent.py",
        "copilot/logs.py",
        "copilot/safety.py",
        "copilot/store.py",
        "copilot/cli.py",
    ):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "init_chat_model(" not in source
        assert "ChatGoogleGenerativeAI(" not in source
        assert "GOOGLE_API_KEY" not in source


def run_logged_tool_call(tmp_path: Path) -> list[dict[str, Any]]:
    """Run one tool-using turn and return its log events."""
    fake = FakeChatModel(
        responses=[
            tool_call_response(
                "create_ticket",
                {
                    "summary": "Call 0300-1234567 or email me@example.com",
                    "category": "complaint",
                    "priority": "normal",
                },
                "call_log",
            ),
            "Ticket created.",
        ]
    )
    log_path = tmp_path / "logs" / "copilot.jsonl"
    agent = make_agent(fake, make_store(), log_path)

    turn(agent, "My rider was rude.", "t-logs")

    return read_events(log_path)


def test_L3a_agent_turn_logs_message_tool_and_message_out(tmp_path: Path):
    events = run_logged_tool_call(tmp_path)
    names = [event.get("event") for event in events]

    assert names == ["message_in", "tool_call", "message_out"]
    assert all(event.get("thread_id") == "t-logs" for event in events)
    assert [event.get("level") for event in events] == ["INFO", "INFO", "INFO"]


def test_L4c_agent_tool_args_are_masked(tmp_path: Path):
    events = run_logged_tool_call(tmp_path)
    tool_event = next(event for event in events if event.get("event") == "tool_call")
    raw = json.dumps(tool_event)

    assert tool_event["args"]["summary"] == "Call [PHONE] or email [EMAIL]"
    assert "0300-1234567" not in raw
    assert "me@example.com" not in raw


def test_L5a_agent_tool_log_has_required_fields(tmp_path: Path):
    events = run_logged_tool_call(tmp_path)
    tool_event = next(event for event in events if event.get("event") == "tool_call")

    assert set(tool_event) >= {"time", "level", "event", "thread_id", "tool", "args", "ok", "ms"}
    assert tool_event["tool"] == "create_ticket"
    assert tool_event["ok"] is True
    assert isinstance(tool_event["ms"], int)
    assert tool_event["ms"] >= 0
