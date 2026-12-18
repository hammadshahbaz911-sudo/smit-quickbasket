# Tasks: Store tools and privacy

- Plan: specs/01-store-tools/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [ ] 1 (R1 to R18): Write all tests in `tests/test_store.py`, one per acceptance criterion, including day 0/1/2/6/7/8 and summary limits | Files: tests/test_store.py | Done when: the test names match the plan and none call a model
- [ ] 2 (R1, R18): Provide order-ID normalization and a store that loads data with its own empty ticket and refund state | Files: copilot/store.py | Done when: R1-a, R1-b and R18-a pass
- [ ] 3 (R2, R3, R4, R5): Provide masked order display and personal-data hiding | Files: copilot/store.py, copilot/safety.py | Done when: R2-a/b, R3-a, R4-a/b and R5-a/b/c pass
- [ ] 4 (R6): Provide case-insensitive product search capped at five results | Files: copilot/store.py | Done when: R6-a and R6-b pass
- [ ] 5 (R7 to R13): Provide refund checking with reason, category, window, amount and duplicate rules | Files: copilot/store.py | Done when: R7-a, R8-a/b, R9-a/b, R10-a/b, R11-a/b/c/d/e, R12-a and R13-a pass
- [ ] 6 (R14): Provide refund issuing that rechecks every rule and numbers only successful refunds | Files: copilot/store.py | Done when: R14-a and R14-b pass
- [ ] 7 (R15, R16, R17): Provide ticket creation and validation, with consecutive numbers | Files: copilot/store.py | Done when: R15-a/b, R16-a/b and R17-a pass
- [ ] 8 (R18): Confirm two stores are isolated and list only their own tickets and refunds | Files: copilot/store.py, tests/test_store.py | Done when: R18-a passes
- [ ] Last: run `python -m pytest`, set the spec status to Done, and check that spec, plan, tasks and code agree | Files: specs/01-store-tools/spec.md, specs/01-store-tools/tasks.md | Done when: all tests are green and everything is committed
