"""Terminal commands for the QuickBasket support copilot."""

from __future__ import annotations

import json
import os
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
            reply = ""
            seen_tool_calls: set[str] = set()
            for message in messages:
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


def _rebuild_index_command() -> int:
    """Rebuild the help center vector index (Feature 4, K5)."""
    from .config import get_embeddings, get_vector_client
    from .knowledge import build_index

    collection = os.getenv("PINECONE_INDEX", "quickbasket-help").strip() or "quickbasket-help"
    try:
        build_index(get_vector_client(), get_embeddings(), collection=collection)
    except Exception as exc:
        print(f"Could not rebuild the help index: {exc}")
        return 1
    return 0


def _db_path_from_args(args: list[str]) -> tuple[str, list[str]]:
    db_path = os.getenv("DB_PATH", "db/quickbasket.db")
    rest: list[str] = []
    i = 0
    while i < len(args):
        if args[i] == "--db-path" and i + 1 < len(args):
            db_path = args[i + 1]
            i += 2
            continue
        rest.append(args[i])
        i += 1
    return db_path, rest


def _staff_command(args: list[str], db_path: str) -> int:
    if not args:
        print("Usage: python -m copilot.cli staff {tickets|show-ticket|reply-ticket|set-status|approve-refund|reject-refund} ...")
        return 2
    sub = args[0]
    from .store import Store
    from .tickets import TicketDesk, approve_refund_ticket, reject_refund_ticket

    desk = TicketDesk(db_path=db_path)
    store = Store(db_path=db_path)
    try:
        if sub == "tickets":
            print(json.dumps(desk.open_tickets(), ensure_ascii=False, indent=2))
            return 0
        if sub == "show-ticket" and len(args) >= 2:
            ticket = desk.get(args[1])
            if ticket is None:
                print(json.dumps({"ok": False, "error": "Ticket not found."}, ensure_ascii=False))
                return 2
            print(json.dumps(ticket, ensure_ascii=False, indent=2))
            return 0
        if sub == "reply-ticket" and len(args) >= 3:
            ticket_id = args[1]
            text = " ".join(args[2:])
            result = desk.reply(ticket_id, text)
            if result.get("ok"):
                log_event(DEFAULT_LOG_PATH, "ticket_updated", level="INFO", ticket_id=ticket_id, action="reply")
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result.get("ok") else 2
        if sub == "set-status" and len(args) >= 3:
            ticket_id, status = args[1], args[2]
            result = desk.set_status(ticket_id, status)
            if result.get("ok"):
                log_event(DEFAULT_LOG_PATH, "ticket_updated", level="INFO", ticket_id=ticket_id, status=status)
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result.get("ok") else 2
        if sub == "approve-refund" and len(args) >= 2:
            ticket_id = args[1]
            result = approve_refund_ticket(desk, store, ticket_id)
            if result.get("ok"):
                log_event(DEFAULT_LOG_PATH, "refund_paid", level="INFO", ticket_id=ticket_id, refund_id=result.get("refund_id"), amount=result.get("amount"))
                log_event(DEFAULT_LOG_PATH, "ticket_updated", level="INFO", ticket_id=ticket_id, status="resolved")
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result.get("ok") else 2
        if sub == "reject-refund" and len(args) >= 3:
            ticket_id = args[1]
            reason = " ".join(args[2:])
            result = reject_refund_ticket(desk, ticket_id, reason)
            if result.get("ok"):
                log_event(DEFAULT_LOG_PATH, "ticket_updated", level="INFO", ticket_id=ticket_id, status="resolved", action="reject_refund")
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result.get("ok") else 2
    except Exception as exc:
        print(f"Error: {exc}")
        return 2
    print("Usage: python -m copilot.cli staff {tickets|show-ticket|reply-ticket|set-status|approve-refund|reject-refund} ...")
    return 2


def main(
    argv: Sequence[str] | None = None,
    log_path: str | Path | None = None,
    model: Any | None = None,
    store: Any | None = None,
    input_fn: InputFn | None = None,
    output_fn: OutputFn | None = None,
) -> int:
    """Dispatch terminal commands. Returns a process exit code."""
    raw_args = list(sys.argv[1:] if argv is None else argv)
    db_path, args = _db_path_from_args(raw_args)
    os.environ.setdefault("DB_PATH", db_path)
    selected_log_path = Path(log_path) if log_path is not None else Path(DEFAULT_LOG_PATH)

    if not args:
        print("Usage: python -m copilot.cli {chat|logs|rebuild-index|triage|staff}")
        return 2

    command = args[0]
    if command == "logs":
        return _logs_command(args[1:], selected_log_path)
    if command == "chat":
        return _chat_command(selected_log_path, model, store, input_fn, output_fn)
    if command == "rebuild-index":
        return _rebuild_index_command()
    if command == "triage":
        if len(args) < 2:
            print('Usage: python -m copilot.cli triage "message"')
            return 2
        message = args[1]
        from .triage import triage_message

        try:
            result = triage_message(message, model)
        except Exception as exc:
            print(f"Error: {exc}")
            return 2
        payload = result.model_dump() if hasattr(result, "model_dump") else dict(result)
        print(json.dumps(payload, ensure_ascii=False))
        return 0
    if command == "staff":
        return _staff_command(args[1:], db_path)

    print(f"Unknown command: {command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
