"""Small FastAPI web UI for the QuickBasket copilot (bonus)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langgraph.types import Command
from pydantic import BaseModel, Field

from .agent import build_agent
from .config import get_model
from .logs import log_event
from .store import Store

DEFAULT_LOG_PATH = "logs/copilot.jsonl"
STATIC_DIR = Path(__file__).resolve().parent / "web_static"


class ChatRequest(BaseModel):
    message: str = Field(default="")
    session_id: str | None = None


class ApprovalRequest(BaseModel):
    session_id: str
    decision: str
    reason: str = ""


class NewChatRequest(BaseModel):
    session_id: str | None = None


@dataclass
class SessionState:
    thread_id: str = field(default_factory=lambda: str(uuid4()))


def _content_text(content: Any) -> str:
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


def _new_session() -> SessionState:
    return SessionState()


def _serialize_tool_steps(messages: list[Any]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    for message in messages:
        for call in getattr(message, "tool_calls", None) or []:
            call_id = str(call.get("id") or f"{call.get('name')}:{json.dumps(call.get('args', {}), sort_keys=True, ensure_ascii=False)}")
            if call_id in seen:
                continue
            seen.add(call_id)
            steps.append({"name": str(call.get("name", "tool")), "args": call.get("args", {}) or {}})
    return steps


def _final_reply(messages: list[Any]) -> str:
    for message in reversed(messages):
        if getattr(message, "type", None) == "ai":
            text = _content_text(getattr(message, "content", ""))
            if text:
                return text
    return "Sorry, I need to stop here for safety. Please try a simpler request or contact support."


def _approval_payload(result: dict[str, Any]) -> dict[str, Any] | None:
    interrupts = result.get("__interrupt__") or []
    if not interrupts:
        return None
    interrupt_obj = interrupts[0]
    value = getattr(interrupt_obj, "value", interrupt_obj)
    value = value if isinstance(value, dict) else {}
    action_requests = value.get("action_requests") or [{}]
    action = action_requests[0] if action_requests else {}
    return {
        "tool": str(action.get("name", "issue_refund")),
        "args": action.get("args", {}) or {},
        "description": str(action.get("description", "Staff approval required.")),
    }


def create_app(
    model: Any | None = None,
    store: Store | None = None,
    log_path: str | Path = DEFAULT_LOG_PATH,
) -> FastAPI:
    """Create the web app. Model/store can be injected for tests."""
    active_store = store if store is not None else Store()

    app = FastAPI(title="QuickBasket Support Copilot", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.store = active_store
    app.state.log_path = Path(log_path)
    app.state.sessions: dict[str, SessionState] = {}
    app.state.agent = None
    app.state.model = model

    def get_agent() -> Any:
        if app.state.agent is None:
            active_model = app.state.model if app.state.model is not None else get_model()
            app.state.agent = build_agent(active_model, app.state.store, log_path=app.state.log_path)
        return app.state.agent



    def get_session(session_id: str | None) -> tuple[str, SessionState]:
        if session_id and session_id in app.state.sessions:
            return session_id, app.state.sessions[session_id]
        new_id = str(uuid4())
        session = _new_session()
        app.state.sessions[new_id] = session
        return new_id, session

    def invoke_and_format(session_id: str, session: SessionState, payload: Any) -> dict[str, Any]:
        agent_obj = get_agent()
        config = {"configurable": {"thread_id": session.thread_id}}
        try:
            snapshot = agent_obj.get_state(config)
            start_index = len(((snapshot.values or {}).get("messages", []) if snapshot else []))
        except Exception:
            start_index = 0

        result = agent_obj.invoke(payload, config=config)
        messages = result.get("messages", []) if isinstance(result, dict) else []
        new_messages = messages[start_index:] if start_index <= len(messages) else messages
        pending = _approval_payload(result if isinstance(result, dict) else {})
        reply = "" if pending else _final_reply(new_messages or messages)
        return {
            "session_id": session_id,
            "reply": reply,
            "tool_steps": _serialize_tool_steps(new_messages),
            "pending_approval": pending,
        }

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/new")
    def new_chat(req: NewChatRequest) -> dict[str, str]:
        session_id = str(uuid4())
        app.state.sessions[session_id] = _new_session()
        return {"session_id": session_id}

    @app.post("/api/chat")
    def chat(req: ChatRequest) -> dict[str, Any]:
        message = (req.message or "").strip()
        if not message:
            raise HTTPException(status_code=400, detail="Message is required.")
        session_id, session = get_session(req.session_id)
        try:
            return invoke_and_format(
                session_id,
                session,
                {"messages": [{"role": "user", "content": message}]},
            )
        except Exception as exc:
            log_event(
                app.state.log_path,
                "error",
                level="ERROR",
                thread_id=session.thread_id,
                where="web_chat",
                error=str(exc),
            )
            return {
                "session_id": session_id,
                "reply": "Sorry, something went wrong. Please try again.",
                "tool_steps": [],
                "pending_approval": None,
            }

    @app.post("/api/approval")
    def approval(req: ApprovalRequest) -> dict[str, Any]:
        session_id, session = get_session(req.session_id)
        decision = (req.decision or "").strip().lower()
        if decision not in {"approve", "reject"}:
            raise HTTPException(status_code=400, detail="Decision must be approve or reject.")
        reason = (req.reason or "").strip() or ("Approved by staff" if decision == "approve" else "Rejected by staff")
        payload = (
            {"decisions": [{"type": "approve"}]}
            if decision == "approve"
            else {"decisions": [{"type": "reject", "message": reason}]}
        )
        log_event(
            app.state.log_path,
            "approval",
            level="INFO",
            thread_id=session.thread_id,
            tool="issue_refund",
            decision=decision,
            reason=reason,
        )
        try:
            return invoke_and_format(session_id, session, Command(resume=payload))
        except Exception as exc:
            log_event(
                app.state.log_path,
                "error",
                level="ERROR",
                thread_id=session.thread_id,
                where="web_approval",
                error=str(exc),
            )
            return {
                "session_id": session_id,
                "reply": "Sorry, something went wrong. Please try again.",
                "tool_steps": [],
                "pending_approval": None,
            }

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    return app


app = create_app()
