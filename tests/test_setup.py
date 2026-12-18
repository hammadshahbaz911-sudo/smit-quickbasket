"""Setup tests (S7)."""

from __future__ import annotations

import json
from pathlib import Path

from langchain_core.tools import tool

from copilot.config import store_today
from tests.fakes import FakeChatModel


def test_S7_data_files_load():
    root = Path(__file__).resolve().parents[1]
    orders = json.loads((root / "data" / "orders.json").read_text(encoding="utf-8"))
    products = json.loads((root / "data" / "products.json").read_text(encoding="utf-8"))
    assert isinstance(orders, list)
    assert isinstance(products, list)
    assert len(orders) == 25
    assert len(products) == 20
    # spot check key fields exist
    assert orders[0]["order_id"] == "QB-1001"
    assert "sku" in products[0]


def test_S7_fake_model_works_in_agent_tool_call():
    # Verifies fake model works inside a LangChain create_agent tool call.
    from langchain.agents import create_agent

    @tool
    def ping(name: str) -> str:
        """Return a greeting."""
        return f"pong:{name}"

    fake = FakeChatModel(
        responses=[
            {
                "content": "",
                "tool_calls": [
                    {"name": "ping", "args": {"name": "qb"}, "id": "call_1"}
                ],
            },
            "done",
        ]
    )

    agent = create_agent(fake, tools=[ping], system_prompt="You are a test agent.")
    result = agent.invoke({"messages": [{"role": "user", "content": "hi"}]})
    # Agent should finish and produce messages; last AI message should be "done"
    messages = result["messages"]
    assert messages[-1].content == "done"
    # fake recorded calls (at least the initial model call + follow-up)
    assert len(fake.calls) >= 2


def test_S7_settings_read_from_env(monkeypatch):
    monkeypatch.setenv("STORE_TODAY", "2026-12-21")
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    assert store_today() == "2026-12-21"
