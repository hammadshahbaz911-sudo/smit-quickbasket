"""Terminal commands for the QuickBasket support copilot."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Sequence
from uuid import uuid4

from langgraph.types import Command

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


def _approval_decision(
    interrupt_value: dict[str, Any],
    input_fn: InputFn | None,
    output_fn: OutputFn | None,
) -> tuple[dict[str, Any], str, str]:
    """Ask staff to approve or reject a paused refund action."""
    action = (interrupt_value.get("action_requests") or [{}])[0]
    tool = str(action.get("name", "tool"))
    args = action.get("args", {}) or {}
    _emit(output_fn, f"Approval needed for {tool}: {json.dumps(args, ensure_ascii=False)}")
    while True:
        decision = _ask(input_fn, "approve or reject? ").strip().lower()
        if decision in {"approve", "reject"}:
            break
        _emit(output_fn, "Please type approve or reject.")
    reason = _ask(input_fn, "Reason: ").strip() or ("Approved by staff" if decision == "approve" else "Rejected by staff")
    if decision == "approve":
        return {"decisions": [{"type": "approve"}]}, "approve", reason
    return {"decisions": [{"type": "reject", "message": reason}]}, "reject", reason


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
            try:
                snapshot = agent.get_state(config)
                start_index = len(((snapshot.values or {}).get("messages", []) if snapshot else []))
            except Exception:
                start_index = 0

            result = agent.invoke(
                {"messages": [{"role": "user", "content": text}]},
                config=config,
            )
            while isinstance(result, dict) and result.get("__interrupt__"):
                interrupt_obj = result["__interrupt__"][0]
                interrupt_value = getattr(interrupt_obj, "value", interrupt_obj)
                value = interrupt_value if isinstance(interrupt_value, dict) else {}
                payload, decision, reason = _approval_decision(value, input_fn, output_fn)
                action_requests = value.get("action_requests") or []
                tool_name = str(action_requests[0].get("name", "issue_refund")) if action_requests else "issue_refund"
                log_event(
                    log_path,
                    "approval",
                    level="INFO",
                    thread_id=thread_id,
                    tool=tool_name,
                    decision=decision,
                    reason=reason,
                )
                result = agent.invoke(Command(resume=payload), config=config)

            messages = result.get("messages", []) if isinstance(result, dict) else []
            new_messages = messages[start_index:] if start_index <= len(messages) else messages
            reply = ""
            seen_tool_calls: set[str] = set()
            for message in new_messages:
                for call in getattr(message, "tool_calls", None) or []:
                    call_id = str(call.get("id") or f"{call.get('name')}:{json.dumps(call.get('args', {}), sort_keys=True, ensure_ascii=False)}")
                    if call_id in seen_tool_calls:
                        continue
                    seen_tool_calls.add(call_id)
                    args = json.dumps(call.get("args", {}), ensure_ascii=False)
                    _emit(output_fn, f"Tool: {call.get('name', 'tool')} {args}")
                if getattr(message, "type", None) == "ai":
                    text_out = _content_text(getattr(message, "content", ""))
                    if text_out:
                        reply = text_out
            if not reply:
                reply = "Sorry, I need to stop here for safety. Please try a simpler request or contact support."
            _emit(output_fn, reply)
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
        print("Usage: python -m copilot.cli {chat|logs|triage|web}")
        return 2

    command = args[0]
    if command == "logs":
        return _logs_command(args[1:], selected_log_path)
    if command == "chat":
        return _chat_command(selected_log_path, model, store, input_fn, output_fn)
    if command == "triage":
        print("Triage is a bonus and is not built yet.")
        return 2
    if command == "web":
        import os
        import uvicorn

        host = os.getenv("HOST", "127.0.0.1")
        port = int(os.getenv("PORT", "8000"))
        uvicorn.run("copilot.web:app", host=host, port=port, reload=False)
        return 0

    print(f"Unknown command: {command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
