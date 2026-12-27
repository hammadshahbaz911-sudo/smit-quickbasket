# Plan: Feature 5 — Customer agent and backend (A1-A12)

> HOW to implement. Contract names from TECH-REQUIREMENTS-PHASE-2.md.

## 1. Order of work
1. Add `specs/05-customer-agent/{spec,plan,tasks}.md`.
2. Write failing tests first (`tests/test_customer_agent.py`, `tests/test_api.py`) using `FakeChatModel`, `fake_embeddings()`, `memory_vector_store()`, `TicketDesk(":memory:")`, `Store()`, `TestClient`.
3. Implement `copilot/tickets.py` minimum contract needed by Feature 5 (`REASONS/STATUSES/MOVES/detect_handover/TicketDesk.create|get|for_customer|add_note`).
4. Implement `copilot/customer_agent.py` (load_customers, check_login, CustomerContext, 8 tools, build_customer_agent, chat_once).
5. Implement `copilot/api.py` (`create_app`, endpoints, session token store, login lockout/rate-limit hooks, handover-before-agent, safe errors).
6. Run targeted tests, then full `pytest -q`.

## 2. Contract mapping
- `load_customers(path="data/customers.json")` -> dict keyed by customer_id.
- `check_login(customers, customer_id, last4)` -> compare to last 4 digits of phone.
- `CustomerContext` dataclass with `customer_id`; tools use `runtime.context.customer_id` (A3/G14).
- `CUSTOMER_TOOL_NAMES` = the 8 A4 names.
- `build_customer_agent(model, store, desk, search, customers, checkpointer=None, log_path="logs/copilot.jsonl")` -> `create_agent` with `context_schema=CustomerContext`, tools, instructions (A5), middleware (G1-G7, G13 prompt-injection resistance via instructions, G17 tool limit for request_refund, model limit).
- `chat_once(agent, customer_id, chat_id, message)` -> invoke with thread_id `f"{customer_id}:{chat_id}"`, context `CustomerContext(customer_id)`, return `reply/sources/ticket` from this turn's tool outputs.
- `create_app(...)` builds defaults from settings when args None; endpoints A8/A9/A10/A11/A12.

## 3. Design decisions
- Sessions: in-memory dict token -> {customer_id,name,created_at}; token via `secrets.token_urlsafe(32)`. Logout deletes token.
- Login failure message is always `Wrong customer ID or digits.` (A1).
- Thread isolation: thread_id = `{customer_id}:{chat_id}` (A6). API also scopes chat IDs by customer session.
- `get_order`: if order exists but belongs to different customer, return same not-found string (A7). `check_refund`/refund lookup also treat other-customer as unknown.
- `create_ticket` tool auto-triages with existing `triage_message` when available; if triage fails keep reason defaults (X4/T6 fallback).
- `/api/chat` runs `detect_handover` before agent; if reason is safety/legal/asked_for_human, create/lookup ticket via desk then still get agent answer? Contract says "before the agent runs, detect_handover(message) decides if a ticket is needed..." and "If a ticket was created or found..." so create ticket before agent for those reasons and include in response; agent can still answer politely. Keep reply safe.
- Sources/ticket extracted from tool messages in the current turn only.
- Guardrails middleware reuses Phase 1 blocking/leak masking concepts; customer logs include `customer_id`.
- Rate limits G15/G16 implemented in API (in-memory per customer_id/IP window) with 429.

## 4. Verification
- New tests for A1-A12 pass (min 10).
- Full `python -m pytest -q` green.
- Manual smoke with TestClient/fake model.
