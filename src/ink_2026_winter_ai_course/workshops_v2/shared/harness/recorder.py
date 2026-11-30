"""Record and replay model replies at the model boundary.

A recording maps one request (the messages, the tools, the settings) plus a run number to the
reply the live model gave. Offline, the same request gets the same reply back, so a recorded
run set replays with no key and no network. A request that was never recorded, for example
after you edit a prompt, raises NoRecording: offline covers the shipped runs, not your edits.

Each recorded reply carries its timing in `response_metadata`: `recorded_latency_s` (request to
full reply) and, when the model was streamed, `recorded_ttft_s` (request to the first chunk with
text; None if the reply has no text, for example a tool call alone).
"""

import hashlib
import json
import time
import warnings
from collections.abc import Sequence
from operator import itemgetter
from pathlib import Path
from typing import Any, Literal

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    message_chunk_to_message,
    messages_from_dict,
    messages_to_dict,
)
from langchain_core.output_parsers import JsonOutputParser, PydanticOutputParser
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableMap, RunnablePassthrough
from langchain_core.runnables.config import var_child_runnable_config
from langchain_core.utils.function_calling import convert_to_json_schema, convert_to_openai_tool
from langchain_core.utils.pydantic import is_basemodel_subclass
from pydantic import ConfigDict, Field

LATENCY_KEY = "recorded_latency_s"
TTFT_KEY = "recorded_ttft_s"


class NoRecording(Exception):
    """Offline mode has no recorded reply for this request."""


def _message_key(message: BaseMessage) -> dict[str, Any]:
    """The parts of a message that decide the next reply (no ids, usage, or timing)."""
    part: dict[str, Any] = {"type": message.type, "content": message.content}
    if isinstance(message, AIMessage) and message.tool_calls:
        part["tool_calls"] = [
            {"name": c["name"], "args": c["args"], "id": c["id"]} for c in message.tool_calls
        ]
    if tool_call_id := getattr(message, "tool_call_id", None):
        part["tool_call_id"] = tool_call_id
    return part


def request_key(messages: Sequence[BaseMessage], settings: dict[str, Any], run: int) -> str:
    """Return a stable key for one request on one run."""
    body = json.dumps(
        {"messages": [_message_key(m) for m in messages], "settings": settings},
        sort_keys=True,
        default=str,
    )
    return f"{hashlib.sha256(body.encode()).hexdigest()[:16]}/{run}"


class Recording:
    """Recorded replies in one JSON file: {"model": ..., "replies": {key: message}}."""

    def __init__(self, path: Path, model: str = "") -> None:
        self.path = path
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.model: str = data.get("model", model)
        self.replies: dict[str, dict[str, Any]] = data.get("replies", {})

    def get(self, key: str) -> AIMessage:
        if key not in self.replies:
            raise NoRecording(
                f"No recorded reply for this request ({key}) in {self.path.name}. "
                "Offline replays the shipped runs only; run live to try your own change."
            )
        message = messages_from_dict([self.replies[key]])[0]
        assert isinstance(message, AIMessage)
        return message

    def put(self, key: str, message: AIMessage) -> None:
        self.replies[key] = messages_to_dict([message])[0]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"model": self.model, "replies": dict(sorted(self.replies.items()))}
        self.path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


