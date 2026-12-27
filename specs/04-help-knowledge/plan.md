# Plan: Feature 4 - Help center knowledge base (Pinecone)

## 1. Files
- `copilot/config.py` - Pinecone settings/factory (`get_vector_client()` only place creating Pinecone client)
- `copilot/knowledge.py` - load/split/build/search using Pinecone + in-memory fake store support
- `copilot/cli.py` - `rebuild-index` uses config + knowledge
- `tests/fakes.py` - deterministic embeddings + in-memory vector store
- `tests/test_knowledge.py` / `tests/test_pinecone_backend.py` / `tests/test_setup_phase2.py` - offline tests

## 2. Design
- `load_help_pages(folder)` and `split_pages(pages,max_chars=800)` stay deterministic and dependency-light.
- `build_index(client, embeddings, collection, folder)`:
  - in-memory store: `clear()` + `add_documents()`
  - Pinecone: create index if missing (serverless, cosine, auto dimension from embedding), wait ready, clear namespace vectors, batch upsert with deterministic IDs via the Pinecone SDK.
- `HelpSearch.search(query)` returns top 3 with min-score cutoff and catches errors (K6-K8).

## 3. Config (user-requested Pinecone switch)
- `PINECONE_API_KEY`, `PINECONE_INDEX` (default `quickbasket-help`), `PINECONE_CLOUD` (default `aws`), `PINECONE_REGION` (default `us-east-1`), `PINECONE_HOST` optional, `PINECONE_NAMESPACE` optional, `MIN_SCORE`.
- `python -m copilot.config rag` prints embedding length and `Pinecone OK`.

## 4. Verification
- Offline tests with fake embeddings + in-memory store (no Pinecone/Gemini network calls).
- Full pytest green.
- Real rebuild/evals only after user confirmation (uses existing .env key; never printed).
