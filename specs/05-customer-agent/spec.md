# Spec: Feature 5 — Customer agent and backend (A1-A12)

- Feature: 5 (Phase 2)
- Status: Draft
- Depends on: Feature 4 (help search) and Phase 2 setup
- Rules: A1–A12, X1–X5, G13–G18 boundaries as noted

> A spec says WHAT and WHY.

## 1. Goal
Let verified customers chat with a QuickBasket assistant on the website: answer help questions from the help center, look up only their own orders, request eligible refunds/tickets, and hand over to staff when needed. Provide a backend API that enforces session identity and safe limits.

## 2. User stories
- As a customer, I want to log in with my customer ID and last 4 phone digits, so only I can access my account.
- As a customer, I want help answers from the official help center with source names, so I can trust them.
- As a customer, I want to see my own orders/tickets and ask for refunds, so I can solve common issues.
- As QuickBasket, I want the customer ID to come only from the session and all tool facts from real data, so no customer data leaks and no guesses.

## 3. Rules
- **A1:** Login uses customer ID + last 4 phone digits. Wrong ID and wrong digits return the same message.
- **A2:** Login gives an unguessable session token. Every other request needs it.
- **A3:** Customer ID comes only from the session, never from message/AI/tool input.
- **A4:** Assistant has exactly 8 tools: `search_help`, `get_my_orders`, `get_order`, `find_products`, `check_refund`, `request_refund`, `create_ticket`, `check_my_tickets`.
- **A5:** Instructions: help answers only from `search_help` results and name source ("From: ..."); if not found say so and offer ticket, never guess; order facts from tools; reply in customer's language (English/Urdu/Roman Urdu); QuickBasket only; never talk about other customers.
- **A6:** Remembers messages in same chat. Different chats share nothing. One customer cannot continue another customer's chat even with same chat ID.
- **A7:** Another customer's order gives exactly same answer as a non-existent order.
- **A8:** Backend endpoints: health, login, logout, chat, tickets (exact names in tech contract).
- **A9:** Chat reply contains `reply`, `sources`, and `ticket` (`ticket_id`, `status`) if one was created.
- **A10:** Missing/bad token refused (401). Only configured frontend origin may call backend from browser (CORS).
- **A11:** Tool/help-center failure gives apology + offer of ticket; backend never crashes.
- **A12:** Logs follow Phase 1 format (L1-L8) plus `customer_id` in every customer line. Session tokens never logged.

## 4. Acceptance criteria
- **A1-a:** Given valid customer ID and correct last 4 digits, login succeeds with token/customer_id/name.
- **A1-b:** Given wrong ID or wrong digits, login fails with same 401 message.
- **A2-a:** Given a login token, protected endpoints accept it; logout makes it invalid.
- **A3-a:** Given authenticated customer C-101, tool calls use runtime context customer_id only (no customer_id input).
- **A4-a:** Agent exposes exactly the 8 named tools.
- **A5-a:** Given a help question, answer uses `search_help` result and includes source name; not-found result leads to no-guess answer and ticket offer.
- **A6-a:** Same customer/chat keeps memory; different chat_id or different customer has no shared memory.
- **A7-a:** `get_order` for another customer's order returns same "No order found with ID ..." as unknown order.
- **A8-a:** Endpoints exist: `GET /api/health`, `POST /api/login`, `POST /api/logout`, `POST /api/chat`, `GET /api/tickets`.
- **A9-a:** `/api/chat` returns `chat_id`, `reply`, `sources`, `ticket` (or null).
- **A10-a:** Missing/invalid token returns 401.
- **A11-a:** Tool/search exception returns safe apology/ticket-offer response, no 500 crash.
- **A12-a:** Logs include customer_id and never include session token.

## 5. Edge cases
- Login digits compared as last 4 digits of stored phone.
- Same chat_id used by different customers must not share state (thread key includes customer_id).
- `search_help` returns not-found/error: assistant must not guess.
- `detect_handover` runs before agent (T4 safety/legal/asked_for_human) and ticket is surfaced in response (T9).
- CORS: browser calls allowed only from `FRONTEND_ORIGIN`; backend-served page also works.

## 6. Not included
- Full staff desk commands and all ticket status workflows (Feature 6 details beyond needed contract).
- Web chat UI (Feature 7).
- New guardrails G15/G16/G17 enforcement details beyond what is natural (Feature 8), except where contract requires.

## 7. Change log
- v1 (2026-12-23): initial Feature 5 spec from A1-A12.
