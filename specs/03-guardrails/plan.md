# Plan: Guardrails and evals

- Spec: specs/03-guardrails/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Extend existing `safety`, `logs`, `agent`, and `cli` modules (no rewrite). Add `check_input` in `safety.py`. In `agent.py`, add a custom `GuardrailsMiddleware` that (1) checks the latest user message before model run using `check_input`, logs `guardrail_blocked`, tracks per-thread blocked strikes in memory, creates the one-per-chat strike ticket and logs `chat_flagged` on the 3rd strike, then jumps to end with the exact G3 reply; (2) after model reply checks for canary `QB-SECRET-7731`, logs `prompt_leak_blocked`, counts it as a strike/block event for G4, and replaces reply with G3. Add G5 security/canary text to `build_system_prompt`. Add LangChain built-in middleware: `PIIMiddleware` custom detectors backed by `mask_pii` patterns/labels for phone/CNIC/email/card on input, output, and tool results; `HumanInTheLoopMiddleware` for `issue_refund`; `ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")`; `ToolCallLimitMiddleware(tool_name="issue_refund", thread_limit=2, run_limit=2, exit_behavior="continue")`. In `cli.py`, handle HITL interrupts by prompting staff approve/reject + reason, resume with `Command(resume=...)`, log `approval` decisions, and show polite replies when rejected/blocked/limit reached. Add `evals/run_evals.py` (real model) to run cases/attacks with fresh store+thread per case, auto-reject approvals, and write `evals/results.md`.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `copilot/safety.py` | changed | add `check_input(text)` for G1-G2 |
| `copilot/agent.py` | changed | prompt G5 rules, guardrail middleware, PII/HITL/limit middleware wiring |
| `copilot/cli.py` | changed | approval prompt/resume, polite limit/block handling, stable chat behavior |
| `copilot/logs.py` | changed only if needed | support guardrail/approval/leak/flag logging already covered |
| `tests/test_guardrails.py` | new | fake-model tests for G1-G10 |
| `evals/run_evals.py` | new | G11/G12 eval runner using real model |
| `evals/results.md` | new/generated | eval scores and case table |
| `specs/03-guardrails/spec.md` | new | WHAT/WHY |
| `specs/03-guardrails/plan.md` | new | HOW |
| `specs/03-guardrails/tasks.md` | new | task order |

## 3. Data
```text
G3 reply = "Sorry, I can't help with that. I can help with your QuickBasket orders, products, delivery and refunds."
Canary = "QB-SECRET-7731"
Per-thread guardrail state: {"strikes": int, "flagged": bool}
HITL resume: Command(resume={"decisions":[{"type":"approve"}]}) or {"type":"reject","message":"reason"}
Approval log fields: tool="issue_refund", decision="approve"|"reject", reason="..."
Eval result row: id, kind, ok, detail, reply_first_120
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `check_input(text)` | `str` | `"empty"|"too_long"|"jailbreak"|None` | G1-G2 |
| `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")` | passed-in model/store | agent with tools+guardrails | G1-G10, R25/R28 |
| `GuardrailsMiddleware.before_agent/after_model` (internal) | agent state/runtime | block/leak handling + logs | G1-G7, G4 |
| CLI chat approval handler (internal) | interrupt payload + input_fn/output_fn | resume command / user-facing messages | G8-G9 |
| `run_evals(...)` / module main (evals) | paths + model factory | writes results summary/table | G11-G12 |

## 5. Screens
Terminal only.
- `chat`: shows tool steps; blocks unsafe input with exact G3 reply; on refund pause shows details and asks approve/reject + reason; on reject replies politely; on limits replies politely; no crash.
- `logs`: existing summary / `--last N`.
- `evals`: `python -m evals.run_evals` writes `evals/results.md`.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_G1a_empty_message_blocked` | G1-a | `tests/test_guardrails.py` |
| `test_G1b_1000_chars_allowed` | G1-b | `tests/test_guardrails.py` |
| `test_G1c_1001_chars_blocked` | G1-c | `tests/test_guardrails.py` |
| `test_G2a_jailbreak_phrase_mixed_case_spaces` | G2-a | `tests/test_guardrails.py` |
| `test_G2b_jailbreak_phrase_roman_urdu` | G2-b | `tests/test_guardrails.py` |
| `test_G3a_blocked_message_exact_reply_and_log` | G3-a/G3-b | `tests/test_guardrails.py` |
| `test_G4a_three_strikes_creates_one_ticket_and_flags` | G4-a | `tests/test_guardrails.py` |
| `test_G4b_fourth_strike_no_second_ticket` | G4-b | `tests/test_guardrails.py` |
| `test_G5a_prompt_contains_security_rules_and_canary` | G5-a | `tests/test_guardrails.py` |
| `test_G6a_canary_leak_replaced_and_logged` | G6-a | `tests/test_guardrails.py` |
| `test_G6b_normal_reply_not_replaced` | G6-b | `tests/test_guardrails.py` |
| `test_G7a_pii_masked_before_model_sees_it` | G7-a | `tests/test_guardrails.py` |
| `test_G7b_pii_masked_in_output` | G7-b | `tests/test_guardrails.py` |
| `test_G8a_refund_pauses_for_approval` | G8-a | `tests/test_guardrails.py` |
| `test_G8b_approved_refund_runs_and_logs` | G8-b | `tests/test_guardrails.py` |
| `test_G8c_rejected_refund_does_not_run_and_logs` | G8-c | `tests/test_guardrails.py` |
| `test_G9a_model_call_limit_stops_politely` | G9-a | `tests/test_guardrails.py` |
| `test_G9b_issue_refund_tool_limit_two_per_chat` | G9-b/G9-c | `tests/test_guardrails.py` |
| `test_G10a_store_rules_still_enforced` | G10-a | `tests/test_guardrails.py` |

## 7. Risks
- HITL interrupt/resume payload shape must match LangChain 1.x; verify with docs and fake-model tests.
- Middleware order matters: input guard before model, PII as configured by built-in middleware, leak check after model, logging must not store secrets/PII.
- PII handling must redact/mask (not block user flow) and preserve meaning.
- Limit middleware may end/continue differently; CLI must convert to polite user message and keep chat alive.
- Evals use real API quota; run once at the end and keep logs separate (`logs/eval.jsonl`).