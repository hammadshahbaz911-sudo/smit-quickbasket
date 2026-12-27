"""Static contract checks for Feature 7 customer web chat (W1-W8)."""

from __future__ import annotations

from pathlib import Path


def _web_text() -> str:
    web = Path("web")
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in (web / "index.html", web / "app.js", web / "styles.css")
    )


def test_W1_W8_web_chat_uses_backend_contract_and_local_storage() -> None:
    text = _web_text()

    assert "/api/login" in text
    assert "/api/logout" in text
    assert "/api/chat" in text
    assert "/api/tickets" in text
    assert "Authorization" in text and "Bearer" in text
    assert "qb_token" in text
    assert "qb_chat_id" in text
    assert "sources" in text
    assert "ticket-badge" in text
    assert "typing" in text
    assert "GOOGLE_API_KEY" not in text
    assert "PINECONE_API_KEY" not in text
    assert "REQUESTY_API_KEY" not in text


def test_W6_expired_ticket_session_is_cleared() -> None:
    app_js = Path("web/app.js").read_text(encoding="utf-8")
    load_tickets = app_js.split("async function loadTickets()", 1)[1].split(
        "els.loginForm.addEventListener",
        1,
    )[0]

    assert "err.status === 401" in load_tickets
    assert "clearSession()" in load_tickets
    assert "showLoggedIn()" in load_tickets
