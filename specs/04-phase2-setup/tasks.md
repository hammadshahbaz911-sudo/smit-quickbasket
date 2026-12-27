# Tasks: Phase 2 setup (P1-P7)

- [x] Spec written: `specs/04-phase2-setup/spec.md` (v2: Pinecone deviation documented)
- [x] Plan written: `specs/04-phase2-setup/plan.md`
- [x] Task list written: `specs/04-phase2-setup/tasks.md`
- [x] Phase 2 worktree created from `setup/project` (`feature/phase2-setup`) — Phase 1 folder untouched
- [x] Phase 2 provided data/evals/docs copied (`data/customers.json`, `data/help/`, `evals/*phase2*.jsonl`, `Phase2/`)
- [x] P2: `.env.example` has all Phase 2 settings (Pinecone, embeddings, DB, frontend, limit)
- [x] P5: `.gitignore` ignores `db/`
- [x] P1: Phase 2 packages pinned in `requirements.txt` and installed in Phase 2 `.venv`
- [x] P3: `copilot/config.py` adds `get_embeddings()`, `get_vector_client()` (Pinecone), and `python -m copilot.config rag`
- [x] P4: `tests/fakes.py` adds `fake_embeddings()` and `memory_vector_store()`
- [x] P6: offline setup tests written in `tests/test_setup_phase2.py` (named after rule IDs)
- [x] AGENTS.md updated with Phase 2 rules (Phase 1 rules preserved)
- [x] P7: full pytest run green (Phase 1 + Phase 2)
- [x] Verify `python -m copilot.config rag` with real `.env`: `Embedding length: 768`, `Pinecone OK`
