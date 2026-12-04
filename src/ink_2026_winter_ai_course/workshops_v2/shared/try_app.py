"""The "Try the application" page (apps/lessons_v2/try.html): talk to a lab's application as it
is on day one, before you change anything, so you know what you are about to work on.

Each lab in LABS or FLOW_LABS has a `_try.py` beside its `_plumbing.py`. It gives:

    info()                      what the page shows: the scenario, who you can be, the lab's own
                                requests, the tools, the system prompt
    open_chat(who, case)        a Chat with the lab's day-one agent (chat labs); a Chat may `pick`
                                the agent again before each message, such as the one in your own
                                file, and light the path it took on the diagram
    turns(case)                 the messages of one of the lab's own requests (chat labs)
    who_of(case)                who sends that request (chat labs)
    run(text, case)             one record through the pipelines (record labs: Decision Extract)
    graphs(module)              optional: each agent or flow in your own file (GRAPH_FILE), as a
                                function that builds it (or returns its nodes and edges); the
                                page draws it and redraws it each time you save the file (or a
                                module in ALSO_READ)
    levers(module)              optional: what your file changed against the lab's start, shown
                                under the diagram (Eval Hillclimbing)
    text_of(case), run_flow(module, flow, text)
                                one request through one flow of your file, live (flow labs:
                                Agent Flows, Eval Hillclimbing)
    who_of(case)                a flow lab with patients: who sends that request; run_flow then
                                also gets who=, the sender the page picked or the case's own
    post(body), catalog()       the page's POST and the servers' tools, both its own (MCP: every
                                message live, with each HTTP request to an MCP server)

On a chat page, one of the lab's own requests replays its recorded run: no key, no network call,
no cost. A message you type yourself is a live model call on your OpenRouter key. On a flow page
every run is live, since it runs your own file. Nothing here is saved: live replies never go
into the lab's recordings.

The lesson site (workshops/lab_status.py) serves this through /api/try, and the diagram through
/api/try/<lab>/graph. It imports a lab's code only when its page is first opened.
"""

