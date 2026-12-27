# Spec: Feature 4 - Help center knowledge base (RAG)

- Feature: 4 (Phase 2)
- Status: Implemented (controlled deviation: Pinecone instead of Qdrant per user request)
- Rules: K1-K8 (CLIENT-BRIEF-PHASE-2.md). Contract names preserved; vector backend switched to Pinecone.

> A spec says WHAT and WHY.

## 1. Goal
Give the customer assistant a searchable help center built only from the supplied help pages, so policy answers are grounded in approved help text instead of guesses or staff-only documents.

## 2. User stories
- As a customer, I want accurate answers about delivery, refunds, payments and support hours from the help center, so that I can trust the assistant.
- As QuickBasket, I want every policy answer to name its help page, so customers and staff can check where it came from.
- As a developer, I want a repeatable rebuild and a search cutoff, so weak or unrelated matches are never shown as answers.
- As an operator, I want a clear message if the help center is unavailable, so the chat stays alive and can offer a ticket.

## 3. Rules
- **K1:** The help pages are the only source for help answers. Each page has a title and sections.
- **K2:** Pages are split into chunks at their section headings. Long sections are split again into chunks of at most 800 characters with a small overlap. Every chunk remembers its page file, page title and section heading.
- **K3:** Every chunk is embedded with the embedding model named in the settings. Searches use the same model.
- **K4:** Chunks and embeddings are stored in the configured Pinecone index (default `quickbasket-help`). Index is auto-created if missing.
- **K5:** A rebuild command clears existing vectors, stores every chunk, and prints the number of pages and chunks. Running it twice gives the same numbers (no duplicates).
- **K6:** Search returns the 3 best chunks, best first, each with its text, source (like `Refund policy > Fresh items`) and score.
- **K7:** When even the best chunk scores below the cutoff in the settings, the search says "not found" instead of giving weak results.
- **K8:** If the help center cannot be reached, the search says so clearly. It never crashes.

## 4. Acceptance criteria
- **K1-a:** Given the supplied help folder, loading produces one document per help page with file name and `# ` title.
- **K2-a:** Split chunks follow `## ` headings, no chunk exceeds 800 chars, long sections overlap slightly, and metadata has `file,title,heading,source`.
- **K3-a:** Same embedding model used for build and search.
- **K4-a:** Index named in settings holds vectors; auto-created if missing.
- **K5-a:** Rebuild twice gives identical counts with no duplicates.
- **K6-a:** Search returns up to 3 results, best first, each with `text,source,file,score`.
- **K7-a:** Below cutoff => `found:false`, empty results.
- **K8-a:** Vector store failure => `found:false`, clear `error`, no crash.

## 5. Deviation note (user-requested)
- Phase 2 original contract specified Qdrant. User explicitly requested full switch to Pinecone (Option 3).
- Preserved contract names: `load_help_pages`, `split_pages`, `build_index`, `HelpSearch.search`, `get_vector_client()`.
- Config/env moved to `PINECONE_*`; tests remain offline with in-memory fake vector store.
