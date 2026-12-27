# Tasks: Feature 4 - Help center knowledge base (RAG, Pinecone)

- [x] Spec written: `specs/04-help-knowledge/spec.md` (v2: Pinecone deviation documented)
- [x] Plan written: `specs/04-help-knowledge/plan.md`
- [x] Task list written: `specs/04-help-knowledge/tasks.md`
- [x] Tests written first in `tests/test_knowledge.py` and `tests/test_pinecone_backend.py` (K1-K8)
- [x] `copilot/knowledge.py` implemented with exact contract names and Pinecone backend + auto-create
- [x] `rebuild-index` added to `copilot/cli.py` (Phase 1 commands unchanged)
- [x] Full offline pytest suite green: **159 passed** (Phase 1 + Phase 2)
- [x] Real `python -m copilot.cli rebuild-index` run twice with identical counts: `20 pages and 53 chunks` in Pinecone index `quickbasket-help` (auto-created)
- [x] Real E1 search check on all 20 `evals/help_cases.jsonl` questions: **20 / 20** (target >= 17)
