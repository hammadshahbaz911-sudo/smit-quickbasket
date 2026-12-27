"""Feature 4: help center knowledge base (K1-K8).

Loads Markdown help pages, splits them into heading-aware chunks,
stores embeddings in Pinecone (or an injected in-memory store for tests),
and searches top chunks with a score cutoff.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

DEFAULT_FOLDER = "data/help"
DEFAULT_COLLECTION = "quickbasket-help"
DEFAULT_MIN_SCORE = 0.6
MAX_RESULTS = 3
CHUNK_OVERLAP = 100

_HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")


def _title_of(text: str, filename: str) -> str:
    """Return the `# ` title of a help page, falling back to its filename stem."""
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return Path(filename).stem


def load_help_pages(folder: str = DEFAULT_FOLDER) -> list[Document]:
    """Return one LangChain Document per Markdown help page (K1)."""
    path = Path(folder)
    if not path.is_dir():
        return []
    pages: list[Document] = []
    for md in sorted(path.glob("*.md")):
        text = md.read_text(encoding="utf-8").strip()
        pages.append(
            Document(
                page_content=text,
                metadata={"file": md.name, "title": _title_of(text, md.name)},
            )
        )
    return pages


def _sections(text: str, default_heading: str) -> list[tuple[str, str]]:
    """Split a page at `## ` headings; return (heading, body) pairs."""
    sections: list[tuple[str, list[str]]] = []
    current_heading = default_heading
    current_lines: list[str] = []

    for line in text.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            if current_lines:
                sections.append((current_heading, current_lines))
            current_heading = match.group(1)
            current_lines = []
            continue
        if line.startswith("# "):
            continue
        current_lines.append(line)

    if current_lines:
        sections.append((current_heading, current_lines))

    return [(heading, "\n".join(lines).strip()) for heading, lines in sections if "\n".join(lines).strip()]


def split_pages(pages: list[Document], max_chars: int = 800) -> list[Document]:
    """Split pages at `## ` headings, then by size with a small overlap (K2)."""
    if max_chars <= 0:
        raise ValueError("max_chars must be greater than 0.")

    overlap = min(CHUNK_OVERLAP, max(0, max_chars // 4))
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=max_chars,
        chunk_overlap=overlap,
        separators=["\n\n", "\n", " ", ""],
    )

    chunks: list[Document] = []
    for page in pages:
        file_name = str(page.metadata.get("file", ""))
        title = str(page.metadata.get("title", ""))
        for heading, body in _sections(page.page_content, title or file_name):
            source = f"{title} › {heading}"
            for piece in splitter.split_text(body):
                text = piece.strip()
                if not text:
                    continue
                chunks.append(
                    Document(
                        page_content=text,
                        metadata={
                            "file": file_name,
                            "title": title,
                            "heading": heading,
                            "source": source,
                        },
                    )
                )
    return chunks


def _is_memory_store(client: Any) -> bool:
    return hasattr(client, "add_documents") and hasattr(client, "similarity_search_with_score")


def _pinecone_index_name(collection: str | None = None) -> str:
    import os

    return (
        (collection or "").strip()
        or os.getenv("PINECONE_INDEX", "").strip()
        or DEFAULT_COLLECTION
    )


def _pinecone_namespace() -> str:
    import os

    return os.getenv("PINECONE_NAMESPACE", "").strip()


def _ensure_pinecone_index(client: Any, embeddings: Any, index_name: str) -> Any:
    """Create Pinecone index if missing, then return an index handle."""
    import os

    try:
        from pinecone import ServerlessSpec
    except Exception as e:  # pragma: no cover
        raise ImportError("pinecone package is required for Pinecone backend.") from e

    names: set[str] = set()
    try:
        listed = client.list_indexes()
        names = {getattr(ix, "name", "") for ix in getattr(listed, "indexes", listed) or []}
        # some SDK versions return objects/dicts differently
        if not names and hasattr(listed, "names"):
            names = set(listed.names())
    except Exception:
        # fall back to has_index when available
        if hasattr(client, "has_index") and client.has_index(index_name):
            names = {index_name}

    if index_name not in names and not (hasattr(client, "has_index") and client.has_index(index_name)):
        dimension = len(embeddings.embed_query("dimension check"))
        cloud = os.getenv("PINECONE_CLOUD", "aws").strip() or "aws"
        region = os.getenv("PINECONE_REGION", "us-east-1").strip() or "us-east-1"
        client.create_index(
            name=index_name,
            dimension=dimension,
            metric="cosine",
            spec=ServerlessSpec(cloud=cloud, region=region),
        )
        # wait for readiness
        ready = False
        for _ in range(60):
            try:
                desc = client.describe_index(index_name)
                status = getattr(desc, "status", None)
                if isinstance(status, dict):
                    ready = bool(status.get("ready"))
                else:
                    ready = bool(getattr(status, "ready", False))
                if ready:
                    break
            except Exception:
                pass
            time.sleep(1)
        if not ready:
            raise RuntimeError(
                f"Pinecone index '{index_name}' did not become ready within 60 seconds."
            )

    host = os.getenv("PINECONE_HOST", "").strip()
    if host:
        return client.Index(host=host)
    return client.Index(index_name)


def _clear_pinecone_namespace(index: Any, namespace: str) -> None:
    try:
        stats = index.describe_index_stats()
        namespaces = {}
        if isinstance(stats, dict):
            namespaces = stats.get("namespaces", {}) or {}
        else:
            namespaces = getattr(stats, "namespaces", {}) or {}
        # If namespace has vectors, delete all in namespace.
        ns_stats = namespaces.get(namespace, {}) if isinstance(namespaces, dict) else {}
        count = 0
        if isinstance(ns_stats, dict):
            count = int(ns_stats.get("vector_count", 0) or 0)
        else:
            count = int(getattr(ns_stats, "vector_count", 0) or 0)
        if count > 0:
            index.delete(delete_all=True, namespace=namespace)
        elif namespaces:
            # unknown namespace count but index has data; try safe delete
            try:
                index.delete(delete_all=True, namespace=namespace)
            except Exception:
                pass
    except Exception:
        try:
            index.delete(delete_all=True, namespace=namespace)
        except Exception:
            # empty namespace/index can throw not-found in some setups; ignore
            pass


def _embed_documents_with_retry(embeddings: Any, texts: list[str]) -> list[list[float]]:
    """Embed chunks, retrying once on a transient 429/quota response."""
    for attempt in range(3):
        try:
            return embeddings.embed_documents(texts)
        except Exception as exc:
            transient = "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc).upper()
            if not transient or attempt == 2:
                raise
            time.sleep(20)
    raise RuntimeError("Embedding failed")  # pragma: no cover - unreachable


def build_index(
    client: Any,
    embeddings: Any,
    collection: str = DEFAULT_COLLECTION,
    folder: str = DEFAULT_FOLDER,
) -> dict[str, int]:
    """Clear and rebuild the help index (K3-K5)."""
    pages = load_help_pages(folder)
    chunks = split_pages(pages)

    if _is_memory_store(client):
        if hasattr(client, "clear"):
            client.clear()
        if chunks:
            client.add_documents(chunks)
        print(f"Indexed {len(pages)} pages and {len(chunks)} chunks in {collection}")
        return {"pages": len(pages), "chunks": len(chunks)}

    index_name = _pinecone_index_name(collection)
    namespace = _pinecone_namespace()
    index = _ensure_pinecone_index(client, embeddings, index_name)
    _clear_pinecone_namespace(index, namespace)

    if chunks:
        vectors = _embed_documents_with_retry(embeddings, [c.page_content for c in chunks])
        upserts = []
        for i, (chunk, vector) in enumerate(zip(chunks, vectors)):
            meta = dict(chunk.metadata or {})
            meta["text"] = chunk.page_content
            meta["source"] = str(meta.get("source", ""))
            upserts.append({
                "id": f"{meta.get('file','doc')}-{i}",
                "values": [float(x) for x in vector],
                "metadata": meta,
            })
        # upsert in batches
        for start in range(0, len(upserts), 100):
            index.upsert(vectors=upserts[start:start + 100], namespace=namespace)

    print(f"Indexed {len(pages)} pages and {len(chunks)} chunks in {index_name}")
    return {"pages": len(pages), "chunks": len(chunks)}


class HelpSearch:
    """Search the indexed help center with a score cutoff and safe errors (K6-K8)."""

    def __init__(
        self,
        client: Any,
        embeddings: Any,
        collection: str = DEFAULT_COLLECTION,
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> None:
        self.client = client
        self.embeddings = embeddings
        self.collection = collection
        self.min_score = float(min_score)

    def search(self, query: str) -> dict[str, Any]:
        """Return up to 3 best chunks, or a clear 'not found' / error result."""
        if not str(query or "").strip():
            return {"found": False, "results": [], "error": None}
        try:
            if _is_memory_store(self.client):
                hits = self.client.similarity_search_with_score(query, k=MAX_RESULTS * 4)
                normalized = []
                for doc, score in hits:
                    normalized.append((doc, float(score)))
            else:
                index_name = _pinecone_index_name(self.collection)
                namespace = _pinecone_namespace()
                host = __import__("os").getenv("PINECONE_HOST", "").strip()
                index = self.client.Index(host=host) if host else self.client.Index(index_name)
                vector = [float(x) for x in self.embeddings.embed_query(query)]
                res = index.query(
                    vector=vector,
                    top_k=MAX_RESULTS * 4,
                    include_metadata=True,
                    namespace=namespace,
                )
                matches = res.get("matches", []) if isinstance(res, dict) else getattr(res, "matches", []) or []
                normalized = []
                for m in matches:
                    md = m.get("metadata", {}) if isinstance(m, dict) else getattr(m, "metadata", {}) or {}
                    score = m.get("score", 0.0) if isinstance(m, dict) else getattr(m, "score", 0.0)
                    text = str((md or {}).get("text", ""))
                    doc = Document(page_content=text, metadata=dict(md or {}))
                    normalized.append((doc, float(score or 0.0)))
                normalized.sort(key=lambda x: x[1], reverse=True)
        except Exception as exc:
            return {
                "found": False,
                "results": [],
                "error": f"Help center unavailable: {exc}",
            }

        if not normalized or float(normalized[0][1]) < self.min_score:
            return {"found": False, "results": [], "error": None}

        results: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str]] = set()
        for document, score in normalized:
            metadata = document.metadata or {}
            title = str(metadata.get("title", ""))
            heading = str(metadata.get("heading", ""))
            source = str(
                metadata.get("source")
                or (f"{title} › {heading}" if title and heading else title or heading)
            )
            key = (document.page_content, source, str(metadata.get("file", "")))
            if key in seen:
                continue
            seen.add(key)
            results.append(
                {
                    "text": document.page_content,
                    "source": source,
                    "file": str(metadata.get("file", "")),
                    "score": float(score),
                }
            )
            if len(results) == MAX_RESULTS:
                break
        return {"found": True, "results": results, "error": None}
