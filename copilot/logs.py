"""Safe JSONL event logging for the support copilot."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .safety import mask_pii

_MESSAGE_TEXT_LIMIT = 500
_GUARDRAIL_TEXT_LIMIT = 200


def _text_limit(event: str) -> int:
    """Return the documented text limit for an event."""
    return _GUARDRAIL_TEXT_LIMIT if event == "guardrail_blocked" else _MESSAGE_TEXT_LIMIT


def _mask_value(value: Any, event: str, key: str | None = None) -> Any:
    """Mask personal data in strings, dicts and lists; truncate logged text."""
    if isinstance(value, str):
        masked = mask_pii(value)
        if key == "text":
            return masked[: _text_limit(event)]
        return masked
    if isinstance(value, dict):
        return {str(name): _mask_value(item, event, str(name)) for name, item in value.items()}
    if isinstance(value, list):
        return [_mask_value(item, event, key) for item in value]
    if isinstance(value, tuple):
        return [_mask_value(item, event, key) for item in value]
    return value


def log_event(path: str | Path, event: str, level: str = "INFO", **fields: Any) -> dict[str, Any]:
    """Append one masked JSON line and return the record that was written."""
    record: dict[str, Any] = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "level": level,
        "event": event,
    }
    for name, value in fields.items():
        if value is None:
            continue
        record[name] = _mask_value(value, event, name)

    log_path = Path(path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def _read_log_events(path: str | Path) -> list[dict[str, Any]]:
    """Read parseable JSON lines from a log file; a missing file is empty."""
    log_path = Path(path)
    if not log_path.exists():
        return []
    events: list[dict[str, Any]] = []
    with log_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict):
                events.append(event)
    return events


def summarize_logs(path: str | Path) -> dict[str, int]:
    """Return the exact summary counts required by TECH-REQUIREMENTS.md."""
    summary = {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }
    for event in _read_log_events(path):
        name = event.get("event")
        level = event.get("level")
        if name == "message_in":
            summary["messages_in"] += 1
        elif name == "message_out":
            summary["messages_out"] += 1
        elif name == "tool_call":
            summary["tool_calls"] += 1
            if event.get("ok") is False:
                summary["tool_errors"] += 1
        elif name in {"guardrail_blocked", "prompt_leak_blocked"}:
            summary["blocked"] += 1
        elif name == "approval" and event.get("tool") == "issue_refund":
            decision = event.get("decision")
            if decision in {"approve", "auto"}:
                summary["refunds_approved"] += 1
            elif decision == "reject":
                summary["refunds_rejected"] += 1
        if level == "ERROR":
            summary["errors"] += 1
    return summary


def last_log_events(path: str | Path, count: int) -> list[dict[str, Any]]:
    """Return the last ``count`` readable log events."""
    if count <= 0:
        return []
    return _read_log_events(path)[-count:]
