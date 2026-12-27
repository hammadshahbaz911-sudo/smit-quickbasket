"""FastAPI backend for Phase 2 customer assistant (A8-A12)."""

from __future__ import annotations

import os
import secrets
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .customer_agent import build_customer_agent, chat_once, check_login, load_customers
from .knowledge import HelpSearch
from .logs import log_event
from .store import Store
from .tickets import TicketDesk, detect_handover

class LoginRequest(BaseModel):
    customer_id: str
    last4: str


class ChatRequest(BaseModel):
    chat_id: str
    message: str


def _now() -> float:
    return time.time()


def _prune(times: list[float], window_seconds: int) -> list[float]:
    cutoff = _now() - window_seconds
    return [t for t in times if t >= cutoff]


def create_app(
    model: Any = None,
    store: Store | None = None,
    desk: TicketDesk | None = None,
    search: Any = None,
    customers: dict[str, dict[str, Any]] | None = None,
    log_path: str | Path | None = None,
    frontend_origin: str | None = None,
    max_messages: int | None = None,
) -> FastAPI:
    """Create FastAPI app; defaults come from settings when args are None.

    The store, ticket desk, model, embeddings, vector client and agent are
    created lazily on first use. That keeps /api/health and /api/login working
    even when optional AI settings are missing, and turns configuration errors
    into clear 503 responses instead of crashing the whole function.
    """
    app = FastAPI(title="QuickBasket Customer Assistant")
    app.state.log_path = (
        str(log_path) if log_path is not None else os.getenv("LOG_PATH", "logs/copilot.jsonl")
    )
    app.state.db_path = os.getenv("DB_PATH", "db/quickbasket.db")
    app.state.store = store
    app.state.desk = desk
    app.state.customers = customers
    app.state.search = search
    app.state.model = model
    app.state.agent = None
    app.state.sessions: dict[str, dict[str, Any]] = {}
    app.state.login_failures: dict[str, list[float]] = {}
    app.state.chat_counts: dict[str, list[float]] = {}
    app.state.max_messages = int(os.getenv("MAX_MESSAGES_PER_10_MIN", "20")) if max_messages is None else int(max_messages)
    origin = frontend_origin or os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin] if origin else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _safe_log(event: str, level: str = "INFO", **fields: Any) -> None:
        try:
            log_event(app.state.log_path, event, level=level, **fields)
        except Exception:
            pass

    def _get_customers() -> dict[str, dict[str, Any]]:
        if app.state.customers is None:
            app.state.customers = load_customers()
        return app.state.customers

    def _get_model() -> Any:
        if app.state.model is None:
            from .config import get_model

            app.state.model = get_model()
        return app.state.model

    def _get_store() -> Store:
        if app.state.store is None:
            app.state.store = Store(db_path=app.state.db_path)
        return app.state.store

    def _get_desk() -> TicketDesk:
        if app.state.desk is None:
            triage_model = app.state.model
            if triage_model is None:
                try:
                    triage_model = _get_model()
                except Exception:
                    # Ticket triage has a deterministic rule-based fallback.
                    triage_model = None
            app.state.desk = TicketDesk(db_path=app.state.db_path, triage_model=triage_model)
        return app.state.desk

    def _get_search() -> Any:
        if app.state.search is None:
            from .config import get_embeddings, get_vector_client

            app.state.search = HelpSearch(
                get_vector_client(),
                get_embeddings(),
                collection=os.getenv("PINECONE_INDEX", "quickbasket-help"),
                min_score=float(os.getenv("MIN_SCORE", "0.6")),
            )
        return app.state.search

    def _get_agent() -> Any:
        if app.state.agent is None:
            app.state.agent = build_customer_agent(
                _get_model(),
                _get_store(),
                _get_desk(),
                _get_search(),
                _get_customers(),
                log_path=app.state.log_path,
            )
        return app.state.agent

    def _auth(authorization: str | None) -> dict[str, Any]:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status_code=401, detail="Missing or invalid token.")
        token = authorization.split(" ", 1)[1].strip()
        session = app.state.sessions.get(token)
        if not session:
            raise HTTPException(status_code=401, detail="Missing or invalid token.")
        return session

    @app.get("/api/health")
    def health(details: bool = False) -> dict[str, Any]:
        if not details:
            return {"status": "ok"}
        from .config import missing_settings

        missing = missing_settings()
        data_dir = Path("data")
        data_files = ("customers.json", "orders.json", "products.json", "policies.md")
        checks: dict[str, Any] = {
            "missing_env": missing,
            "data_dir": str(data_dir.resolve()),
            "data_files": {name: (data_dir / name).is_file() for name in data_files},
            "db_path": app.state.db_path,
            "log_path": app.state.log_path,
        }
        try:
            _get_customers()
            checks["customers_loaded"] = True
        except Exception as exc:
            checks["customers_loaded"] = False
            checks["customers_error"] = str(exc)
        return {"status": "ok", "checks": checks}

    @app.post("/api/login")
    def login(payload: LoginRequest) -> dict[str, str]:
        cid = str(payload.customer_id).strip()
        failures = _prune(app.state.login_failures.get(cid, []), 10 * 60)
        app.state.login_failures[cid] = failures
        if len(failures) >= 5:
            _safe_log("login", level="WARNING", customer_id=cid, ok=False, locked=True)
            raise HTTPException(status_code=429, detail="Too many login attempts. Try again in 10 minutes.")

        try:
            customers = _get_customers()
        except Exception as exc:
            _safe_log("error", level="ERROR", where="api_login_config", error=str(exc))
            raise HTTPException(status_code=503, detail=f"Server configuration error: {exc}") from exc

        ok = check_login(customers, cid, payload.last4)
        if not ok:
            failures.append(_now())
            app.state.login_failures[cid] = failures
            _safe_log("login", level="WARNING", customer_id=cid, ok=False)
            raise HTTPException(status_code=401, detail="Wrong customer ID or digits.")

        customer = customers[cid]
        token = secrets.token_urlsafe(32)
        app.state.sessions[token] = {"customer_id": cid, "name": customer.get("name", "")}
        app.state.login_failures[cid] = []
        _safe_log("login", level="INFO", customer_id=cid, ok=True)
        return {"token": token, "customer_id": cid, "name": str(customer.get("name", ""))}

    @app.post("/api/logout")
    def logout(authorization: str | None = Header(default=None)) -> dict[str, bool]:
        session = _auth(authorization)
        # remove token
        for token, value in list(app.state.sessions.items()):
            if value is session:
                del app.state.sessions[token]
                break
        return {"ok": True}

    @app.get("/api/tickets")
    def tickets(authorization: str | None = Header(default=None)) -> dict[str, Any]:
        session = _auth(authorization)
        try:
            desk = _get_desk()
            return {"tickets": desk.for_customer(session["customer_id"])}
        except Exception as exc:
            _safe_log("error", level="ERROR", customer_id=session.get("customer_id"), where="api_tickets", error=str(exc))
            raise HTTPException(status_code=503, detail=f"Ticket store unavailable: {exc}") from exc

    @app.post("/api/chat")
    def chat(payload: ChatRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
        session = _auth(authorization)
        cid = session["customer_id"]
        times = _prune(app.state.chat_counts.get(cid, []), 10 * 60)
        if len(times) >= app.state.max_messages:
            _safe_log("rate_limited", level="WARNING", customer_id=cid)
            raise HTTPException(status_code=429, detail="Too many messages. Please wait a few minutes and try again.")
        times.append(_now())
        app.state.chat_counts[cid] = times

        message = str(payload.message or "")
        handover_reason = detect_handover(message)
        handover_ticket = None
        handover_failed = False
        if handover_reason in {"safety", "legal", "asked_for_human"}:
            try:
                handover_ticket = _get_desk().create(
                    customer_id=cid,
                    reason=handover_reason,
                    summary=message[:200] or "Customer asked for help",
                    category="other",
                    priority=None,
                    order_id=None,
                    chat_summary=message[:500],
                )
                if handover_ticket.get("ok"):
                    _safe_log("escalated", level="INFO", customer_id=cid, reason=handover_reason, ticket_id=handover_ticket.get("ticket_id"))
                    _safe_log("ticket_created", level="INFO", customer_id=cid, ticket_id=handover_ticket.get("ticket_id"), reason=handover_reason, priority={"safety":"urgent","legal":"high","asked_for_human":"normal"}[handover_reason])
            except Exception as exc:
                handover_failed = True
                _safe_log("error", level="ERROR", customer_id=cid, where="api_handover", error=str(exc))

        try:
            agent = _get_agent()
        except Exception as exc:
            _safe_log("error", level="ERROR", customer_id=cid, where="api_chat_config", error=str(exc))
            raise HTTPException(
                status_code=503,
                detail=f"Assistant is not configured on this deployment: {exc}",
            ) from exc

        try:
            result = chat_once(agent, cid, payload.chat_id, message)
        except Exception as exc:
            _safe_log("error", level="ERROR", customer_id=cid, where="api_chat", error=str(exc))
            ticket_out = None
            try:
                desk = app.state.desk or _get_desk()
                ticket = desk.create(
                    customer_id=cid,
                    reason="tool_error",
                    summary="Chat tool error",
                    category="other",
                    priority="normal",
                    chat_summary=message[:500],
                )
                ticket_out = {"ticket_id": ticket["ticket_id"], "status": ticket["status"]} if ticket.get("ok") else None
                if ticket.get("ok") and not ticket.get("existing"):
                    _safe_log("ticket_created", level="INFO", customer_id=cid, ticket_id=ticket.get("ticket_id"), reason="tool_error", priority="normal")
                    _safe_log("escalated", level="INFO", customer_id=cid, reason="tool_error", ticket_id=ticket.get("ticket_id"))
            except Exception as ticket_exc:
                _safe_log("error", level="ERROR", customer_id=cid, where="api_tool_error_ticket", error=str(ticket_exc))
            reply = "Sorry, something went wrong on our side. I can connect you with our team."
            if ticket_out:
                reply += f" Ticket {ticket_out['ticket_id']} ({ticket_out['status']}). Our team replies within 24 hours."
            return {"chat_id": payload.chat_id, "reply": reply, "sources": [], "ticket": ticket_out}

        ticket = result.get("ticket")
        if handover_ticket and handover_ticket.get("ok"):
            ticket = {"ticket_id": handover_ticket["ticket_id"], "status": handover_ticket["status"]}
        reply = str(result.get("reply", ""))
        if handover_failed:
            reply = "Sorry, I could not create a support ticket right now. Please try again shortly."
        if ticket and ticket.get("ticket_id"):
            marker = f"Ticket {ticket['ticket_id']}"
            if marker not in reply:
                reply = reply.rstrip() + f"\n\nTicket {ticket['ticket_id']} ({ticket.get('status', 'open')}). Our team replies within 24 hours."
        return {"chat_id": payload.chat_id, "reply": reply, "sources": result.get("sources", []), "ticket": ticket}

    return app
