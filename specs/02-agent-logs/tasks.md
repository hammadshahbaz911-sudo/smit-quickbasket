# Tasks: Support chat agent and logs

- Plan: specs/02-agent-logs/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (L1-L6): Write `tests/test_logs.py` with tests for log JSONL format, required fields, masking, truncation, tool/approval fields, and error/blocked event levels | Files: tests/test_logs.py | Done when: tests exist for L1-L6 criteria and fail because `copilot.logs` is not implemented
- [x] 2 (L1-L6): Implement `copilot/logs.py` `log_event` to append masked JSONL lines with required fields and limits | Files: copilot/logs.py | Done when: L1-L6 tests pass
- [x] 3 (L7-L8): Add summary and log-display tests (including missing file zeros and last-lines readable output) | Files: tests/test_logs.py | Done when: L7-L8 tests exist and fail for missing behavior
- [x] 4 (L7-L8): Implement `summarize_logs` and CLI logs summary/last-lines helpers | Files: copilot/logs.py, copilot/cli.py | Done when: L7-L8 tests pass
- [x] 5 (R24-R29): Write `tests/test_agent.py` for exact tool names, tool use, prompt rules, same-thread memory, new-thread isolation, broken tool handling, and passed-in model/no globals | Files: tests/test_agent.py | Done when: tests exist for R24-R29 criteria and fail because agent/cli code is not implemented
- [ ] 6 (R24,R25,R29): Implement `copilot/agent.py` with `TOOL_NAMES`, 5 store-backed tools, policy/rule prompt, and `build_agent` using passed-in model | Files: copilot/agent.py | Done when: R24/R25/R29 tests pass
- [ ] 7 (R26,R27,R28,L3-L5): Add checkpointer memory, logging middleware, tool-error handling, and CLI chat command (`new`/`exit`, tool steps, final reply) | Files: copilot/agent.py, copilot/cli.py | Done when: remaining R26-R28/R27/L3-L5 tests pass
- [ ] Last: run `python -m pytest`, set spec status to Done, and check spec/plan/tasks/code agree | Files: specs/02-agent-logs/spec.md, specs/02-agent-logs/tasks.md | Done when: all tests are green and commits are complete