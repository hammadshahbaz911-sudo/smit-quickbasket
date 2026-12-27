"""Phase 2 setup tests (P4/P6 helpers and config factories)."""

from __future__ import annotations

import langchain_google_genai

from copilot.config import get_embeddings, get_vector_client
from tests.fakes import fake_embeddings, memory_vector_store


def test_P4_fake_embeddings_are_deterministic() -> None:
    emb = fake_embeddings(size=64)
    v1 = emb.embed_query("How much is delivery?")
    v2 = emb.embed_query("How much is delivery?")
    v3 = emb.embed_query("Where is my order?")

    assert len(v1) == 64
    assert v1 == v2
    assert v1 != v3


def test_P4_memory_vector_store_works_offline() -> None:
    emb = fake_embeddings(size=8)
    store = memory_vector_store(emb)
    store.add_documents([])
    assert store.similarity_search_with_score("hello", k=1) == []


def test_P3_config_vector_client_uses_pinecone(monkeypatch) -> None:
    captured = {}

    class FakePinecone:
        def __init__(self, api_key=None):
            captured["api_key"] = api_key

    import sys, types
    fake_mod = types.ModuleType("pinecone")
    fake_mod.Pinecone = FakePinecone
    monkeypatch.setitem(sys.modules, "pinecone", fake_mod)
    monkeypatch.setenv("PINECONE_API_KEY", "test-pinecone-key")

    client = get_vector_client()

    assert isinstance(client, FakePinecone)
    assert captured["api_key"] == "test-pinecone-key"


def test_P3_get_embeddings_uses_settings_without_task_type(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class _FakeEmbeddings:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setenv("EMBEDDING_DIM", "768")
    monkeypatch.setattr(
        langchain_google_genai, "GoogleGenerativeAIEmbeddings", _FakeEmbeddings
    )

    emb = get_embeddings()

    assert isinstance(emb, _FakeEmbeddings)
    assert captured == {
        "model": "gemini-embedding-001",
        "google_api_key": "test-key-not-real",
        "output_dimensionality": 768,
    }


def test_S4_get_model_uses_requesty_when_configured(monkeypatch) -> None:
    import sys, types
    from copilot.config import get_model

    captured: dict[str, object] = {}

    class _FakeChatOpenAI:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    fake_mod = types.ModuleType("langchain_openai")
    fake_mod.ChatOpenAI = _FakeChatOpenAI
    monkeypatch.setitem(sys.modules, "langchain_openai", fake_mod)
    monkeypatch.setenv("REQUESTY_API_KEY", "test-requesty-key")
    monkeypatch.setenv("REQUESTY_BASE_URL", "https://router.requesty.ai/v1")
    monkeypatch.setenv("MODEL", "google/gemma-4-31b-it")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    model = get_model()

    assert isinstance(model, _FakeChatOpenAI)
    assert captured["model"] == "google/gemma-4-31b-it"
    assert captured["api_key"] == "test-requesty-key"
    assert captured["base_url"] == "https://router.requesty.ai/v1"
    assert captured["max_retries"] == 2
    assert "temperature" not in captured
    assert "rate_limiter" in captured

