"""Terminal commands for the QuickBasket support copilot."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Sequence
from uuid import uuid4

from .logs import log_event, last_log_events, summarize_logs

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
InputFn = Callable[[str], str]
OutputFn = Callable[[str], None]


def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _emit(output_fn: OutputFn | None, text: str) -> None:
    """Write one line to the terminal or to an injected output function."""
    if output_fn is None:
        print(text)
    else:
        output_fn(text)


def _ask(input_fn: InputFn | None, prompt: str) -> str:
    """Read one line from the terminal or from an injected input function."""
    if input_fn is None:
        return input(prompt)
    return input_fn(prompt)


def _content_text(content: Any) -> str:
    """Return printable text from a message's content value."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "".join(parts)
    return str(content)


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


def _chat_command(
    log_path: str | Path,
    model: Any | None,
    store: Any | None,
    input_fn: InputFn | None,
    output_fn: OutputFn | None,
) -> int:
    """Run the staff chat loop with tool steps and a delayed final reply."""
    from .agent import build_agent
    from .config import get_model
    from .store import Store

    active_model = model if model is not None else get_model()
    active_store = store if store is not None else Store()
    agent = build_agent(active_model, active_store, log_path=log_path)
    thread_id = str(uuid4())

    _emit(output_fn, "QuickBasket Support Copilot. Type 'new' for a new chat or 'exit' to stop.")
    while True:
        try:
            raw = _ask(input_fn, "Customer message: ")
        except (EOFError, KeyboardInterrupt):
            _emit(output_fn, "Goodbye.")
            return 0

        text = raw.strip()
        if not text:
            _emit(output_fn, "Please type a message.")
            continue
        command = text.casefold()
        if command in {"exit", "quit"}:
            _emit(output_fn, "Goodbye.")
            return 0
        if command == "new":
            thread_id = str(uuid4())
            _emit(output_fn, "New chat started.")
            continue

        config = {"configurable": {"thread_id": thread_id}}
        try:
            reply = ""
            for chunk in agent.stream(
                {"messages": [{"role": "user", "content": text}]},
                config=config,
                stream_mode="values",
            ):
                messages = chunk.get("messages", []) if isinstance(chunk, dict) else []
                if not messages:
                    continue
                latest = messages[-1]
                for call in getattr(latest, "tool_calls", None) or []:
                    args = json.dumps(call.get("args", {}), ensure_ascii=False)
                    _emit(output_fn, f"Tool: {call.get('name', 'tool')} {args}")
                if getattr(latest, "type", None) == "ai":
                    reply = _content_text(latest.content)
            _emit(output_fn, reply or "Sorry, I could not produce a reply.")
        except (EOFError, KeyboardInterrupt):
            _emit(output_fn, "Goodbye.")
            return 0
        except Exception as exc:
            log_event(
                log_path,
                "error",
                level="ERROR",
                thread_id=thread_id,
                where="chat",
                error=str(exc),
            )
            _emit(output_fn, "Sorry, something went wrong. I can create a ticket for you.")


def main(
    argv: Sequence[str] | None = None,
    log_path: str | Path | None = None,
    model: Any | None = None,
    store: Any | None = None,
    input_fn: InputFn | None = None,
    output_fn: OutputFn | None = None,
) -> int:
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
        return _chat_command(selected_log_path, model, store, input_fn, output_fn)
    if command == "triage":
        print("Triage is a bonus and is not built yet.")
        return 2

    print(f"Unknown command: {command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
