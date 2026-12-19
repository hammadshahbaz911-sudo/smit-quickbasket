"""Feature 2 log tests (L1 to L6)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from copilot.cli import main
from copilot.logs import log_event, summarize_logs


def read_lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def test_L1a_log_event_writes_one_json_object_per_line(tmp_path: Path):
    path = tmp_path / "nested" / "copilot.jsonl"
    first = log_event(path, "message_in", text="hello")
    second = log_event(path, "message_out", text="hi")

    raw_lines = path.read_text(encoding="utf-8").splitlines()
    assert len(raw_lines) == 2
    assert first == json.loads(raw_lines[0])
    assert second == json.loads(raw_lines[1])


def test_L2a_log_line_has_required_fields(tmp_path: Path):
    path = tmp_path / "copilot.jsonl"
    line = log_event(path, "message_in", level="INFO", thread_id="thread-1", text="hello")

    assert line["level"] == "INFO"
    assert line["event"] == "message_in"
    assert line["thread_id"] == "thread-1"
    assert datetime.fromisoformat(line["time"])
    assert line["text"] == "hello"


def test_L3a_normal_turn_logs_message_tool_and_message_out(tmp_path: Path):
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", level="INFO", thread_id="t1", text="Where is QB-1005?")
    log_event(
        path,
        "tool_call",
        level="INFO",
        thread_id="t1",
        tool="get_order",
        args={"order_id": "QB-1005"},
        ok=True,
        ms=3,
    )
    log_event(path, "message_out", level="INFO", thread_id="t1", text="It is out for delivery.")
    lines = read_lines(path)

    assert [(line["event"], line["level"]) for line in lines] == [
        ("message_in", "INFO"),
        ("tool_call", "INFO"),
        ("message_out", "INFO"),
    ]


def test_L3b_event_levels_and_names(tmp_path: Path):
    path = tmp_path / "copilot.jsonl"
    cases = [
        ("approval", "INFO"),
        ("guardrail_blocked", "WARNING"),
        ("prompt_leak_blocked", "WARNING"),
        ("chat_flagged", "WARNING"),
        ("error", "ERROR"),
    ]
    for event, level in cases:
        log_event(path, event, level=level, rule="jailbreak", where="test", error="boom")

    lines = read_lines(path)
    assert [(line["event"], line["level"]) for line in lines] == cases


def test_L4a_masks_phone_in_logged_text(tmp_path: Path):
    path = tmp_path / "copilot.jsonl"
    line = log_event(
        path,
        "message_in",
        level="INFO",
        thread_id="t1",
        text="Call 0300-1234567 about QB-1001",
    )

    assert line["text"] == "Call [PHONE] about QB-1001"
    assert "0300-1234567" not in path.read_text(encoding="utf-8")


def test_L4b_truncates_long_message_text(tmp_path: Path):
    path = tmp_path / "copilot.jsonl"
    line = log_event(path, "message_out", level="INFO", thread_id="t1", text="x" * 600)
    blocked = log_event(
        path,
        "guardrail_blocked",
        level="WARNING",
        thread_id="t1",
        rule="jailbreak",
        text="y" * 300,
    )

    assert len(line["text"]) == 500
    assert len(blocked["text"]) == 200


def test_L4c_masks_tool_args(tmp_path: Path):
    path = tmp_path / "copilot.jsonl"
    line = log_event(
        path,
        "tool_call",
        level="INFO",
        thread_id="t1",
        tool="create_ticket",
        args={
            "summary": "Call 0300-1234567 or email me@example.com",
            "notes": ["CNIC 12345-1234567-1", "card 4111 1111 1111 1111"],
        },
        ok=True,
        ms=2,
    )

    assert line["args"]["summary"] == "Call [PHONE] or email [EMAIL]"
    assert line["args"]["notes"] == ["CNIC [CNIC]", "card [CARD]"]
    raw = path.read_text(encoding="utf-8")
    assert "0300-1234567" not in raw
    assert "me@example.com" not in raw
    assert "12345-1234567-1" not in raw
    assert "4111 1111 1111 1111" not in raw


def test_L5a_tool_call_log_has_required_fields(tmp_path: Path):
    path = tmp_path / "copilot.jsonl"
    line = log_event(
        path,
        "tool_call",
        level="INFO",
        thread_id="t1",
        tool="find_products",
        args={"query": "rice"},
        ok=False,
        ms=7,
    )

    assert set(line) >= {"time", "level", "event", "thread_id", "tool", "args", "ok", "ms"}
    assert line["tool"] == "find_products"
    assert line["args"] == {"query": "rice"}
    assert line["ok"] is False
    assert line["ms"] == 7


def test_L6a_approval_log_has_required_fields(tmp_path: Path):
    path = tmp_path / "copilot.jsonl"
    line = log_event(
        path,
        "approval",
        level="INFO",
        thread_id="t1",
        tool="issue_refund",
        decision="reject",
        reason="Too expensive",
    )

    assert set(line) >= {"time", "level", "event", "thread_id", "tool", "decision", "reason"}
    assert line["decision"] in {"approve", "reject", "auto"}
    assert line["reason"] == "Too expensive"


@pytest.mark.parametrize("level", ["INFO", "WARNING", "ERROR"])
def test_L3b_log_levels_are_valid(tmp_path: Path, level: str):
    path = tmp_path / "copilot.jsonl"
    line = log_event(path, "error", level=level, where="test", error="boom")
    assert line["level"] == level


def test_L7a_summary_counts_expected_events(tmp_path: Path):
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", level="INFO", thread_id="t1", text="hello")
    log_event(path, "message_out", level="INFO", thread_id="t1", text="hi")
    log_event(path, "tool_call", level="INFO", tool="get_order", args={}, ok=True, ms=1)
    log_event(path, "tool_call", level="INFO", tool="get_order", args={}, ok=False, ms=2)
    log_event(path, "guardrail_blocked", level="WARNING", rule="jailbreak", text="x")
    log_event(path, "prompt_leak_blocked", level="WARNING")
    log_event(path, "approval", level="INFO", tool="issue_refund", decision="approve", reason="ok")
    log_event(path, "approval", level="INFO", tool="issue_refund", decision="auto", reason="auto")
    log_event(path, "approval", level="INFO", tool="issue_refund", decision="reject", reason="no")
    log_event(path, "error", level="ERROR", where="tool", error="boom")

    assert summarize_logs(path) == {
        "messages_in": 1,
        "messages_out": 1,
        "tool_calls": 2,
        "tool_errors": 1,
        "blocked": 2,
        "refunds_approved": 2,
        "refunds_rejected": 1,
        "errors": 1,
    }


def test_L7b_missing_log_summary_is_zeros(tmp_path: Path):
    path = tmp_path / "missing" / "copilot.jsonl"
    assert summarize_logs(path) == {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }


def test_L8a_logs_command_prints_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", level="INFO", thread_id="t1", text="hello")
    log_event(path, "message_out", level="INFO", thread_id="t1", text="hi")

    assert main(["logs"], log_path=path) == 0
    output = capsys.readouterr().out
    assert "messages_in" in output
    assert "messages_out" in output
    assert "tool_calls" in output


def test_L8b_logs_last_lines_readable(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = tmp_path / "copilot.jsonl"
    log_event(path, "message_in", level="INFO", thread_id="t1", text="hello")
    log_event(path, "tool_call", level="INFO", thread_id="t1", tool="get_order", args={}, ok=True, ms=1)
    log_event(path, "message_out", level="INFO", thread_id="t1", text="done")

    assert main(["logs", "--last", "2"], log_path=path) == 0
    output = capsys.readouterr().out
    assert "message_out" in output
    assert "tool_call" in output
    assert "message_in" not in output
