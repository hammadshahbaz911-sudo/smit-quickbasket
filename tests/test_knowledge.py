"""Feature 4 tests: Help center knowledge base (K1-K8)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from langchain_core.documents import Document

from copilot import cli
from copilot.knowledge import HelpSearch, build_index, load_help_pages, split_pages
from tests.fakes import fake_embeddings, memory_vector_store


def test_K1_load_help_pages_one_document_per_md_with_file_and_title() -> None:
    pages = load_help_pages()

    assert len(pages) == 20
    assert all(isinstance(page, Document) for page in pages)
    refund = next(p for p in pages if p.metadata["file"] == "07-refund-policy.md")
    assert refund.metadata["title"] == "Refund policy"
    assert "Only delivered orders" in refund.page_content
    files = [p.metadata["file"] for p in pages]
    assert files == sorted(files)


def test_K2_split_pages_at_headings_with_800_char_limit_and_overlap() -> None:
    long_section = ("Fresh items must be checked carefully. " * 70).strip()
    pages = [
        Document(
            page_content=(
                "# Refund policy\n\n"
                "## Who can get a refund\n"
                "Only delivered orders can get a refund.\n\n"
                "## Long rules\n"
                f"{long_section}\n"
            ),
            metadata={"file": "07-refund-policy.md", "title": "Refund policy"},
        )
    ]

    chunks = split_pages(pages, max_chars=800)

    assert len(chunks) >= 4
    assert all(len(chunk.page_content) <= 800 for chunk in chunks)
    headings = [chunk.metadata["heading"] for chunk in chunks]
    assert "Who can get a refund" in headings
    assert "Long rules" in headings
    for chunk in chunks:
        assert chunk.metadata["file"] == "07-refund-policy.md"
        assert chunk.metadata["title"] == "Refund policy"
        assert chunk.metadata["heading"] in {
            "Who can get a refund",
            "Long rules",
        }
        assert chunk.metadata["source"] == (
            f"{chunk.metadata['title']} › {chunk.metadata['heading']}"
        )
    long_chunks = [c for c in chunks if c.metadata["heading"] == "Long rules"]
    assert len(long_chunks) >= 3
    # Consecutive chunks overlap slightly.
    assert long_chunks[0].page_content[-120:] in (
        long_chunks[0].page_content + long_chunks[1].page_content
    )
    assert long_chunks[0].page_content[-40:] in long_chunks[1].page_content


def test_K2_split_real_help_pages_keep_source_and_size() -> None:
    chunks = split_pages(load_help_pages(), max_chars=800)

    assert len(chunks) >= 20
    assert all(len(chunk.page_content) <= 800 for chunk in chunks)
    assert all("›" in chunk.metadata["source"] for chunk in chunks)
    sample = next(
        c
        for c in chunks
        if c.metadata["file"] == "03-delivery-times-and-fees.md"
        and c.metadata["heading"] == "Delivery fee"
    )
    assert sample.metadata["title"] == "Delivery times and fees"
    assert sample.metadata["source"] == "Delivery times and fees › Delivery fee"


def test_K3_same_embeddings_used_for_index_and_search() -> None:
    emb = fake_embeddings(size=64)
    client = memory_vector_store(emb)
    counts = build_index(client, emb, collection="help_k3")
    search = HelpSearch(client, emb, collection="help_k3", min_score=0.6)

    pages = load_help_pages()
    chunks = split_pages(pages)
    exact = next(c for c in chunks if "The delivery fee is Rs 150 per order" in c.page_content)
    result = search.search(exact.page_content)

    assert counts["pages"] == 20
    assert result["found"] is True
    assert result["results"][0]["score"] > 0.95
    assert result["results"][0]["file"] == "03-delivery-times-and-fees.md"


def test_K4_index_stored_in_configured_collection() -> None:
    emb = fake_embeddings(size=64)
    client = memory_vector_store(emb)
    chunks = split_pages(load_help_pages())

    counts = build_index(client, emb, collection="custom_help", folder="data/help")

    assert counts["chunks"] == len(chunks)
    assert len(client.docs) == len(chunks)
    assert len(client.vectors[0]) == 64


def test_K5_rebuild_twice_prints_counts_and_has_no_duplicates(capsys: pytest.CaptureFixture[str]) -> None:
    emb = fake_embeddings(size=64)
    client = memory_vector_store(emb)

    first = build_index(client, emb, collection="help_k5")
    first_points = len(client.docs)
    second = build_index(client, emb, collection="help_k5")
    second_points = len(client.docs)
    output = capsys.readouterr().out

    assert first == second
    assert first_points == second_points == second["chunks"]
    assert str(first["pages"]) in output
    assert str(first["chunks"]) in output


def test_K6_search_returns_top3_best_first_with_source_file_and_score() -> None:
    emb = fake_embeddings(size=64)
    client = memory_vector_store(emb)
    build_index(client, emb, collection="help_k6")
    search = HelpSearch(client, emb, collection="help_k6", min_score=0.6)

    chunks = split_pages(load_help_pages())
    exact = next(c for c in chunks if "The delivery fee is Rs 150 per order" in c.page_content)
    result = search.search(exact.page_content)

    assert result["found"] is True
    assert result["error"] is None
    assert 1 <= len(result["results"]) <= 3
    scores = [item["score"] for item in result["results"]]
    assert scores == sorted(scores, reverse=True)
    for item in result["results"]:
        assert set(item) == {"text", "source", "file", "score"}
        assert "›" in item["source"]
        assert isinstance(item["text"], str) and item["text"]
    assert result["results"][0]["file"] == "03-delivery-times-and-fees.md"


def test_K6_search_returns_distinct_chunks() -> None:
    emb = fake_embeddings(size=64)
    client = memory_vector_store(emb)
    build_index(client, emb, collection="help_k6_distinct")
    search = HelpSearch(client, emb, collection="help_k6_distinct", min_score=0.1)

    chunks = split_pages(load_help_pages())
    exact = next(c for c in chunks if "The delivery fee is Rs 150 per order" in c.page_content)
    result = search.search(exact.page_content)

    assert result["found"] is True
    assert len(result["results"]) == 3
    keys = [
        (item["text"], item["source"], item["file"]) for item in result["results"]
    ]
    assert len(set(keys)) == 3


def test_K7_below_min_score_returns_not_found() -> None:
    emb = fake_embeddings(size=64)
    client = memory_vector_store(emb)
    build_index(client, emb, collection="help_k7")
    search = HelpSearch(client, emb, collection="help_k7", min_score=0.9999)

    result = search.search("completely unrelated quantum physics question")

    assert result == {"found": False, "results": [], "error": None}


def test_K8_vector_store_failure_returns_clear_error_without_crash() -> None:
    class BrokenClient:
        def similarity_search_with_score(self, *args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("Pinecone is down")

    search = HelpSearch(
        BrokenClient(),  # type: ignore[arg-type]
        fake_embeddings(size=64),
        collection="help_k8",
        min_score=0.6,
    )

    result = search.search("How much is delivery?")

    assert result["found"] is False
    assert result["results"] == []
    assert isinstance(result["error"], str) and "Help center unavailable" in result["error"]


def test_K5_cli_rebuild_index_prints_counts_with_fakes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    import copilot.config as config

    monkeypatch.setattr(config, "get_embeddings", lambda: fake_embeddings(size=64))
    monkeypatch.setattr(config, "get_vector_client", lambda: memory_vector_store(fake_embeddings(size=64)))
    monkeypatch.setenv("PINECONE_INDEX", "help-cli")
    monkeypatch.setenv("MIN_SCORE", "0.6")

    code = cli.main(["rebuild-index"])
    output = capsys.readouterr().out

    assert code == 0
    assert "pages" in output and "chunks" in output
