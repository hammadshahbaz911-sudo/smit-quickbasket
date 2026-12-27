# Spec: Phase 2 setup (P1-P7)

- Feature: 04 Phase 2 setup / change request
- Status: Implemented (controlled deviation: Pinecone instead of Qdrant per user request)

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Prepare the same Phase 1 project for the Phase 2 customer-assistant change request without breaking the existing staff copilot. This setup adds the new settings, test helpers, and config factories needed so later Phase 2 features can be built and tested safely.

## 2. User stories
- As a developer, I want Phase 2 settings and dependencies prepared, so that RAG/backend features can be built in the same repo.
- As a lead/reviewer, I want Phase 1 behavior and tests to remain green, so that the Phase 2 change request does not break existing work.
- As a tester, I want fake embeddings and an in-memory vector store helper, so that Phase 2 tests run offline with no Gemini/Pinecone cloud.

## 3. Rules
- P1: Keep the same project and folders as Phase 1. Add packages needed for Phase 2 (`pinecone`, `langchain-text-splitters`, `fastapi`, `uvicorn`, `httpx`; `fastembed` only if lead says so).
- P2: Add new Phase 2 settings to `.env.example` (and local `.env` is user-managed, never committed).
- P3: `copilot/config.py` adds `get_embeddings()` and `get_vector_client()`. `python -m copilot.config rag` prints one embedding length and `Pinecone OK`.
- P4: `tests/fakes.py` adds `fake_embeddings()` returning `DeterministicFakeEmbedding(size=64)` and `memory_vector_store()` returning an offline in-memory vector store.
- P5: `.gitignore` ignores `db/`.
- P6: At least 3 new setup tests for Phase 2 setup/helpers; tests work with Wi-Fi off.
- P7: All Phase 1 tests still pass.
- Contract rule: do not use `langchain-community`. Do not set `task_type` on Gemini embeddings.

## 4. Acceptance criteria
- P1-a: Given the project dependencies are installed, when importing Phase 2 modules/libraries used by setup, then required packages are available.
- P2-a: Given `.env.example`, when read, then it includes Phase 2 embedding/Pinecone/DB/frontend/limit settings.
- P3-a: Given valid embedding settings, when `get_embeddings()` is called, then it returns an embeddings object configured from env (Gemini default; no task_type).
- P3-b: Given Pinecone settings, when `get_vector_client()` is called, then it returns a Pinecone client configured from env.
- P3-c: Given `python -m copilot.config rag` runs with valid real settings, when it completes, then it prints embedding length and `Pinecone OK`.
- P4-a: Given `fake_embeddings()`, when embedding same/different text, then same text gives same vector and vector length is 64.
- P4-b: Given `memory_vector_store()`, when used offline, then adding documents and searching works without network.
- P6-a: Given setup tests run offline, when pytest executes them, then at least 3 new Phase 2 setup tests pass.
- P7-a: Given Phase 1 tests already existed, when full pytest runs after setup changes, then all Phase 1 tests still pass.

## 5. Edge cases
- `PINECONE_API_KEY` is required for real Pinecone calls; missing key produces a clear error.
- `EMBEDDING_DIM` must be a valid positive integer.
- Missing required env vars must produce clear errors (no silent defaults for secrets/required model names).
- Setup tests must not call Gemini or Pinecone cloud.

## 6. Not included
- Building the help index/search feature behavior (Feature 4).
- Customer agent/backend endpoints (Feature 5).
- Ticket DB/refund flow changes (Feature 6).

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Same repo or new repo? | Same project/folders as Phase 1 (change request). |
| Vector DB? | Pinecone (user-approved full switch from Qdrant). |
| Index creation? | Automatic (`PINECONE_INDEX`, `PINECONE_CLOUD=aws`, `PINECONE_REGION=us-east-1`, 768 dims, cosine). |
| Can we use langchain-community? | No, never. |

## 8. Change log
- v1 (2026-12-23): initial Phase 2 setup spec from P1-P7.
- v2 (2026-12-26): user-requested Qdrant -> Pinecone switch; contract names preserved.
