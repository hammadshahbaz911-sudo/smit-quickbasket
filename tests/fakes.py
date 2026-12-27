from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ConfigDict, Field


class FakeChatModel(BaseChatModel):
    """Fake chat model for tests: scripted replies, tool calls, no network.

    State (responses/calls) is shared between bind_tools copies so tests can
    read ``model.calls`` after an agent run.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    responses: list[Any] = Field(default_factory=list)
    structured_responses: list[Any] = Field(default_factory=list)
    calls: list[list[BaseMessage]] = Field(default_factory=list)
    tools: list[Any] = Field(default_factory=list)

    _state: dict[str, list[Any]]

    def __init__(
        self,
        responses: list[Any] | None = None,
        structured_responses: list[Any] | None = None,
        **kwargs: Any,
    ) -> None:
        state = kwargs.pop("_state", None)
        if state is None:
            state = {
                "responses": list(responses or []),
                "structured": list(structured_responses or []),
                "calls": [],
            }
        super().__init__(**kwargs)
        self._state = state
        self.responses = state["responses"]
        self.structured_responses = state["structured"]
        self.calls = state["calls"]

    @property
    def _llm_type(self) -> str:
        return "fake-chat-model"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        bound = FakeChatModel(_state=self._state)
        bound.tools = list(tools)
        return bound

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Any:
        parent = self

        class _Structured:
            def invoke(self, input: Any, config: Any = None, **kw: Any) -> Any:
                if isinstance(input, list):
                    parent.calls.append(list(input))
                else:
                    parent.calls.append([input])  # type: ignore[list-item]
                if not parent.structured_responses:
                    raise RuntimeError("FakeChatModel has no scripted structured responses left")
                return parent.structured_responses.pop(0)

            def __call__(self, input: Any, config: Any = None, **kw: Any) -> Any:
                return self.invoke(input, config, **kw)

        return _Structured()

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(list(messages))
        if not self.responses:
            raise RuntimeError("FakeChatModel has no scripted responses left")
        item = self.responses.pop(0)

        if isinstance(item, AIMessage):
            message = item
        elif isinstance(item, dict):
            content = item.get("content", "")
            tool_calls = item.get("tool_calls", [])
            message = AIMessage(content=content, tool_calls=tool_calls)
        elif isinstance(item, str):
            message = AIMessage(content=item)
        else:
            message = item

        return ChatResult(generations=[ChatGeneration(message=message)])


def fake_embeddings(size: int = 64) -> Any:
    """Return deterministic fake embeddings for offline tests (Phase 2 P4)."""
    try:
        from langchain_core.embeddings import DeterministicFakeEmbedding
    except Exception as e:  # pragma: no cover - dependency/import guard
        raise ImportError("DeterministicFakeEmbedding is unavailable in this environment.") from e
    return DeterministicFakeEmbedding(size=size)


class MemoryVectorStore:
    """Tiny in-memory vector store for offline knowledge tests."""

    def __init__(self, embeddings: Any) -> None:
        self.embeddings = embeddings
        self.docs: list[Any] = []
        self.vectors: list[list[float]] = []

    def clear(self) -> None:
        self.docs = []
        self.vectors = []

    def add_documents(self, documents: list[Any]) -> None:
        texts = [d.page_content for d in documents]
        vecs = self.embeddings.embed_documents(texts)
        for doc, vec in zip(documents, vecs):
            self.docs.append(doc)
            self.vectors.append([float(x) for x in vec])

    def similarity_search_with_score(self, query: str, k: int = 4) -> list[tuple[Any, float]]:
        q = [float(x) for x in self.embeddings.embed_query(query)]
        scored: list[tuple[Any, float]] = []
        for doc, vec in zip(self.docs, self.vectors):
            # cosine similarity
            dot = sum(a * b for a, b in zip(q, vec))
            nq = sum(a * a for a in q) ** 0.5
            nv = sum(b * b for b in vec) ** 0.5
            score = dot / (nq * nv) if nq and nv else 0.0
            scored.append((doc, float(score)))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:k]


def memory_vector_store(embeddings: Any | None = None) -> MemoryVectorStore:
    """Return an in-memory vector store for offline tests."""
    return MemoryVectorStore(embeddings or fake_embeddings(size=64))
