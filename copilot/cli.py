"""Terminal commands for the QuickBasket support copilot."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Sequence

from .logs import last_log_events, summarize_logs

DEFAULT_LOG_PATH = "logs/copilot.jsonl"


def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _logs_command(args: Sequence[str], log_path: str | Path) -> int:
    if not args:
        _print_json(summarize_logs(log_path))
        return 0

    if args[0] != "--last" or len(args) != 2:
        print("Usage: python -m copilot.cli logs [--last N]")
        return 2

    try:
        count = int(args[1])
    except ValueError:
        print("--last needs a whole number")
        return 2

    for event in last_log_events(log_path, count):
        _print_json(event)
    return 0


def main(argv: Sequence[str] | None = None, log_path: str | Path | None = None) -> int:
    """Dispatch terminal commands. Returns a process exit code."""
    args = list(sys.argv[1:] if argv is None else argv)
    selected_log_path = Path(log_path) if log_path is not None else Path(DEFAULT_LOG_PATH)

    if not args:
        print("Usage: python -m copilot.cli {chat|logs|triage}")
        return 2

    command = args[0]
    if command == "logs":
        return _logs_command(args[1:], selected_log_path)
    if command == "chat":
        print("Chat is not available until Feature 2 agent tasks are complete.")
        return 2
    if command == "triage":
        print("Triage is a bonus and is not built yet.")
        return 2

    print(f"Unknown command: {command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
