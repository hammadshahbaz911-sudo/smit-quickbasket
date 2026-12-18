# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs
- Status: Done

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Support staff need a terminal copilot that can answer QuickBasket questions using real store data, remember the same chat, and leave a safe record of what happened. This feature gives them a tool-using chat assistant and readable logs, so staff can trust answers, follow up on problems, and review chats without exposing secrets or customer personal data.

## 2. User stories
- As a support agent, I want the copilot to look up orders and products with tools, so that it never guesses store facts.
- As a support agent, I want the copilot to remember what was said in the same chat, so that a customer can ask a follow-up without repeating details.
- As a support agent, I want a new chat to start fresh, so that one customer's context does not leak into another conversation.
- As a support lead, I want every chat step logged in a safe, readable form, so that I can review tool use, errors and outcomes without seeing secrets or full personal data.

## 3. Rules
- R24: The copilot can use exactly these five tools: look up an order, find products, check a refund, issue a refund, and create a ticket. Checking a refund does not need staff approval in this feature; issuing a refund is marked as approval-required by the contract but the approval pause itself is added in Feature 3.
- R25: The copilot's instructions include the store policies and clear behaviour rules: use tools for every order fact and never invent one; check a refund before promising it; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket; create a ticket when it cannot solve a problem.
- R26: The copilot remembers earlier messages in the same chat. Different chats share nothing. Staff can start a new chat at any time.
- R27: Staff chat in the terminal. While the copilot works, it shows which tools are being used. The final reply is shown after the run finishes. Typing `new` starts a new chat and `exit` ends the program.
- R28: If a tool breaks, the copilot apologises, offers a ticket, and the chat continues. It never crashes the chat.
- R29: The model is chosen from settings, not written in code. The API key is never written in code.
- L1: All events go into one log file as one JSON object per line.
- L2: Every log line has the time, a level (`INFO`, `WARNING` or `ERROR`), the event name, and the chat ID when there is a chat.
- L3: The log records these events at the right level: `message_in`, `message_out`, `tool_call`, `approval`, `guardrail_blocked`, `prompt_leak_blocked`, `chat_flagged`, and `error`.
- L4: Personal data is hidden in every log line using the same labels as Feature 1. The API key is never logged. Message text is cut to at most 500 characters.
- L5: Each tool-call log shows the tool name, its inputs, whether it worked, and how long it took.
- L6: Staff decisions are logged with approve or reject and a reason.
- L7: A summary counts messages in, messages out, tool calls, tool errors, blocked messages (both kinds), refunds approved, refunds rejected, and errors.
- L8: Staff can see the summary and the last few log lines in an easy-to-read form from the terminal.

## 4. Acceptance criteria
- R24-a: Given the copilot is built, when its tool list is inspected, then it has exactly the five named tools in this order/identity: `get_order`, `find_products`, `check_refund`, `issue_refund`, `create_ticket`.
- R24-b: Given a customer asks about order `QB-1005`, when the copilot answers, then it calls `get_order` and uses the tool result rather than inventing order facts.
- R24-c: Given a customer asks whether LED bulbs are sold, when the copilot answers, then it calls `find_products`.
- R24-d: Given a customer reports a problem that cannot be solved from store data alone (for example a rude rider), when the copilot handles it, then it can create a ticket through `create_ticket`.
- R25-a: Given the copilot's instructions are built, when they are read, then they include the QuickBasket policy text and the behaviour rules about using tools for order facts, checking refunds before promising, language matching, QuickBasket-only scope, and creating tickets when unsolved.
- R25-b: Given a refund question about a delivered order item, when the copilot handles it, then it checks the refund before promising the outcome.
- R26-a: Given the same chat where the customer first gave `QB-1005`, when the next message is "And what was in it?", then the copilot still knows the order context from that same chat.
- R26-b: Given a new chat is started after an earlier chat, when the user asks "What was my order number?", then the copilot does not know the earlier chat's order.
- R27-a: Given staff use the chat command, when they type a normal message, then the program shows tool steps while working and prints the reply after the run finishes.
- R27-b: Given staff type `new`, when the next message is sent, then it uses a different chat ID than before.
- R27-c: Given staff type `exit`, when the command is running, then the chat program stops.
- R28-a: Given a tool raises an error during a chat turn, when the copilot responds, then it apologises, offers to create a ticket, and the chat can accept another message without crashing.
- R29-a: Given the agent is built, when code is inspected, then no model is created inside agent, logs, safety, store, or CLI chat logic; the passed-in model is used.
- L1-a: Given events are logged, when the log file is read, then each line is one JSON object.
- L2-a: Given a logged chat event, when the line is parsed, then it contains `time`, `level`, `event`, and `thread_id`.
- L3-a: Given a normal chat turn with a tool call, when events are logged, then `message_in`, `tool_call`, and `message_out` lines are present with the expected levels.
- L3-b: Given an error or blocked/leak/flag/approval event occurs, when logged, then it uses the event name and level required by the contract.
- L4-a: Given a message contains `0300-1234567`, when it is logged, then the log contains `[PHONE]` and does not contain the full phone number.
- L4-b: Given a message is longer than 500 characters, when logged as `message_in` or `message_out`, then the stored text is at most 500 characters.
- L4-c: Given tool arguments contain personal data, when a tool call is logged, then the logged arguments are masked.
- L5-a: Given a tool call is logged, when the line is inspected, then it includes `tool`, masked `args`, `ok`, and `ms`.
- L6-a: Given a staff refund decision is logged, when the line is inspected, then it includes `tool`, `decision`, and `reason`.
- L7-a: Given a log file with mixed events, when the summary is computed, then it returns exactly the required counts including tool errors, blocked count, refunds approved/rejected, and errors.
- L7-b: Given the log file does not exist, when the summary is computed, then all counts are zero.
- L8-a: Given a log file exists, when staff run the logs command, then they see the summary.
- L8-b: Given a log file exists, when staff run the logs command with `--last 20`, then they see the last 20 lines in an easy-to-read form.

## 5. Edge cases
- A tool result may contain personal data or prompt-injection text inside order notes; tool results are treated as data and any logged copy must be masked.
- A chat may contain no tool calls (for example an off-topic question); it should still log message in/out and reply politely without crashing.
- The log file or its folder may not exist yet; logging creates the folder and file as needed.
- A missing log file is not an error for summary/log viewing; summary returns zeros and logs command shows a clear empty result.
- Tool timing should be recorded as milliseconds and never be negative.
- `new` and `exit` are commands, not customer messages to the model.

## 6. Not included
- Input guardrail blocking, three-strike tickets, prompt-leak blocking, PII redaction middleware, refund approval pause, and call limits (Feature 3).
- The triage command/structured triage bonus.
- Evals runner and results.
- FastAPI, frontend, tracing, or GitHub Actions.
- Persistent storage across program restarts beyond the JSONL log file.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should the copilot show tool steps while working and only show the final reply after checks finish? | Yes. R27 says show which tools it is using while it works; the reply appears only after all safety checks have run. |
| What happens when a tool breaks? | R28 says apologise, offer a ticket, and continue the chat without crashing. |
| Does each chat need its own memory? | Yes. R26 says same chat remembers earlier messages; different chats share nothing. |

## 8. Change log
- v1 (2026-12-18): first version, checked against CLIENT-BRIEF.md R24 to R29 and L1 to L8 and TECH-REQUIREMENTS.md sections 4 to 6.
- v2 (2026-12-18): status set to Done after 69 tests passed and the manual chat/log checks matched the assignment.
