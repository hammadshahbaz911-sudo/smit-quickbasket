"""Feature 6 ticket desk tests (T1-T12)."""

from __future__ import annotations

import json

from copilot.cli import main
from copilot.store import Store
from copilot.tickets import (
    MOVES,
    REASONS,
    STATUSES,
    TicketDesk,
    approve_refund_ticket,
    detect_handover,
    reject_refund_ticket,
)


def test_T1_tickets_persist_in_sqlite(tmp_path) -> None:
    db = tmp_path / "tickets.db"
    desk = TicketDesk(db_path=db)
    created = desk.create("C-101", "asked_for_human", "Need human help", order_id="QB-1001")
    assert created["ok"] is True

    reloaded = TicketDesk(db_path=db)
    ticket = reloaded.get(created["ticket_id"])
    assert ticket is not None
    assert ticket["ticket_id"] == created["ticket_id"]
    assert ticket["customer_id"] == "C-101"


def test_T2_ticket_has_required_fields() -> None:
    desk = TicketDesk(db_path=":memory:")
    created = desk.create(
        "C-101",
        "refund_review",
        "Refund review",
        category="refund",
        priority="high",
        order_id="QB-1001",
        chat_summary="My phone is 0300-1234567",
        refund={"sku": "P-010", "amount": 2800, "refund_reason": "damaged"},
    )
    ticket = desk.get(created["ticket_id"])
    assert ticket is not None
    for key in [
        "ticket_id", "customer_id", "order_id", "category", "priority", "status", "reason",
        "summary", "chat_summary", "created_at", "updated_at", "staff_reply", "internal_note",
        "sku", "amount", "refund_reason",
    ]:
        assert key in ticket
    assert ticket["ticket_id"].startswith("T-")
    assert ticket["status"] == "open"
    assert "[PHONE]" in ticket["chat_summary"]
    assert "0300-1234567" not in ticket["chat_summary"]


def test_T3_status_moves_enforced() -> None:
    assert STATUSES == ["open", "in_progress", "waiting_on_customer", "resolved", "closed"]
    assert MOVES["open"] == {"in_progress", "waiting_on_customer", "resolved"}
    assert MOVES["closed"] == set()
    desk = TicketDesk(db_path=":memory:")
    created = desk.create("C-101", "asked_for_human", "Need help")
    bad = desk.set_status(created["ticket_id"], "closed")
    assert bad["ok"] is False
    ok = desk.set_status(created["ticket_id"], "in_progress")
    assert ok["ok"] is True


def test_T4_reason_priorities_and_handover_reasons() -> None:
    assert REASONS["safety"] == "urgent"
    assert REASONS["legal"] == "high"
    assert REASONS["asked_for_human"] == "normal"
    assert REASONS["refund_review"] == "high"
    assert REASONS["chat_flagged"] == "high"


def test_T5_detect_handover_order_and_phrases() -> None:
    assert detect_handover("this is sparking and maybe legal") == "safety"
    assert detect_handover("I will call my lawyer") == "legal"
    assert detect_handover("please connect me to a real person") == "asked_for_human"
    assert detect_handover("agent se baat karni hai") == "asked_for_human"
    assert detect_handover("where is my order") is None


def test_T6_ticket_creation_uses_triage_priority_when_higher() -> None:
    class FakeTriageModel:
        def with_structured_output(self, schema):
            class _R:
                def invoke(self, messages):
                    from copilot.triage import TicketTriage

                    return TicketTriage(
                        category="complaint",
                        priority="urgent",
                        language="english",
                        order_id="QB-1001",
                        summary="Dangerous issue",
                        needs_human=True,
                    )

            return _R()

    desk = TicketDesk(db_path=":memory:", triage_model=FakeTriageModel())
    created = desk.create("C-101", "asked_for_human", "Need help", order_id="QB-1001")
    ticket = desk.get(created["ticket_id"])
    assert ticket["priority"] == "urgent"  # reason gives normal, triage gives urgent
    assert ticket["category"] == "complaint"


