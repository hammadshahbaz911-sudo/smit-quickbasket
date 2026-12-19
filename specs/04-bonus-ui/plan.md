# Plan: Bonus web UI

- Spec: specs/04-bonus-ui/spec.md

> A plan says HOW. Do not add new rules here.

## 1. Approach
Add a small FastAPI app that serves a static premium chat UI and exposes JSON endpoints for chat/reset/approval. The backend reuses `build_agent`, `Store`, `get_model`, and existing logs. Agent/checkpointer are kept in app state (not globals holding business data). Frontend is plain HTML/CSS/JS (no build step) for easy local run and deploy.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/web.py` | new | FastAPI app, session state, chat/approval endpoints, static mount |
| `copilot/web_static/index.html` | new | chat layout |
| `copilot/web_static/styles.css` | new | premium styling |
| `copilot/web_static/app.js` | new | chat/approval/reset calls and rendering |
| `copilot/cli.py` | changed | add `web` command; keep existing behavior |
| `tests/test_web.py` | new | API tests using fake model/TestClient |
| `requirements.txt` | changed | add `fastapi`, `uvicorn` for bonus web UI |
| `README.md` | changed | run/deploy notes |
| `specs/04-bonus-ui/*` | new | spec/plan/tasks |

## 3. Data
```text
Session state (app.state): {session_id: {thread_id, messages_for_ui}}
POST /api/chat {session_id?, message} -> {session_id, reply, tool_steps, pending_approval?}
POST /api/approval {session_id, decision, reason} -> same shape
POST /api/new {session_id?} -> {session_id}
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `create_app(model=None, store=None, log_path=...)` | optional deps | FastAPI app | UI1/UI6 |
| `chat handler` | message/session | reply + tool steps / pending approval | UI2/UI4/UI5 |
| `approval handler` | decision/reason/session | resumed reply | UI4 |
| `main` web command | argv | runs uvicorn | UI6 |

## 5. Screens
- One premium chat page: header, chat transcript, tool-steps chips/panel, composer, new-chat button.
- Approval modal/card when paused: shows tool+args, approve/reject, reason.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_UI1a_chat_uses_agent_and_returns_reply` | UI1-a | tests/test_web.py |
| `test_UI2a_chat_returns_tool_steps_for_turn` | UI2-a | tests/test_web.py |
| `test_UI3a_new_chat_resets_thread` | UI3-a | tests/test_web.py |
| `test_UI4a_refund_pause_returns_pending_approval` | UI4-a | tests/test_web.py |
| `test_UI4b_reject_approval_does_not_issue_refund` | UI4-b | tests/test_web.py |
| `test_UI5a_blocked_message_returns_safe_reply` | UI5-a | tests/test_web.py |

## 7. Risks
- HITL interrupt/resume must keep same thread/config.
- Don?t leak API key to frontend.
- Keep static files simple (no Node build) for easy deploy.
- New dependency install requires user approval by AGENTS; proceed minimally and document.