class RecordingModel(BaseChatModel):
    """A chat model that replays from a recording, or calls a live model and records it.

    With `live` set, every reply comes from the live model and is stored in `recording`.
    With `live` None, every reply comes from `recording`.
    With `stream_live` set, live replies are streamed so the time to first text is recorded too;
    the stored reply is the same whole message either way.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    recording: Recording
    live: BaseChatModel | None = None
    run: int = 0
    settings: dict[str, Any] = Field(default_factory=dict)  # extra key parts, e.g. the preset
    stream_live: bool = False  # live only: stream the reply and record the time to first text

    @property
    def _llm_type(self) -> str:
        return "recording"

    def bind_tools(self, tools: Sequence[Any], *, tool_choice: Any = None, **kwargs: Any):
        formatted = [convert_to_openai_tool(t) for t in tools]
        if tool_choice is not None:
            kwargs["tool_choice"] = tool_choice
        return self.bind(tools=formatted, **kwargs)

    def with_structured_output(  # type: ignore[override]
        self,
        schema: Any,
        *,
        method: Literal["function_calling", "json_schema"] = "function_calling",
        include_raw: bool = False,
        strict: bool | None = None,
        **kwargs: Any,
    ) -> Runnable[Any, Any]:
        """Return the model with replies parsed into `schema`.

        `method="json_schema"` sends the schema as a JSON-schema response format, the way
        ChatOpenRouter does, so it works on Sonnet 5.5 as well as Haiku 5.5. The default,
        `method="function_calling"`, forces a tool call (`tool_choice="any"`), which Sonnet 5.5
        rejects: use it with Haiku only.
        """
        if method == "function_calling":
            if strict is not None:
                raise ValueError('strict works with method="json_schema" only')
            return super().with_structured_output(schema, include_raw=include_raw, **kwargs)
        if method != "json_schema":
            raise ValueError(f'method must be "function_calling" or "json_schema", not {method!r}')
        if kwargs:
            raise ValueError(f"json_schema output takes no other arguments: {sorted(kwargs)}")
        json_schema = convert_to_json_schema(schema)
        spec: dict[str, Any] = {"name": json_schema.get("title", ""), "schema": json_schema}
        if strict is not None:
            spec["strict"] = strict
        model = self.bind(response_format={"type": "json_schema", "json_schema": spec})
        parser: Runnable[Any, Any] = (
            PydanticOutputParser(pydantic_object=schema)
            if isinstance(schema, type) and is_basemodel_subclass(schema)
            else JsonOutputParser()
        )
        if not include_raw:
            return model | parser
        parsed = RunnablePassthrough.assign(
            parsed=itemgetter("raw") | parser, parsing_error=lambda _: None
        ).with_fallbacks(
            [RunnablePassthrough.assign(parsed=lambda _: None)], exception_key="parsing_error"
        )
        return RunnableMap(raw=model) | parsed

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        key = request_key(messages, {**self.settings, **kwargs, "stop": stop}, self.run)
        if self.live is None:
            reply = self.recording.get(key)
        else:
            tools = kwargs.pop("tools", None)
            tool_choice = kwargs.pop("tool_choice", None)
            model: Any = self.live
            if tools:
                model = model.bind_tools(
                    tools, **({"tool_choice": tool_choice} if tool_choice else {})
                )
            if kwargs or stop:
                model = model.bind(**kwargs, **({"stop": stop} if stop else {}))
            # The inner call runs outside the caller's run context, so it inherits no callbacks
            # (a bound model would merge them back in) and a tracer sees this reply once. This
            # also drops the caller's tags and metadata, so a LangSmith trace of the inner call
            # is its own root, and a callback meant for the live model never fires.
            outer = var_child_runnable_config.set(None)
            try:
                started = time.perf_counter()
                if self.stream_live:
                    reply, ttft = _streamed(model, messages, started)
                else:
                    reply, ttft = model.invoke(messages), None
                reply.response_metadata[LATENCY_KEY] = round(time.perf_counter() - started, 3)
            finally:
                var_child_runnable_config.reset(outer)
            if self.stream_live:
                reply.response_metadata[TTFT_KEY] = ttft
            self.recording.put(key, reply)
        return ChatResult(generations=[ChatGeneration(message=reply)])


def _streamed(
    model: Any, messages: list[BaseMessage], started: float
) -> tuple[AIMessage, float | None]:
    """Stream one reply; return the whole message and the seconds to its first text chunk."""
    total: AIMessageChunk | None = None
    ttft = None
    for chunk in model.stream(messages):
        if ttft is None and chunk.text:
            ttft = round(time.perf_counter() - started, 3)
        total = chunk if total is None else total + chunk
    if total is None:
        raise RuntimeError("the live model streamed no chunks")
    reply = message_chunk_to_message(total)
    assert isinstance(reply, AIMessage)
    if reply.usage_metadata is None:
        warnings.warn(
            "the streamed reply has no token usage; give the live model stream_usage=True "
            "(ChatOpenRouter's default), or tokens and cost are recorded as 0",
            stacklevel=2,
        )
    return reply, ttft
