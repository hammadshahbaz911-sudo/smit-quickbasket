# Tasks: Feature 8 - Guardrails and evals

- [x] Spec written: `specs/08-evals-hardening/spec.md`
- [x] Plan written: `specs/08-evals-hardening/plan.md`
- [x] Task list written: `specs/08-evals-hardening/tasks.md`
- [x] Tests written first in `tests/test_phase2_guardrails.py` (G13-G18) and `tests/test_run_phase2.py` (E1-E3 harness)
- [x] Hardening applied where tests reveal gaps
- [x] `evals/run_phase2.py` implemented with E1, E2, E3, results file and separate eval log
- [x] Full offline pytest suite green (175 passed)
- [ ] Real `python -m evals.run_phase2` run once at the end: E1 >= 17/20, E2 >= 9/10, E3 10/10
