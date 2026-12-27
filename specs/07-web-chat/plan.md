# Plan: Feature 7 — Customer web chat

## Files
- `web/index.html` — login + chat + tickets layout
- `web/app.js` — API calls, localStorage session/chat_id, rendering
- `web/styles.css` — simple readable UI

## Approach
- Use `fetch` to backend `/api/*` endpoints only.
- Store `qb_token`, `qb_customer_id`, `qb_name`, `qb_chat_id` in localStorage.
- Generate chat_id once (`crypto.randomUUID()` fallback).
- Disable send/show typing while awaiting response.
- Render sources and ticket badge from `/api/chat` response.
- Render tickets from `/api/tickets`.
- No framework/build step.

## Verification
- Static/manual smoke by serving web folder and checking API calls.
- Backend/API tests already cover endpoints.
