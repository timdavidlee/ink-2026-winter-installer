"""The "Try the application" page (apps/lessons_v2/try.html): talk to a lab's application as it
is on day one, before you change anything, so you know what you are about to work on.

Each lab in LABS has a `_try.py` beside its `_plumbing.py`. It gives:

    info()                      what the page shows: the scenario, who you can be, the lab's own
                                requests, the tools, the system prompt
    open_chat(who, case)        a Chat with the lab's day-one agent (chat labs)
    turns(case)                 the messages of one of the lab's own requests (chat labs)
    who_of(case)                who sends that request (chat labs)
    run(text, case)             one record through the pipelines (record labs: Decision Extract)

One of the lab's own requests replays its recorded run: no key, no network call, no cost. A
message you type yourself is a live model call on your OpenRouter key. Nothing here is saved:
live replies never go into the lab's recordings.

The lesson site (workshops/lab_status.py) serves this through /api/try. It imports a lab's
code only when its page is first opened.
"""

import importlib
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CeilingReached,
    LabModel,
    NoRecording,
    usage_of,
)

PACKAGE = "ink_2026_winter_ai_course.workshops_v2"
# The labs with a page, in course order: folder name -> title.
LABS = {
    "agent_anatomy_101": "Agent Anatomy 101",
    "agent_optimization": "Agent Optimization",
    "hallucination": "Hallucination",
    "mcp": "MCP",
    "eval_hillclimbing": "Eval Hillclimbing",
    "decision_extract": "Decision, Extract, and Other LLMs",
}
# Conversations kept in memory; the oldest is dropped first. One participant uses one or two at a
# time, and an Agent Optimization conversation holds its own copy of the claims database (about
# 30 MB), so keep this small.
MAX_SESSIONS = 6
MAX_TEXT = 6000  # the longest message or record the page may send
OUTPUT_LIMIT = 4000  # characters of one tool result shown on the page

NEEDS_KEY = (
    "A message you type runs live and needs your OpenRouter key. Put OPENROUTER_API_KEY=sk-or-... "
    "in .env at the repository root, then send it again. The lab's own requests need no key."
)


class TryError(Exception):
    """Something the page shows as a message: `kind` is needs_key, no_recording, ceiling, or error."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


def live_or_needs_key(make: Callable[[], BaseChatModel]) -> BaseChatModel:
    """Return the live model, or tell the page that it needs a key."""
    try:
        return make()
    except RuntimeError as e:  # get_api_key(): no key in the environment or .env
        raise TryError("needs_key", NEEDS_KEY) from e


def _first_message(text: str, first: bool) -> str:
    return text


@dataclass
class Chat:
    """One conversation with a lab's agent. `model` is the agent's LabModel: each message sets
    whether it replays the recording or calls the live model."""

    agent: Any  # anything with .invoke({"messages": [...]}, config=...)
    model: LabModel
    make_live: Callable[[], BaseChatModel]
    wrap: Callable[[str, bool], str] = _first_message  # (text, is the first message) -> as sent
    config: dict[str, Any] = field(default_factory=dict)  # extra invoke config, if any
    scope: Callable[[], AbstractContextManager[Any]] = nullcontext  # set up around each message
    changes: Callable[[], list[str]] | None = None  # everything the agent has written so far
    messages: list[BaseMessage] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)
    _live: BaseChatModel | None = None
    _shown: int = 0  # how many of the agent's changes earlier messages already reported

    def say(self, text: str, live: bool) -> dict[str, Any]:
        """Send one message and return what happened: the tool calls, the reply, and the bill."""
        with self.lock:
            if live and self._live is None:
                self._live = live_or_needs_key(self.make_live)
            self.model.live = self._live if live else None
            self.model.calls = 0
            sent = self.wrap(text, not self.messages)
            asked = [*self.messages, HumanMessage(sent)]
            # Every message sends the whole conversation on a thread of its own, so an agent with
            # a checkpointer keeps nothing from a message that failed part-way.
            config = {**self.config, "configurable": {"thread_id": uuid.uuid4().hex}}
            try:
                with self.scope():
                    result = self.agent.invoke({"messages": asked}, config=config)
            except NoRecording as e:
                raise TryError("no_recording", str(e)) from e
            except CeilingReached as e:
                raise TryError(
                    "ceiling", f"Stopped by the ceiling: {e}. The agent did not finish."
                ) from e
            except TryError:
                raise
            except Exception as e:
                raise TryError("error", f"{type(e).__name__}: {str(e)[:600]}") from e
            self.messages = list(result["messages"])
            new = self.messages[len(asked) :]
            out = exchange(text, sent, new, live)
            if self.changes is not None:
                written = self.changes()
                out["changes"], self._shown = written[self._shown :], len(written)
            return out


def exchange(text: str, sent: str, new: list[BaseMessage], live: bool) -> dict[str, Any]:
    """One message and everything the agent did with it, as the page draws it."""
    steps: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    replies = [m for m in new if isinstance(m, AIMessage)]
    for m in new:
        if isinstance(m, AIMessage):
            if m.text and m.tool_calls:  # words before a tool call, not the final reply
                steps.append({"kind": "text", "text": m.text})
            for call in m.tool_calls:
                step = {"kind": "tool", "name": call["name"], "args": call["args"], "output": None}
                by_id[str(call["id"])] = step
                steps.append(step)
        elif isinstance(m, ToolMessage) and (step := by_id.get(str(m.tool_call_id))) is not None:
            step["output"] = str(m.content)[:OUTPUT_LIMIT]
            step["failed"] = m.status == "error"
    usage = [usage_of(m) for m in replies]
    return {
        "you": text,
        "sent": sent,
        "steps": steps,
        "reply": replies[-1].text if replies else "",
        "stats": {
            "live": live,
            "model_calls": len(replies),
            "input_tokens": sum(u["input_tokens"] for u in usage),
            "output_tokens": sum(u["output_tokens"] for u in usage),
            "cost": round(sum(u["cost"] for u in usage), 6),
            "seconds": round(sum(u["latency_s"] or 0.0 for u in usage), 1),
        },
    }


def tool_rows(tools: list[Any]) -> list[dict[str, str]]:
    """Each tool's name and description, for the page's tool list."""
    return [{"name": t.name, "description": " ".join((t.description or "").split())} for t in tools]


# --- What the lesson site calls -----------------------------------------------------------------

_SESSIONS: OrderedDict[str, tuple[str, str | None, Chat]] = OrderedDict()
_SESSIONS_LOCK = threading.Lock()


def adapter(lab: str) -> Any:
    """The lab's _try module. KeyError for a lab with no page."""
    if lab not in LABS:
        raise KeyError(lab)
    return importlib.import_module(f"{PACKAGE}.{lab}._try")


