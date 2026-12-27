# Plan: Phase 2 setup (P1-P7)

> A plan says HOW to implement the spec. Contract names come from Phase 2 technical requirements, with the user-approved Qdrant -> Pinecone deviation.

## 1. Order of work
1. Record WHAT/WHY in `spec.md` (done).
2. Copy Phase 2 provided data/evals/docs into the Phase 2 worktree (`data/customers.json`, `data/help/`, `evals/*phase2*.jsonl`, `Phase2/` reference files).
3. Merge Phase 2 settings into `.env.example` and add `db/` to `.gitignore` (P2, P5).
4. Pin Phase 2 packages in `requirements.txt` and install them into the Phase 2 `.venv` (P1).
5. Extend `copilot/config.py` with `get_embeddings()` and `get_vector_client()` plus `python -m copilot.config rag` (P3). Keep `get_model()` and `store_today()` unchanged in behavior.
6. Extend `tests/fakes.py` with `fake_embeddings()` and `memory_vector_store()` (P4).
7. Write at least 3 offline setup tests in `tests/test_setup_phase2.py` named after their rule IDs (P6).
8. Update `AGENTS.md` with Phase 2 rules while keeping all Phase 1 rules intact.
9. Run the full test suite (P7) and check `python -m copilot.config rag` with local `.env`.

## 2. File map (only compatible edits + new files)
| File | Change | Rule |
|---|---|---|
| `requirements.txt` | Pin `fastapi`, `uvicorn`, `pinecone`, `langchain-text-splitters`, and transitive deps | P1 |
| `.env.example` | Phase 2 settings (Pinecone, embeddings, DB, frontend, limit) | P2 |
| `.gitignore` | Ignore `db/` | P5 |
| `copilot/config.py` | Add `get_embeddings()`, `get_vector_client()`, `rag` CLI check | P3 |
| `tests/fakes.py` | Add `fake_embeddings()`, `memory_vector_store()` | P4 |
| `tests/test_setup_phase2.py` | New offline setup tests | P6 |
| `AGENTS.md` | Add Phase 2 rules, preserve Phase 1 rules | Workflow |
| `specs/04-phase2-setup/*` | Spec, plan, tasks | Workflow |

## 3. Design decisions
- `get_embeddings()`: reads `EMBEDDING_MODEL`, `EMBEDDING_DIM`, `GOOGLE_API_KEY`; returns `GoogleGenerativeAIEmbeddings(model=..., google_api_key=..., output_dimensionality=...)`. Does **not** set `task_type` and does **not** import `langchain-community`.
- `get_vector_client()`: returns `Pinecone(api_key=PINECONE_API_KEY)`. This is the only place the vector client is created.
- `python -m copilot.config rag`: prints `Embedding length: N` and `Pinecone OK`; on missing settings prints a clear message and exits 1.
- `fake_embeddings(size=64)`: LangChain `DeterministicFakeEmbedding(size=64)`, deterministic for identical text.
- `memory_vector_store()`: offline in-memory vector store with cosine similarity; no network, no files.
- Setup tests never instantiate real Gemini embeddings or connect to Pinecone Cloud.

## 4. Verification
- `python -m pytest -q`: full offline suite green (Phase 1 + Phase 2).
- `python -m copilot.config rag` with `.env` filled: `Embedding length: 768` and `Pinecone OK`.
- `git status` confirms no `.env`, `.venv`, `logs/`, or `db/` tracked.
