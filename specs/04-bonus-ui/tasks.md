# Tasks: Bonus web UI

- Plan: specs/04-bonus-ui/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (UI1-UI3): Write web API tests for chat reply, tool-step return, and new-chat reset using fake model | Files: tests/test_web.py | Done when: tests exist and fail for missing web app
- [x] 2 (UI1-UI3): Implement FastAPI app + chat/new endpoints reusing existing agent/store/logs | Files: copilot/web.py, copilot/cli.py, requirements.txt | Done when: UI1-UI3 tests pass
- [x] 3 (UI4-UI5): Write tests for refund approval pause/reject and blocked-message safe reply via API | Files: tests/test_web.py | Done when: tests exist and fail for missing behavior
- [x] 4 (UI4-UI5): Implement approval endpoint and safe error handling | Files: copilot/web.py | Done when: UI4-UI5 tests pass
- [x] 5 (UI6): Build premium static UI (chat, tool steps, approval modal, new chat) and web command/docs | Files: copilot/web_static/*, copilot/web.py, copilot/cli.py, README.md | Done when: UI loads locally and manual flow works
- [x] Last: run full pytest, mark spec done, commit/push | Files: specs/04-bonus-ui/spec.md, tasks.md | Done when: tests green and code pushed
