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
