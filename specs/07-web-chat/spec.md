# Spec: Feature 7 — Customer web chat (W1-W8)

## Goal
Provide a simple browser chat UI for verified customers using only the Phase 2 backend API.

## Rules
- W1: Login screen asks for customer ID + last 4 phone digits; shows clear failure message.
- W2: Chat screen shows conversation, message box, Send button; while waiting disable Send and show typing indicator.
- W3: Show sources under each assistant answer.
- W4: When ticket created, show ticket number and status in chat.
- W5: "My tickets" view lists customer tickets with status and staff reply.
- W6: Logout clears session token from browser.
- W7: Keep session token and chat_id in localStorage so refresh keeps same chat.
- W8: Frontend uses only our backend API; no direct model/provider calls.

## Acceptance
- Login success stores token/customer/chat_id; failure shows backend/detail message.
- Chat sends Authorization Bearer token to `/api/chat` and renders reply/sources/ticket.
- Ticket panel loads `/api/tickets`.
- Logout clears localStorage session keys.