def test_T7_duplicate_open_ticket_adds_note_and_returns_existing() -> None:
    desk = TicketDesk(db_path=":memory:")
    first = desk.create("C-101", "asked_for_human", "Need help", order_id="QB-1001")
    second = desk.create("C-101", "asked_for_human", "Need help again", order_id="QB-1001")
    assert first["ticket_id"] == second["ticket_id"]
    assert second["existing"] is True
    ticket = desk.get(first["ticket_id"])
    assert ticket is not None
    assert "asked again" in (ticket["internal_note"] or "").lower()


def test_T8_approve_refund_ticket_rechecks_rules_and_blocks_ineligible(tmp_path) -> None:
    desk = TicketDesk(db_path=":memory:")
    store = Store(db_path=tmp_path / "store.db")
    # create refund review ticket for delivered grocery (eligible >1000)
    created = desk.create(
        "C-115",
        "refund_review",
        "Refund review QB-1015 cooking oil",
        category="refund",
        priority="high",
        order_id="QB-1015",
        refund={"sku": "G-202", "amount": 5800, "refund_reason": "damaged"},
    )
    approved = approve_refund_ticket(desk, store, created["ticket_id"])
    assert approved["ok"] is True
    assert approved["amount"] == 5800
    # approving again should fail because refund already issued (R13)
    created2 = desk.create(
        "C-115",
        "refund_review",
        "Refund review QB-1015 cooking oil again",
        category="refund",
        priority="high",
        order_id="QB-1015",
        refund={"sku": "G-202", "amount": 5800, "refund_reason": "damaged"},
    )
    # may return existing ticket; use its id
    denied = approve_refund_ticket(desk, store, created2["ticket_id"])
    assert denied["ok"] is False


def test_T8_reject_refund_ticket() -> None:
    desk = TicketDesk(db_path=":memory:")
    created = desk.create(
        "C-115",
        "refund_review",
        "Refund review",
        category="refund",
        priority="high",
        order_id="QB-1015",
        refund={"sku": "G-202", "amount": 5800, "refund_reason": "damaged"},
    )
    result = reject_refund_ticket(desk, created["ticket_id"], "Not eligible after review")
    assert result["ok"] is True
    ticket = desk.get(created["ticket_id"])
    assert ticket["status"] in {"waiting_on_customer", "resolved", "closed"}
    assert "Not eligible" in (ticket["staff_reply"] or "")


def test_T10_for_customer_hides_internal_fields() -> None:
    desk = TicketDesk(db_path=":memory:")
    desk.create("C-101", "asked_for_human", "Need help", order_id="QB-1001")
    rows = desk.for_customer("C-101")
    assert rows
    assert set(rows[0].keys()) == {"ticket_id", "status", "summary", "order_id", "staff_reply"}
    assert "internal_note" not in rows[0]
    assert "chat_summary" not in rows[0]


def test_T11_open_tickets_sorted_urgent_then_oldest() -> None:
    desk = TicketDesk(db_path=":memory:")
    desk.create("C-101", "asked_for_human", "normal old", priority="normal")
    desk.create("C-102", "safety", "urgent one", priority="urgent")
    desk.create("C-103", "legal", "high one", priority="high")
    rows = desk.open_tickets()
    assert [r["priority"] for r in rows[:3]] == ["urgent", "high", "normal"]


def test_T11_cli_staff_ticket_commands(tmp_path, capsys) -> None:
    db = tmp_path / "tickets.db"
    store_db = tmp_path / "store.db"
    # create via desk directly
    desk = TicketDesk(db_path=db)
    created = desk.create("C-101", "asked_for_human", "Need help", order_id="QB-1001")
    tid = created["ticket_id"]

    code = main(["--db-path", str(db), "staff", "tickets"])
    out = capsys.readouterr().out
    assert code == 0
    assert tid in out

    code = main(["--db-path", str(db), "staff", "show-ticket", tid])
    out = capsys.readouterr().out
    assert code == 0
    payload = json.loads(out)
    assert payload["ticket_id"] == tid

    code = main(["--db-path", str(db), "staff", "reply-ticket", tid, "We are checking"])
    out = capsys.readouterr().out
    assert code == 0
    assert json.loads(out)["ok"] is True

    code = main(["--db-path", str(db), "staff", "set-status", tid, "resolved"])
    out = capsys.readouterr().out
    assert code == 0
    assert json.loads(out)["ok"] is True
