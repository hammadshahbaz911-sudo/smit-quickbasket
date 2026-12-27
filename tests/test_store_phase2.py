"""Phase 2 store persistence tests (X3, R13)."""

from __future__ import annotations

from copilot.store import Store


def test_X3_store_db_path_persists_refunds_and_blocks_duplicate(tmp_path) -> None:
    db = tmp_path / "qb.db"
    store = Store(db_path=db)

    first = store.issue_refund("QB-1015", "G-202", "damaged")
    assert first["ok"] is True

    reloaded = Store(db_path=db)
    again = reloaded.issue_refund("QB-1015", "G-202", "damaged")
    assert again["ok"] is False
    assert "already been refunded" in again["error"].lower()
    assert len(reloaded.list_refunds()) == 1
    assert reloaded.list_refunds()[0]["refund_id"] == first["refund_id"]


def test_X3_store_db_path_persists_tickets(tmp_path) -> None:
    db = tmp_path / "qb.db"
    store = Store(db_path=db)
    created = store.create_ticket("Need help", "other", "normal", order_id="QB-1001")
    assert created["ok"] is True

    reloaded = Store(db_path=db)
    tickets = reloaded.list_tickets()
    assert len(tickets) == 1
    assert tickets[0]["ticket_id"] == created["ticket_id"]
    assert tickets[0]["summary"] == "Need help"


def test_store_without_db_path_stays_in_memory() -> None:
    store = Store()
    created = store.create_ticket("Help", "other", "normal")
    assert created["ok"] is True
    fresh = Store()
    assert fresh.list_tickets() == []
