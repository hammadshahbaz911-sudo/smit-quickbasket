# Tasks: Guardrails and evals

- Plan: specs/03-guardrails/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (G1-G3): Write guardrail tests for `check_input` (empty/1000/1001/jailbreak phrases) and blocked-chat behavior (exact G3 reply, blocked log, model not called) | Files: tests/test_guardrails.py | Done when: G1-G3 tests exist and fail for missing behavior
- [x] 2 (G1-G3): Implement `check_input` and pre-model block path in agent/middleware with exact G3 reply + `guardrail_blocked` log | Files: copilot/safety.py, copilot/agent.py | Done when: G1-G3 tests pass
- [x] 3 (G4-G6): Write tests for 3-strikes ticket/`chat_flagged`, canary leak replacement/log, and prompt security/canary text | Files: tests/test_guardrails.py | Done when: G4-G6 tests exist and fail for missing behavior
- [ ] 4 (G4-G6): Implement strike tracking + one-per-chat flagged ticket and canary leak post-check; add G5 rules/canary to prompt | Files: copilot/agent.py, copilot/safety.py | Done when: G4-G6 tests pass
- [ ] 5 (G7): Write tests proving PII is masked before model sees input and masked in replies/output | Files: tests/test_guardrails.py | Done when: G7 tests exist and fail for missing behavior
- [ ] 6 (G7): Add PII masking middleware (phone/CNIC/email/card) for input/output/tool results using `mask_pii` labels | Files: copilot/agent.py | Done when: G7 tests pass
- [ ] 7 (G8-G10): Write tests for refund approval pause/approve/reject logging, polite reject, and store-rule enforcement | Files: tests/test_guardrails.py | Done when: G8/G10 tests exist and fail for missing behavior
- [ ] 8 (G8-G10): Add HITL for `issue_refund` and CLI approval/reject resume flow with approval logging | Files: copilot/agent.py, copilot/cli.py | Done when: G8/G10 tests pass
- [ ] 9 (G9): Write tests for 8-model-call limit and 2-`issue_refund`-per-chat limit (rejected counts) with polite stop | Files: tests/test_guardrails.py | Done when: G9 tests exist and fail for missing behavior
- [ ] 10 (G9): Add model/tool call limit middleware and polite limit handling in CLI | Files: copilot/agent.py, copilot/cli.py | Done when: G9 tests pass
- [ ] 11 (G11-G12): Add `evals/run_evals.py` to run cases/attacks with real model, fresh chat/store per case, auto-reject refunds, write `evals/results.md` | Files: evals/run_evals.py, evals/results.md | Done when: script runs and writes scores/table
- [ ] Last: run `python -m pytest`, set spec status to Done, confirm spec/plan/tasks/code agree | Files: specs/03-guardrails/spec.md, specs/03-guardrails/tasks.md | Done when: tests green and commits complete