import importlib
import importlib.util
import sys
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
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
    "decision_extract": "Decision, Extract, and Other LLMs",
}
# Labs whose page runs your own file, live, one request through one flow, beside its diagram.
FLOW_LABS = {
    "eval_hillclimbing": "Eval Hillclimbing",
    "agent_flows": "Agent Flows",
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
class Pick:
    """The agent that answers one message, when a Chat picks it again before each message."""

    agent: Any  # anything with .stream and .invoke, as a compiled LangGraph graph has
    by: str  # who answered, shown with the reply: "your framework.py's agent"
    flow: str | None = None  # the diagram it is drawn on (a name from graphs()), to light its path
    nodes: frozenset[str] = frozenset()  # that diagram's nodes: the path counts only these
    no_recording: str = ""  # added to a replay's "no recording" message


def traced(
    agent: Any, inputs: dict[str, Any], config: dict[str, Any], nodes: frozenset[str]
) -> tuple[dict[str, Any], list[str]]:
    """Run a compiled graph and return its last state and the nodes it went through, in order.

    A node one level inside another is named `outer:inner`, as the diagram names it; deeper
    steps count as the node they are inside. Back-to-back updates of one node are one visit: the
    tools node reports once per tool call it runs."""
    state: dict[str, Any] = {}
    path: list[str] = []
    for namespace, kind, chunk in agent.stream(
        inputs, config=config, stream_mode=["updates", "values"], subgraphs=True
    ):
        if kind == "values" and not namespace:
            state = chunk
        elif kind == "updates":
            for node in chunk:
                name = ":".join([*(part.split(":")[0] for part in namespace), node][:2])
                if name in nodes and (not path or path[-1] != name):
                    path.append(name)
    return state, path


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
    pick: Callable[[], Pick] | None = None  # the agent for each message, in place of `agent`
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
            picked = self.pick() if self.pick else None
            path: list[str] = []
            try:
                with self.scope():
                    if picked and picked.flow:
                        result, path = traced(
                            picked.agent, {"messages": asked}, config, picked.nodes
                        )
                    else:
                        agent = picked.agent if picked else self.agent
                        result = agent.invoke({"messages": asked}, config=config)
            except NoRecording as e:
                hint = f" {picked.no_recording}" if picked and picked.no_recording else ""
                raise TryError("no_recording", f"{e}{hint}") from e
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
            if picked:
                out["by"] = picked.by
                if picked.flow:
                    out["flow"], out["path"] = picked.flow, path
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
    if lab not in LABS and lab not in FLOW_LABS:
        raise KeyError(lab)
    return importlib.import_module(f"{PACKAGE}.{lab}._try")


def labs() -> list[dict[str, str]]:
    """The labs with a page: name and title. No lab's code is imported for this."""
    return [{"lab": name, "title": title} for name, title in {**LABS, **FLOW_LABS}.items()]


def info(lab: str) -> dict[str, Any]:
    """What the page shows before any message is sent."""
    mod = adapter(lab)
    out = {"lab": lab, "title": LABS.get(lab) or FLOW_LABS[lab], **mod.info()}
    if hasattr(mod, "graphs"):
        out["graph_file"] = f"{lab}/{mod.GRAPH_FILE}"
    return out


# --- The live diagram of your own file ----------------------------------------------------------

_GRAPHS: dict[str, tuple[str, dict[str, Any]]] = {}  # lab -> (the files' version, its diagram)
_GRAPHS_LOCK = threading.Lock()


def _shape(compiled: Any) -> dict[str, Any]:
    """A compiled LangGraph graph as the page draws it: its nodes, and its edges in order.

    A node that is itself a graph (the cascade's fallback) is opened one level, as
    `fallback:try_small`; its own start and end markers are left out and joined through."""
    g = compiled.get_graph(xray=1)
    nodes = list(g.nodes)
    edges = [
        {"from": e.source, "to": e.target, "maybe": e.conditional, "label": str(e.data or "")}
        for e in g.edges
    ]
    for inner in [n for n in nodes if ":" in n and n.rsplit(":", 1)[1] in ("__start__", "__end__")]:
        into = [e for e in edges if e["to"] == inner]
        out = [e for e in edges if e["from"] == inner]
        edges = [e for e in edges if inner not in (e["from"], e["to"])]
        for a in into:
            for b in out:
                edges.append(
                    {
                        "from": a["from"],
                        "to": b["to"],
                        "maybe": a["maybe"] or b["maybe"],
                        "label": a["label"] or b["label"],
                    }
                )
        nodes.remove(inner)
    return {"nodes": nodes, "edges": edges}


def _load(lab: str, path: Path) -> ModuleType:
    """Import your file fresh, under a name of its own, so the lab's own modules stay as they are."""
    name = f"_try_graph_{lab}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # Pydantic models in the file look their module up here
    spec.loader.exec_module(module)
    return module


_OWN: dict[str, tuple[str, ModuleType | Exception]] = {}  # lab -> (version, your file, or why)


def _version(mod: Any) -> str:
    """When your file, or a lab module it reads that you may also edit (the adapter's ALSO_READ,
    such as prompts.py), was last saved. Raises FileNotFoundError if your file is missing."""
    folder = Path(mod.__file__).parent
    names = [mod.GRAPH_FILE, *getattr(mod, "ALSO_READ", ())]
    return "-".join(str((folder / n).stat().st_mtime_ns) for n in names)


def own_file(lab: str) -> tuple[str, ModuleType]:
    """Your file (the lab's GRAPH_FILE) as a module, imported again only when it, or a module in
    ALSO_READ, changes; those are imported again first, so your file sees their new text.
    Raises what the import raised: a half-saved file is a SyntaxError."""
    mod = adapter(lab)
    version = _version(mod)
    with _GRAPHS_LOCK:
        kept = _OWN.get(lab)
        if not kept or kept[0] != version:
            try:
                for name in getattr(mod, "ALSO_READ", ()):
                    full = f"{PACKAGE}.{lab}.{name.removesuffix('.py')}"
                    if full in sys.modules:
                        importlib.reload(sys.modules[full])
                kept = (version, _load(lab, Path(mod.__file__).parent / mod.GRAPH_FILE))
            except Exception as e:
                kept = (version, e)
            _OWN[lab] = kept
    version, module = kept
    if isinstance(module, Exception):
        raise module
    return version, module


def graph(lab: str) -> dict[str, Any]:
    """Each agent or flow in your file as nodes and edges, read again only when the file changes.

    A flow you have not written yet comes back as `todo`, one that fails to build as `error`, and
    a file that does not import (half-saved, a typo) as `error` at the top, with no flows."""
    mod = adapter(lab)
    if not hasattr(mod, "graphs"):
        raise KeyError(lab)
    out: dict[str, Any] = {"file": f"{lab}/{mod.GRAPH_FILE}"}
    try:
        version = _version(mod)
    except FileNotFoundError:
        return out | {"version": "missing", "error": f"{mod.GRAPH_FILE} is not there.", "flows": []}
    kept = _GRAPHS.get(lab)
    if kept and kept[0] == version:
        return kept[1]
    out["version"] = version
    try:
        module = own_file(lab)[1]
        builders = mod.graphs(module)
        if hasattr(mod, "levers"):
            out["levers"] = mod.levers(module)
    except Exception as e:
        out |= {"error": f"{type(e).__name__}: {str(e)[:600]}", "flows": []}
    else:
        flows = []
        for name, build in builders.items():
            try:
                built = build()
                flows.append(
                    {"name": name, **(built if isinstance(built, dict) else _shape(built))}
                )
            except NotImplementedError as e:
                flows.append({"name": name, "todo": str(e) or "Not written yet"})
            except Exception as e:
                flows.append({"name": name, "error": f"{type(e).__name__}: {str(e)[:600]}"})
        out["flows"] = flows
    _GRAPHS[lab] = (version, out)
    return out


def run_flow(lab: str, body: dict[str, Any]) -> dict[str, Any]:
    """Answer the page's POST for a flow lab: one request through one flow in your file, live.

    {"flow": name, "text": ...} sends your own words; {"flow": name, "case": id} sends one of the
    lab's own requests. Either way it is a live call on your key: nothing is replayed."""
    mod = adapter(lab)
    case = body.get("case")
    try:
        text = mod.text_of(str(case)) if case else str(body.get("text") or "").strip()
    except KeyError:
        raise TryError("error", f"No request {case!r} in this lab.") from None
    if not text:
        raise TryError("error", "Type a message first.")
    if len(text) > MAX_TEXT:
        raise TryError("error", f"That message is longer than {MAX_TEXT:,} characters.")
    try:
        _, module = own_file(lab)
    except FileNotFoundError:
        raise TryError("error", f"{mod.GRAPH_FILE} is not there.") from None
    except Exception as e:
        raise TryError(
            "error", f"{mod.GRAPH_FILE} does not import right now: {type(e).__name__}: {e}"
        ) from e
    extra = {}
    if hasattr(mod, "who_of"):  # a lab with patients: the case's own sender, or the one picked
        extra["who"] = mod.who_of(str(case)) if case else body.get("who")
    return mod.run_flow(module, str(body.get("flow") or ""), text, **extra)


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
    """Answer the page's POST: a message for a chat lab, a record for a record lab, a request
    through one flow for a flow lab. An adapter with a `post` of its own (MCP) answers it."""
    mod = adapter(lab)
    if hasattr(mod, "post"):
        return mod.post(body)
    if hasattr(mod, "run_flow"):
        return run_flow(lab, body)
    return run(lab, body) if hasattr(mod, "run") else say(lab, body)


def run(lab: str, body: dict[str, Any]) -> dict[str, Any]:
    """Answer the page's POST for a record lab: one record through the lab's pipelines."""
    text = str(body.get("text") or "").strip()
    if not text:
        raise TryError("error", "The record is empty.")
    if len(text) > MAX_TEXT:
        raise TryError("error", f"That record is longer than {MAX_TEXT:,} characters.")
    return adapter(lab).run(text, body.get("case"))
