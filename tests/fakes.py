"""A fake chat model for tests (TECH-REQUIREMENTS S6).

Tests never call the real model. This one returns replies you script in advance:

    fake = FakeChatModel(replies=["Hello!", {"tool": "get_order", "args": {"order_id": "QB-1001"}}])

- a plain ``str`` reply  -> an AI message with that text
- a ``dict`` reply       -> an AI message that asks to call that tool
- a callable            -> called with the message list, returns one of the above

Every list of messages it receives is recorded in ``fake.received`` so tests can
check what the model saw (for example: a blocked message never reached it).

It supports ``bind_tools`` (required by LangChain's ``create_agent``) and
``with_structured_output`` for the triage bonus. It never touches the network.

Note: LangChain's own GenericFakeChatModel cannot call tools inside create_agent,
which is why this small model exists.
"""

from __future__ import annotations

from typing import Any, Callable, Sequence, Union

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ConfigDict, Field
from qdrant_client import QdrantClient

Reply = Union[str, dict[str, Any], Callable[[list[AnyMessage]], "str | dict[str, Any]"]]


def fake_embeddings() -> DeterministicFakeEmbedding:
    """LangChain's deterministic fake embeddings: same text, same 64 numbers (P4)."""
    return DeterministicFakeEmbedding(size=64)


def memory_qdrant() -> QdrantClient:
    """A Qdrant client that lives only in memory: no folder, no network, gone after the test (P4)."""
    return QdrantClient(":memory:")


def _make_ai_message(reply: str | dict[str, Any], index: int) -> AIMessage:
    """Turn one scripted reply into an AI message (text, or a tool call)."""
    if isinstance(reply, AIMessage):
        return reply
    if isinstance(reply, str):
        return AIMessage(content=reply)

    tool_name = reply.get("tool") or reply.get("name")
    if not tool_name:
        raise ValueError(f"Scripted tool reply needs a tool name: {reply!r}")
    args = reply.get("args", reply.get("inputs", {}))
    tool_call_id = reply.get("id") or f"call_{index}"
    return AIMessage(
        content=reply.get("content", ""),
        tool_calls=[{"name": tool_name, "args": args, "id": tool_call_id, "type": "tool_call"}],
    )


class FakeChatModel(BaseChatModel):
    """A scripted chat model: fixed answers, fast, free, the same every time."""

    replies: list[Any] = Field(default_factory=list)
    """The script. Each item: str, {"tool": ..., "args": ...}, or a callable(messages)."""

    structured_replies: list[Any] = Field(default_factory=list)
    """Scripted objects returned by with_structured_output() (triage bonus)."""

    received: list[list[AnyMessage]] = Field(default_factory=list)
    """Every list of messages the model was asked to answer, in order."""

    bound_tools: list[Any] = Field(default_factory=list)
    """The tools create_agent showed the model (R24): exactly the agent's five."""

    call_count: int = 0
    """How many times the model was called."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    # --- LangChain's two required pieces ---------------------------------
    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(
        self,
        messages: list[AnyMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.received.append(list(messages))
        self.call_count += 1

        if not self.replies:
            raise AssertionError(
                "FakeChatModel has no scripted reply left for this call. "
                f"Messages seen: {[m.type for m in messages]}"
            )

        reply = self.replies.pop(0)
        if callable(reply):
            reply = reply(messages)
        if isinstance(reply, ToolMessage):
            return ChatResult(generations=[ChatGeneration(message=reply)])
        return ChatResult(generations=[ChatGeneration(message=_make_ai_message(reply, self.call_count))])

    # --- What create_agent needs ------------------------------------------
    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "FakeChatModel":
        """create_agent calls this to show the model its tools. The fake accepts them."""
        self.bound_tools = list(tools)
        return self

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Callable[[], Any]:
        """Return the next scripted structured object (the triage bonus)."""

        def _parse() -> Any:
            if not self.structured_replies:
                raise AssertionError("FakeChatModel has no scripted structured reply left.")
            self.call_count += 1
            return self.structured_replies.pop(0)

        return _parse

    # --- convenient test helpers -------------------------------------------
    @property
    def last_messages(self) -> list[AnyMessage]:
        """The message list from the most recent call."""
        if not self.received:
            raise AssertionError("The fake model was never called.")
        return self.received[-1]

    @property
    def text_replies(self) -> list[str]:
        """The plain-text replies the model has given, so far."""
        return [
            m.content
            for batch in self.received
            for m in batch
            if isinstance(m, AIMessage) and isinstance(m.content, str)
        ]


class FlakyChatModel(FakeChatModel):
    """A fake that fails the first ``fail_times`` calls, then answers normally.

    The failure is a ``ConnectionError``, the same family of error as the real
    endpoint's "Server disconnected without sending a response". Used by the
    model-retry tests (MR-a): the agent must survive one failed attempt.
    """

    fail_times: int = 0
    """How many calls raise before the script runs."""

    failures: int = 0
    """How many calls have failed so far (tests assert this was retried)."""

    def _generate(
        self,
        messages: list[AnyMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        if self.fail_times > 0:
            self.fail_times -= 1
            self.failures += 1
            raise ConnectionError("simulated network disconnect")
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


def scripted_tool_call(tool_name: str, **args: Any) -> dict[str, Any]:
    """Shorthand for a scripted tool call: scripted_tool_call("get_order", order_id="QB-1001")."""
    return {"tool": tool_name, "args": args}
