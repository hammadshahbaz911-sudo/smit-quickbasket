# Spec: Feature 6 — Tickets, handover and staff desk (T1-T13)

- Feature: 6 (Phase 2)
- Status: Draft
- Depends on: Feature 5 (customer agent/API), Store persistence (X3)

## 1. Goal
Persist customer support tickets in SQLite, hand over risky/human/refund-review cases safely, and give staff terminal commands to manage tickets and refund-review decisions.

## 2. Rules
- **T1:** Tickets/refunds saved in SQLite DB file from settings (`DB_PATH`); survive restart.
- **T2:** Ticket fields: ticket_id (`T-0001`), customer_id, order_id?, category, priority, status, reason, summary (1-200), chat_summary (masked, <=500), created_at, updated_at, staff_reply, internal_note; refund ticket also has sku, amount, refund_reason.
- **T3:** Statuses open/in_progress/waiting_on_customer/resolved/closed; moves only as specified.
- **T4:** Ticket created for not_found, asked_for_human, refund_review, safety, legal, chat_flagged, tool_error with mapped priorities.
- **T5:** asked_for_human phrase detection (case/space insensitive).
- **T6:** Every new ticket triaged (R19-R23); keep higher priority of reason and triage.
- **T7:** One open ticket per customer+order (or per customer+reason when no order); repeat adds note and returns existing ticket.
- **T8:** `request_refund` checks refund rules on own order: not eligible -> refused; eligible <=1000 -> auto-pay; eligible >1000 -> refund_review ticket, no payment.
- **T9:** When ticket created/found, reply includes ticket number, status, and "Our team replies within 24 hours."
- **T10:** Customers see only their own tickets (ticket_id,status,summary,order_id,staff_reply); never internal notes/other customers.
- **T11:** Staff terminal can list open tickets (urgent first, then oldest), show ticket, reply, set status, approve/reject refund ticket (re-check rules before paying).
- **T12:** Log events: ticket_created, ticket_updated, escalated, refund_paid, refund_ticket.
- **T13:** Customers cannot approve refunds or change ticket status.

## 3. Acceptance criteria
- T1/T2: created ticket persists in DB and reloads with full fields.
- T3: invalid status move returns ok:false.
- T4/T5: detect_handover returns safety/legal/asked_for_human in that order; matching phrases detected.
- T6: triage runs on ticket creation; higher priority wins.
- T7: duplicate open ticket returns existing and adds note.
- T8: >1000 eligible creates refund_review ticket (no refund record); <=1000 pays.
- T9/T10: API/chat shows ticket info; `/api/tickets` exposes only safe fields.
- T11: CLI staff commands work (list/show/reply/set-status/approve-refund/reject-refund).
- T12: required log events emitted.
- T13: no customer tool/endpoint approves refund or sets status.

## 4. Out of scope
- Web staff page (bonus)
- SLA dashboard (bonus)
