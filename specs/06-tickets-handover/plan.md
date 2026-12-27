# Plan: Feature 6 — Tickets, handover and staff desk

## Order
1. Spec/plan/tasks.
2. Tests first: `tests/test_tickets.py` (T1-T8,T10-T12), extend API/agent tests where needed for T9/T13.
3. Implement/finish `copilot/tickets.py` contract (full fields, open_tickets sorting, status transitions, approve/reject refund ticket).
4. Add staff CLI commands in `copilot/cli.py` (tickets/show/reply-ticket/set-status/approve-refund/reject-refund).
5. Ensure customer agent/API emit/use ticket handover (T4/T8/T9/T12/T13).
6. Run targeted tests then full pytest.

## Contract notes
- `TicketDesk` uses SQLite file path (`:memory:` for tests).
- `detect_handover` priority: safety > legal > asked_for_human.
- `create()` masks chat summary PII and caps summary/chat_summary lengths.
- Duplicate-open-ticket rule (T7): same customer+order when order present, else same customer+reason when no order; only non-closed tickets count as open.
- `approve_refund_ticket(desk, store, ticket_id)` rechecks rules via `store.issue_refund` (which checks R7-R13/R14 conditions) and only on refund_review tickets.
- `reject_refund_ticket(desk, ticket_id, reason)` records staff reply/reason and resolves ticket.
- CLI prints JSON/plain lines; no secrets.

## Verification
- New ticket tests >=12 and named by rule.
- Full `python -m pytest -q` passes.
