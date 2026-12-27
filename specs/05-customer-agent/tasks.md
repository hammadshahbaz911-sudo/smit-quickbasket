# Tasks: Feature 5 — Customer agent and backend (A1-A12)

- [x] Spec/plan written
- [x] Tests first: `tests/test_customer_agent.py` (A1,A3-A7,A9,A12)
- [x] Tests first: `tests/test_api.py` (A1-A2,A8-A11)
- [x] Implemented `copilot/tickets.py` minimum contract needed by Feature 5 (REASONS/STATUSES/MOVES/detect_handover/TicketDesk)
- [x] Implemented `copilot/customer_agent.py` (load_customers/check_login/CustomerContext/8 tools/build_customer_agent/chat_once)
- [x] Implemented `copilot/api.py` (create_app + A8 endpoints + A10 token + A11 safe errors + A12 logging)
- [x] Targeted tests pass (14 passed) and full suite pass (**118 passed**)
- [ ] Add remaining Feature 5 hardening: Store `db_path` contract compatibility (section 4/X3), more A5/A7/A11 edge tests, confirm CORS/frontend origin behavior in tests
- [ ] Manual smoke with real local backend (`uvicorn ...`) after Feature 6 ticket/refund persistence is complete
