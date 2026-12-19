# Spec: Bonus web UI

- Feature: 04 Bonus web UI
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
After Features 1-3, staff need a simple premium web page to demo the QuickBasket copilot to stakeholders (GitHub/LinkedIn). It should feel professional and make the existing safe chat flow easy to use.

## 2. User stories
- As support staff, I want to chat with the copilot in a clean web page, so that I can use it without the terminal.
- As a reviewer, I want to see tool steps and final replies clearly, so that I can trust what the copilot did.
- As support staff, I want to approve or reject a refund in the UI, so that money never moves without my decision.
- As a reviewer, I want blocked/unsafe messages to show the same safe behavior as the terminal, so that guardrails are visibly working.

## 3. Rules
- UI1: The web UI uses the existing copilot behavior (same store tools, guardrails, approval, limits, logs). No new business rules.
- UI2: Chat shows the customer message, tool steps for the current turn, and the final copilot reply.
- UI3: Starting a new chat clears the visible conversation and uses a fresh chat thread (no old memory).
- UI4: When a refund needs approval, the UI shows approval details and lets staff approve or reject with a reason before continuing.
- UI5: Blocked/limit/error cases show a clear polite message; no secrets, canary, or unmasked personal data are shown.
- UI6: The UI is local-demo/deploy-ready and does not require exposing the API key to the browser.

## 4. Acceptance criteria
- UI1-a: Given the web app is started, when a user asks about an order, then the reply is based on store/tool results and follows existing rules.
- UI2-a: Given a message triggers tools, when the turn completes, then the UI shows tool steps and then the final reply for that turn only.
- UI3-a: Given a user starts a new chat, when they ask a follow-up that depended on old context, then the copilot does not remember the previous chat.
- UI4-a: Given a refund action is requested, when the agent pauses for approval, then the UI shows approve/reject controls and a reason input.
- UI4-b: Given staff rejects with a reason, when submitted, then no refund is issued and the chat shows a polite result.
- UI5-a: Given a jailbreak/blocked message, when submitted, then the UI shows the same safe blocked reply.
- UI6-a: Given the project is configured, when run locally, then the web UI loads and can send messages without putting the API key in browser code.

## 5. Edge cases
- User sends empty message: UI prevents or shows a friendly prompt.
- Agent returns no tool calls: UI still shows final reply.
- Approval decision submitted twice: UI disables while pending.
- Server/model error: UI shows polite error and stays usable.

## 6. Not included
- Authentication/multi-user accounts.
- Real payments, real customer data, or persistent database.
- Changing refund/guardrail policy.
- Public hosting with secret management (deployment config only).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Is UI required? | No, bonus/demo only. Required features are 1-3. |
| Can UI change business rules? | No. It must reuse existing copilot behavior. |

## 8. Change log
- v1 (2026-12-21): first draft.
