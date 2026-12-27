"""Feature 6/5 ticket desk: SQLite tickets, handover detection, refund tickets."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .safety import mask_pii
from .store import Store

REASONS = {
    "not_found": "normal",
    "asked_for_human": "normal",
    "refund_review": "high",
    "safety": "urgent",
    "legal": "high",
    "chat_flagged": "high",
    "tool_error": "normal",
}

STATUSES = ["open", "in_progress", "waiting_on_customer", "resolved", "closed"]
MOVES = {
    "open": {"in_progress", "waiting_on_customer", "resolved"},
    "in_progress": {"waiting_on_customer", "resolved"},
    "waiting_on_customer": {"in_progress", "resolved"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
}
PRIORITY_RANK = {"low": 0, "normal": 1, "high": 2, "urgent": 3}

_ASK_HUMAN_PHRASES = [
    "human",
    "real person",
    "talk to someone",
    "talk to a person",
    "customer care",
    "manager",
    "agent se baat",
    "insaan se baat",
    "kisi se baat",
    "banday se baat",
]
_SAFETY_WORDS = ["shock", "spark", "smoke", "burning", "fire", "injury"]
_LEGAL_WORDS = [
    "lawyer",
    "legal",
    "police",
    "consumer court",
    "court",
    "complaint department",
    "tv",
    "media",
]


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _normalize_space(text: str) -> str:
    return " ".join(str(text or "").casefold().split())


def detect_handover(text: str) -> str | None:
    """Return safety/legal/asked_for_human or None (T4/T5)."""
    normalized = _normalize_space(text)
    if not normalized:
        return None
    for word in _SAFETY_WORDS:
        if word in normalized:
            return "safety"
    for word in _LEGAL_WORDS:
        if word in normalized:
            return "legal"
    for phrase in _ASK_HUMAN_PHRASES:
        if " ".join(phrase.casefold().split()) in normalized:
            return "asked_for_human"
    return None


class TicketDesk:
    """SQLite-backed ticket desk (T1-T3, T7, T10-T11)."""

    def __init__(self, db_path: str | Path = ":memory:", triage_model: Any | None = None) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self.triage_model = triage_model
        self._init_db()

    def _init_db(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    order_id TEXT,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    chat_summary TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    staff_reply TEXT,
                    internal_note TEXT,
                    sku TEXT,
                    amount INTEGER,
                    refund_reason TEXT
                )
                """
            )
            self._conn.commit()

    def _next_ticket_id(self) -> str:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM tickets").fetchone()
        n = int(row["n"]) + 1
        return f"T-{n:04d}"

    def _get_row(self, ticket_id: str) -> sqlite3.Row | None:
        return self._conn.execute(
            "SELECT * FROM tickets WHERE ticket_id = ?",
            (ticket_id,),
        ).fetchone()

    def _row_to_ticket(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "ticket_id": row["ticket_id"],
            "customer_id": row["customer_id"],
            "order_id": row["order_id"],
            "category": row["category"],
            "priority": row["priority"],
            "status": row["status"],
            "reason": row["reason"],
            "summary": row["summary"],
            "chat_summary": row["chat_summary"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "staff_reply": row["staff_reply"],
            "internal_note": row["internal_note"],
            "sku": row["sku"],
            "amount": row["amount"],
            "refund_reason": row["refund_reason"],
        }

    def _triage(self, message: str, reason: str) -> dict[str, Any]:
        # T6: triage every new ticket. Use injected model when provided; otherwise
        # fall back to deterministic rule-based triage (R20-R23) to stay offline-safe.
        try:
            from .triage import TicketTriage, apply_priority_rules, triage_message

            if self.triage_model is not None:
                triaged = triage_message(message, self.triage_model)
            else:
                triaged = apply_priority_rules(
                    TicketTriage(
                        category="refund" if reason in {"refund_review"} else "other",
                        priority=REASONS.get(reason, "normal"),
                        language="en",
                        order_id=None,
                        summary=str(message or "Customer needs help").strip()[:200] or "Customer needs help",
                        needs_human=True,
                    ),
                    message,
                )
            if hasattr(triaged, "model_dump"):
                return triaged.model_dump()
            if isinstance(triaged, dict):
                return triaged
        except Exception:
            pass
        return {
            "category": "other",
            "priority": REASONS.get(reason, "normal"),
            "language": "en",
            "order_id": None,
            "summary": str(message or "Customer needs help").strip()[:200] or "Customer needs help",
            "needs_human": True,
        }

    def create(
        self,
        customer_id: str,
        reason: str,
        summary: str,
        category: str = "other",
        priority: str | None = None,
        order_id: str | None = None,
        chat_summary: str = "",
        refund: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        reason = str(reason or "other")
        if reason not in REASONS:
            return {"ok": False, "error": f"Unknown reason: {reason}"}
        clean_summary = " ".join(str(summary or "").split()).strip()[:200] or "Customer needs help"
        triaged = self._triage(clean_summary, reason)
        reason_priority = REASONS.get(reason, "normal")
        given_priority = str(priority) if priority else reason_priority
        triage_priority = str(triaged.get("priority") or reason_priority)
        # T4/T6: keep highest of reason/default/given/triage.
        final_priority = reason_priority
        for candidate in (given_priority, triage_priority):
            if PRIORITY_RANK.get(candidate, 0) > PRIORITY_RANK.get(final_priority, 0):
                final_priority = candidate
        triage_category = str(triaged.get("category") or "other")
        if category and category != "other":
            final_category = str(category)
        else:
            final_category = triage_category or "other"
        final_order_id = order_id or triaged.get("order_id")
        if isinstance(final_order_id, str):
            final_order_id = final_order_id.strip() or None
        safe_chat = mask_pii(str(chat_summary or clean_summary))[:500]

        with self._lock:
            # T7: one open ticket per order, or per reason when no order.
            if final_order_id:
                row = self._conn.execute(
                    """
                    SELECT ticket_id, status FROM tickets
                    WHERE customer_id = ? AND order_id = ? AND status != 'closed'
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (customer_id, final_order_id),
                ).fetchone()
            else:
                row = self._conn.execute(
                    """
                    SELECT ticket_id, status FROM tickets
                    WHERE customer_id = ? AND order_id IS NULL AND reason = ? AND status != 'closed'
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (customer_id, reason),
                ).fetchone()
            if row:
                ticket_id = str(row["ticket_id"])
                existing = self._get_row(ticket_id)
                note = mask_pii(clean_summary)[:500]
                old = (existing["internal_note"] if existing else "") or ""
                combined = f"{old}\nCustomer asked again: {note}".strip() if old else f"Customer asked again: {note}"
                self._conn.execute(
                    "UPDATE tickets SET internal_note = ?, updated_at = ? WHERE ticket_id = ?",
                    (combined[:2000], _now_iso(), ticket_id),
                )
                self._conn.commit()
                return {"ok": True, "ticket_id": ticket_id, "status": str(row["status"]), "existing": True}

            ticket_id = self._next_ticket_id()
            now = _now_iso()
            sku = None
            amount = None
            refund_reason = None
            if isinstance(refund, dict):
                sku = refund.get("sku")
                amount = refund.get("amount")
                refund_reason = refund.get("refund_reason")
            self._conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, customer_id, order_id, category, priority, status, reason,
                    summary, chat_summary, created_at, updated_at, staff_reply, internal_note,
                    sku, amount, refund_reason
                ) VALUES (?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)
                """,
                (
                    ticket_id,
                    customer_id,
                    final_order_id,
                    final_category,
                    final_priority,
                    reason,
                    clean_summary[:200],
                    safe_chat,
                    now,
                    now,
                    sku,
                    amount,
                    refund_reason,
                ),
            )
            self._conn.commit()
            return {"ok": True, "ticket_id": ticket_id, "status": "open", "existing": False}

    def get(self, ticket_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._get_row(ticket_id)
            return self._row_to_ticket(row) if row else None

    def for_customer(self, customer_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT ticket_id, status, summary, order_id, staff_reply
                FROM tickets WHERE customer_id = ? ORDER BY created_at DESC
                """,
                (customer_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def open_tickets(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tickets WHERE status NOT IN ('resolved', 'closed')"
            ).fetchall()
            items = [self._row_to_ticket(row) for row in rows]
        items.sort(key=lambda t: (-PRIORITY_RANK.get(str(t["priority"]), 0), str(t["created_at"])))
        return items

    def set_status(self, ticket_id: str, status: str) -> dict[str, Any]:
        with self._lock:
            row = self._get_row(ticket_id)
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            current = str(row["status"])
            if status == current:
                return {"ok": True}
            if status not in MOVES.get(current, set()):
                return {"ok": False, "error": f"Cannot move ticket from {current} to {status}."}
            self._conn.execute(
                "UPDATE tickets SET status = ?, updated_at = ? WHERE ticket_id = ?",
                (status, _now_iso(), ticket_id),
            )
            self._conn.commit()
            return {"ok": True}

    def reply(self, ticket_id: str, text: str) -> dict[str, Any]:
        with self._lock:
            row = self._get_row(ticket_id)
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            self._conn.execute(
                """
                UPDATE tickets SET staff_reply = ?, status = 'waiting_on_customer', updated_at = ?
                WHERE ticket_id = ?
                """,
                (str(text), _now_iso(), ticket_id),
            )
            self._conn.commit()
            return {"ok": True}

    def add_note(self, ticket_id: str, text: str) -> dict[str, Any]:
        with self._lock:
            row = self._get_row(ticket_id)
            if row is None:
                return {"ok": False, "error": "Ticket not found."}
            existing = row["internal_note"] or ""
            note = mask_pii(str(text).strip())[:500]
            combined = f"{existing}\n{note}".strip() if existing else note
            self._conn.execute(
                "UPDATE tickets SET internal_note = ?, updated_at = ? WHERE ticket_id = ?",
                (combined[:2000], _now_iso(), ticket_id),
            )
            self._conn.commit()
            return {"ok": True}


def approve_refund_ticket(desk: TicketDesk, store: Store, ticket_id: str) -> dict[str, Any]:
    ticket = desk.get(ticket_id)
    if not ticket:
        return {"ok": False, "error": "Ticket not found."}
    if ticket.get("reason") != "refund_review":
        return {"ok": False, "error": "Ticket is not a refund review ticket."}
    order_id = str(ticket.get("order_id") or "")
    sku = str(ticket.get("sku") or "")
    reason = str(ticket.get("refund_reason") or "damaged")
    result = store.issue_refund(order_id, sku, reason)
    if result.get("ok"):
        desk.add_note(ticket_id, f"Refund approved: {result.get('refund_id')} Rs {result.get('amount')}")
        desk.set_status(ticket_id, "resolved")
        return {"ok": True, "refund_id": result.get("refund_id"), "amount": result.get("amount")}
    desk.add_note(ticket_id, f"Refund approval failed: {result.get('error')}")
    return {"ok": False, "error": result.get("error", "Refund could not be approved.")}


def reject_refund_ticket(desk: TicketDesk, ticket_id: str, reason: str) -> dict[str, Any]:
    ticket = desk.get(ticket_id)
    if not ticket:
        return {"ok": False, "error": "Ticket not found."}
    desk.reply(ticket_id, f"Refund request rejected: {reason}")
    desk.set_status(ticket_id, "resolved")
    return {"ok": True}
