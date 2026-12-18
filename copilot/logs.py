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
