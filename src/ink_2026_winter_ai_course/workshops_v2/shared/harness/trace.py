"""A local tracer: one JSON Lines file per run, written as the run goes. No account needed."""

import json
import time
from pathlib import Path
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage
from langchain_core.outputs import LLMResult

from ink_2026_winter_ai_course.workshops_v2.shared.harness.recorder import LATENCY_KEY, TTFT_KEY


def usage_of(message: AIMessage) -> dict[str, Any]:
    """Tokens, cost, latency, and time to first text of one model reply, from its metadata."""
    usage = message.usage_metadata or {}
    inputs = usage.get("input_token_details") or {}
    outputs = usage.get("output_token_details") or {}
    meta = message.response_metadata or {}
    return {
        "input_tokens": usage.get("input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "cache_read": inputs.get("cache_read", 0),
        "cache_write": inputs.get("cache_creation", 0),
        "reasoning": outputs.get("reasoning", 0),
        "cost": meta.get("cost") or 0.0,
        "latency_s": meta.get(LATENCY_KEY, 0.0),
        "ttft_s": meta.get(TTFT_KEY),  # None: not streamed, or no text in this reply
        "finish_reason": meta.get("finish_reason"),
    }


class Tracer(BaseCallbackHandler):
    """Write each model call and tool call of one run to a JSON Lines file."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.events: list[dict[str, Any]] = []
        self._started: dict[UUID, float] = {}
        self._pending_name: str | None = None
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")

    def _emit(self, event: dict[str, Any]) -> None:
        self.events.append(event)
        if self.path:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(event, default=str) + "\n")

    def on_chat_model_start(self, serialized, messages, *, run_id: UUID, **kwargs: Any) -> None:
        self._started[run_id] = time.perf_counter()

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        message = response.generations[0][0].message  # type: ignore[attr-defined]
        assert isinstance(message, AIMessage)
        self._emit(
            {
                "event": "model",
                **usage_of(message),
                "tool_calls": [{"name": c["name"], "args": c["args"]} for c in message.tool_calls],
                "text": message.text,
            }
        )

    def on_tool_start(self, serialized, input_str: str, *, run_id: UUID, **kwargs: Any) -> None:
        self._started[run_id] = time.perf_counter()
        self._pending_name = (serialized or {}).get("name") or kwargs.get("name")

    def on_tool_end(self, output: Any, *, run_id: UUID, **kwargs: Any) -> None:
        content = getattr(output, "content", output)
        self._emit(
            {
                "event": "tool",
                "name": getattr(output, "name", None) or self._pending_name,
                "output": str(content)[:2000],
                "seconds": round(time.perf_counter() - self._started.pop(run_id, 0), 3),
            }
        )

    def on_tool_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        self._emit({"event": "tool_error", "name": self._pending_name, "error": repr(error)})