def labs() -> list[dict[str, str]]:
    """The labs with a page: name and title. No lab's code is imported for this."""
    return [{"lab": name, "title": title} for name, title in LABS.items()]


def info(lab: str) -> dict[str, Any]:
    """What the page shows before any message is sent."""
    return {"lab": lab, "title": LABS[lab], **adapter(lab).info()}


def _keep(session: str, lab: str, who: str | None, chat: Chat) -> None:
    with _SESSIONS_LOCK:
        _SESSIONS[session] = (lab, who, chat)
        _SESSIONS.move_to_end(session)
        while len(_SESSIONS) > MAX_SESSIONS:
            _SESSIONS.popitem(last=False)


def say(lab: str, body: dict[str, Any]) -> dict[str, Any]:
    """Answer the page's POST for a chat lab.

    {"case": id} starts a new conversation and replays one of the lab's own requests.
    {"text": ..., "who": ..., "session": ...} sends your own message, live, in the conversation
    `session` (a new one if it is missing or was dropped).
    """
    mod = adapter(lab)
    case, who = body.get("case"), body.get("who")
    if case:
        try:
            turns = mod.turns(str(case))
        except KeyError:
            raise TryError("error", f"No request {case!r} in this lab.") from None
        chat = mod.open_chat(who=None, case=str(case))
        session = uuid.uuid4().hex
        exchanges = [chat.say(turn, live=False) for turn in turns]
        _keep(session, lab, mod.who_of(str(case)), chat)
        return {"session": session, "exchanges": exchanges}
    text = str(body.get("text") or "").strip()
    if not text:
        raise TryError("error", "Type a message first.")
    if len(text) > MAX_TEXT:
        raise TryError("error", f"That message is longer than {MAX_TEXT:,} characters.")
    session = str(body.get("session") or "")
    with _SESSIONS_LOCK:
        kept = _SESSIONS.get(session)
    if kept and kept[0] == lab and (who is None or kept[1] == who):
        who, chat = kept[1], kept[2]
    else:
        session, chat = uuid.uuid4().hex, mod.open_chat(who=who, case=None)
    out = chat.say(text, live=True)
    _keep(session, lab, who, chat)
    return {"session": session, "exchanges": [out]}


def post(lab: str, body: dict[str, Any]) -> dict[str, Any]:
    """Answer the page's POST: a message for a chat lab, a record for a record lab."""
    return run(lab, body) if hasattr(adapter(lab), "run") else say(lab, body)


def run(lab: str, body: dict[str, Any]) -> dict[str, Any]:
    """Answer the page's POST for a record lab: one record through the lab's pipelines."""
    text = str(body.get("text") or "").strip()
    if not text:
        raise TryError("error", "The record is empty.")
    if len(text) > MAX_TEXT:
        raise TryError("error", f"That record is longer than {MAX_TEXT:,} characters.")
    return adapter(lab).run(text, body.get("case"))
