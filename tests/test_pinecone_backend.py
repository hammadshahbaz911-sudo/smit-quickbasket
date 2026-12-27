"""Offline tests for the Pinecone production code path (K3-K8).

These tests use a fake Pinecone client only. They never call Pinecone Cloud
or Gemini, matching the Phase 2 offline-testing rule.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from copilot.knowledge import HelpSearch, build_index, split_pages, load_help_pages
from tests.fakes import fake_embeddings


class FakeIndex:
    """Minimal in-memory stand-in for a Pinecone index handle."""

    def __init__(self) -> None:
        self.vectors: dict[str, dict[str, Any]] = {}
        self.delete_all_calls: list[str] = []
        self.upsert_calls: int = 0

    def describe_index_stats(self) -> dict[str, Any]:
        by_ns: dict[str, dict[str, int]] = {}
        for item in self.vectors.values():
            ns = item["namespace"]
            by_ns.setdefault(ns, {"vector_count": 0})
            by_ns[ns]["vector_count"] += 1
        return {"namespaces": by_ns}

    def delete(self, delete_all: bool = False, namespace: str = "") -> None:
        if not delete_all:
            return
        self.delete_all_calls.append(namespace)
        self.vectors = {
            key: item for key, item in self.vectors.items() if item["namespace"] != namespace
        }

    def upsert(self, vectors: list[dict[str, Any]], namespace: str = "") -> dict[str, int]:
        self.upsert_calls += 1
        for item in vectors:
            self.vectors[item["id"]] = {**item, "namespace": namespace}
        return {"upserted_count": len(vectors)}

    def query(
        self,
        vector: list[float],
        top_k: int = 3,
        include_metadata: bool = True,
        namespace: str = "",
    ) -> dict[str, Any]:
        scored: list[dict[str, Any]] = []
        for item in self.vectors.values():
            if item["namespace"] != namespace:
                continue
            other = item["values"]
            dot = sum(a * b for a, b in zip(vector, other))
            na = sum(a * a for a in vector) ** 0.5
            nb = sum(b * b for b in other) ** 0.5
            score = dot / (na * nb) if na and nb else 0.0
            scored.append(
                {"id": item["id"], "score": float(score), "metadata": item["metadata"]}
            )
        scored.sort(key=lambda m: m["score"], reverse=True)
        return {"matches": scored[:top_k]}


class FakePinecone:
    """Minimal in-memory stand-in for the Pinecone SDK client."""

    def __init__(self, existing: list[str] | None = None) -> None:
        self.indexes: dict[str, dict[str, Any]] = {
            name: {"dimension": 64, "metric": "cosine", "ready": True}
            for name in (existing or [])
        }
        self.create_calls: list[dict[str, Any]] = []
        self.index_handles: dict[str, FakeIndex] = {}

    def list_indexes(self) -> Any:
        return [SimpleNamespace(name=name) for name in self.indexes]

    def has_index(self, name: str) -> bool:
        return name in self.indexes

    def create_index(self, name: str, dimension: int, metric: str, spec: Any) -> None:
        self.create_calls.append(
            {
                "name": name,
                "dimension": dimension,
                "metric": metric,
                "cloud": getattr(spec, "cloud", None),
                "region": getattr(spec, "region", None),
            }
        )
        self.indexes[name] = {"dimension": dimension, "metric": metric, "ready": True}

    def describe_index(self, name: str) -> Any:
        info = self.indexes[name]
        return SimpleNamespace(status=SimpleNamespace(ready=info["ready"]))

    def Index(self, name: str | None = None, host: str | None = None) -> FakeIndex:
        key = host or name or ""
        if key not in self.index_handles:
            self.index_handles[key] = FakeIndex()
        return self.index_handles[key]


def test_K4_pinecone_index_auto_created_with_embedding_dimension(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PINECONE_HOST", raising=False)
    monkeypatch.delenv("PINECONE_NAMESPACE", raising=False)
    monkeypatch.setenv("PINECONE_CLOUD", "aws")
    monkeypatch.setenv("PINECONE_REGION", "us-east-1")
    client = FakePinecone()
    emb = fake_embeddings(size=64)

    build_index(client, emb, collection="quickbasket-help")

    assert len(client.create_calls) == 1
    assert client.create_calls[0] == {
        "name": "quickbasket-help",
        "dimension": 64,
        "metric": "cosine",
        "cloud": "aws",
        "region": "us-east-1",
    }
    assert len(client.Index("quickbasket-help").vectors) == 53


def test_K4_existing_pinecone_index_is_not_recreated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PINECONE_HOST", raising=False)
    client = FakePinecone(existing=["quickbasket-help"])
    emb = fake_embeddings(size=64)

    build_index(client, emb, collection="quickbasket-help")

    assert client.create_calls == []


def test_K4_pinecone_index_ready_timeout_fails_clearly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PINECONE_HOST", raising=False)
    monkeypatch.delenv("PINECONE_NAMESPACE", raising=False)

    client = FakePinecone()
    client.indexes["quickbasket-help"] = {
        "dimension": 64,
        "metric": "cosine",
        "ready": False,
    }
    client.indexes["quickbasket-help"]["ready"] = False
    client.create_calls.clear()
    client.indexes.pop("quickbasket-help")
    client.create_index = lambda *args, **kwargs: client.indexes.__setitem__(
        "quickbasket-help",
        {"dimension": 64, "metric": "cosine", "ready": False},
    )
    monkeypatch.setattr("copilot.knowledge.time.sleep", lambda _seconds: None)

    with pytest.raises(RuntimeError, match="did not become ready"):
        build_index(client, fake_embeddings(size=64), collection="quickbasket-help")


def test_K5_pinecone_rebuild_twice_has_no_duplicates_and_respects_namespace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PINECONE_HOST", raising=False)
    monkeypatch.setenv("PINECONE_NAMESPACE", "help-test")
    client = FakePinecone(existing=["help-index"])
    emb = fake_embeddings(size=64)

    first = build_index(client, emb, collection="help-index")
    index = client.Index("help-index")
    first_count = len(index.vectors)
    second = build_index(client, emb, collection="help-index")
    second_count = len(index.vectors)

    assert first == second
    assert first_count == second_count == second["chunks"] == 53
    assert index.delete_all_calls == ["help-test"]
    assert all(item["namespace"] == "help-test" for item in index.vectors.values())


def test_K6_pinecone_search_returns_top3_best_first_with_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PINECONE_HOST", raising=False)
    monkeypatch.delenv("PINECONE_NAMESPACE", raising=False)
    client = FakePinecone(existing=["help-k6"])
    emb = fake_embeddings(size=64)
    build_index(client, emb, collection="help-k6")
    search = HelpSearch(client, emb, collection="help-k6", min_score=0.6)

    exact = next(
        c for c in split_pages(load_help_pages())
        if "The delivery fee is Rs 150 per order" in c.page_content
    )
    result = search.search(exact.page_content)

    assert result["found"] is True
    assert result["error"] is None
    assert 1 <= len(result["results"]) <= 3
    scores = [item["score"] for item in result["results"]]
    assert scores == sorted(scores, reverse=True)
    assert result["results"][0]["file"] == "03-delivery-times-and-fees.md"
    for item in result["results"]:
        assert set(item) == {"text", "source", "file", "score"}
        assert chr(0x203a) in item["source"]


def test_K5_embed_quota_429_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    from copilot import knowledge

    sleeps: list[float] = []
    monkeypatch.setattr(knowledge.time, "sleep", lambda s: sleeps.append(s))
    attempts: list[int] = []

    class QuotaEmbeddings:
        def embed_query(self, text: str) -> list[float]:
            return [0.1] * 64

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            attempts.append(1)
            if len(attempts) == 1:
                raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
            return [[0.2] * 64 for _ in texts]

    client = FakePinecone(existing=["quota-index"])
    build_index(client, QuotaEmbeddings(), collection="quota-index")

    assert len(attempts) == 2
    assert sleeps == [20]
    assert len(client.Index("quota-index").vectors) == 53


def test_K8_pinecone_query_error_returns_clear_error_without_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PINECONE_HOST", raising=False)

    class BrokenPinecone(FakePinecone):
        def Index(self, name: str | None = None, host: str | None = None) -> Any:
            class BrokenIndex:
                def query(self, *args: Any, **kwargs: Any) -> Any:
                    raise RuntimeError("Pinecone is down")

            return BrokenIndex()

    search = HelpSearch(
        BrokenPinecone(existing=["help-k8"]),
        fake_embeddings(size=64),
        collection="help-k8",
        min_score=0.6,
    )

    result = search.search("How much is delivery?")

    assert result["found"] is False
    assert result["results"] == []
    assert "Help center unavailable" in (result["error"] or "")
