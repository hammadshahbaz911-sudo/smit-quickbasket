# Plan: Support chat agent and logs

- Spec: specs/02-agent-logs/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build the logging layer first because agent and CLI both depend on it. Implement `log_event` as a pure JSONL append that masks personal data in every string (including nested dicts/lists), enforces message length limits, and creates the log folder. Implement `summarize_logs` as a plain file reader that returns the exact contract keys and zeros for a missing file. Then build the LangChain 1.x agent with exactly five tools that call the passed-in `Store` methods and return JSON/text; add a small custom middleware to record `message_in`, `message_out`, `tool_call`, and `error` events. Finally add the terminal CLI that runs the agent with a thread ID, shows tool steps while working, prints only the final reply, and supports `new`, `exit`, and `logs` summary/last-lines views.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/logs.py | new | `log_event` and `summarize_logs` (L1-L8 contract) |
| copilot/agent.py | new | `TOOL_NAMES`, tool definitions, system prompt builder, `build_agent` |
| copilot/cli.py | new | `chat` and `logs` commands; `triage` stub/command reserved by contract (bonus later) |
| tests/test_logs.py | new | tests for log format, masking, summary, and log reading behavior |
| tests/test_agent.py | new | tests for tool wiring, memory, prompt content, tool error handling |
| specs/02-agent-logs/spec.md | changed | WHAT and WHY |
| specs/02-agent-logs/plan.md | changed | this HOW document |
| specs/02-agent-logs/tasks.md | changed | ordered tasks |

## 3. Data
```text
log line: {"time":"2026-12-21T14:05:09","level":"INFO","event":"tool_call","thread_id":"abc123","tool":"get_order","args":{"order_id":"QB-1001"},"ok":true,"ms":3}
summary: {"messages_in":0,"messages_out":0,"tool_calls":0,"tool_errors":0,"blocked":0,"refunds_approved":0,"refunds_rejected":0,"errors":0}
agent state: LangGraph checkpointer keyed by thread_id; no global store/chat data.
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `log_event(path, event, level="INFO", **fields)` | path, event name, level, fields | dict written as one JSON line | L1-L6, section 6 |
| `summarize_logs(path)` | path | counts dict with exact keys | L7 |
| `TOOL_NAMES` | constant | list of 5 tool names | R24, contract |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | model, store, optional checkpointer/path | LangChain agent | R24-R29, L1-L6 |
| `main(argv=None)` / CLI commands | command-line args | terminal output / exit code | R27, L8 |
| internal prompt builder | store today/policies text | system prompt string | R25 (G5 added in Feature 3) |
| internal tool wrappers | tool args | JSON/text result | R24, R28 |

## 5. Screens
Terminal only.
- `chat`: prompt staff for messages; show `Tool:`/tool-step lines while agent works; print final reply after run; `new` creates new thread ID; `exit` quits.
- `logs`: print summary counts.
- `logs --last N`: print last N log lines in readable form (parsed JSON, one per block/line).

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_L1a_log_event_writes_one_json_object_per_line` | L1-a | tests/test_logs.py |
| `test_L2a_log_line_has_required_fields` | L2-a | tests/test_logs.py |
| `test_L3a_normal_turn_logs_message_tool_and_message_out` | L3-a | tests/test_logs.py |
| `test_L3b_event_levels_and_names` | L3-b | tests/test_logs.py |
| `test_L4a_masks_phone_in_logged_text` | L4-a | tests/test_logs.py |
| `test_L4b_truncates_long_message_text` | L4-b | tests/test_logs.py |
| `test_L4c_masks_tool_args` | L4-c | tests/test_logs.py |
| `test_L5a_tool_call_log_has_required_fields` | L5-a | tests/test_logs.py |
| `test_L6a_approval_log_has_required_fields` | L6-a | tests/test_logs.py |
| `test_L7a_summary_counts_expected_events` | L7-a | tests/test_logs.py |
| `test_L7b_missing_log_summary_is_zeros` | L7-b | tests/test_logs.py |
| `test_L8a_logs_command_prints_summary` | L8-a | tests/test_logs.py |
| `test_L8b_logs_last_lines_readable` | L8-b | tests/test_logs.py |
| `test_R24a_tool_names_exact` | R24-a | tests/test_agent.py |
| `test_R24b_order_question_uses_get_order` | R24-b | tests/test_agent.py |
| `test_R24c_product_question_uses_find_products` | R24-c | tests/test_agent.py |
| `test_R24d_unsolved_problem_can_create_ticket` | R24-d | tests/test_agent.py |
| `test_R25a_system_prompt_contains_policies_and_rules` | R25-a | tests/test_agent.py |
| `test_R25b_refund_question_checks_before_promising` | R25-b | tests/test_agent.py |
| `test_R26a_same_thread_remembers_order` | R26-a | tests/test_agent.py |
| `test_R26b_new_thread_has_no_memory` | R26-b | tests/test_agent.py |
| `test_R28a_broken_tool_does_not_crash_chat` | R28-a | tests/test_agent.py |
| `test_R29a_agent_uses_passed_model_no_global_state` | R29-a | tests/test_agent.py |

## 7. Risks
- LangChain 1.x middleware/tool APIs may differ from older examples; follow official 1.x `create_agent`/middleware docs and keep tests against our fake model.
- Tool-result logging can leak PII if only top-level fields are masked; recursively mask dict/list/string values.
- Memory bugs can leak across threads; tests use same agent/checkpointer with different thread IDs.
- A tool exception can crash the run; wrap tool execution with `ToolException`/error handling so the model gets an error result and can respond politely.
- CLI tests can hang on input; use callable input/output injection or subprocess-safe small helpers with capped input.
- Feature 3 will add G1-G9 guardrails; keep `build_agent` signature stable and avoid hardcoding assumptions that block later middleware.