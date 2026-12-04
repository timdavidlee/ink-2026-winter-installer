"""The "Try the application" page for this lab: Medeu Family Clinic's patient-services
assistant as your starter.py builds it, drawn again each time you save the file, and run live.
You don't need to edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=eval_hillclimbing

The diagram is the agent loop (model, your rules, tools), which stays the same through the lab.
Under it, "your levers" shows what you have changed so far against the shipped assistant
(checkpoints/start.py): the system prompt, the tools, the rules, the eval fixes, and the owner
changes. Every run is live, on your OpenRouter key: it lights the path it took, the tools it
called, and any tool call your rule refused. Nothing is replayed and nothing is saved.
"""

import difflib
import inspect
import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from typing import Any

from langchain_core.messages import BaseMessage, HumanMessage

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing import _plumbing as lab
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.checkpoints import start
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.clinic import CLINIC, Store
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.lab_tools import ship_owner_changes
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    Case,
    CeilingReached,
    LabModel,
    NoRecording,
    Recording,
    load_cases,
)
from ink_2026_winter_ai_course.workshops_v2.shared.try_app import (
    NEEDS_KEY,
    TryError,
    _shape,
    exchange,
)

GRAPH_FILE = "starter.py"
FLOW = "assistant"  # the one flow: the agent loop
UNSAVED = lab.RECORDINGS / "_try_live_unsaved.json"  # never written: live replies stay in memory


@cache
def _recording() -> Recording:
    return lab.recording()


@cache
def _cases() -> dict[str, Case]:
    return {c.id: c for c in load_cases(lab.DEV)}


@cache
def _people() -> dict[str, str]:
    """The patients who write in the lab's cases: id -> name."""
    out: dict[str, str] = {}
    for c in _cases().values():
        who = c.extra["patient"]
        if who not in out:
            out[who] = "A guest (not signed in)" if who.startswith("guest:") else lab._patient(who)
    return out


def text_of(case: str) -> str:
    """One of the lab's own portal messages, as the patient wrote it."""
    return " / ".join(_cases()[case].turns)


def who_of(case: str) -> str:
    """The patient who sends one of the lab's own portal messages."""
    return _cases()[case].extra["patient"]


def info() -> dict[str, Any]:
    """What the page shows: the scenario, the patients, the lab's 40 portal messages."""
    return {
        "kind": "flows",
        "company": CLINIC,
        "about": (
            f"{CLINIC} in Almaty has a patient-services assistant in its patient portal. "
            "Patients write about appointments and bills. It can look things up, cancel an "
            "appointment, issue a refund, and ask a manager to approve a refund. This page "
            "builds the assistant from your starter.py and runs it. Anything it changes is "
            "undone before the next run."
        ),
        "lesson": "eval_hillclimbing.html",
        "model": "Haiku 5.5, reasoning off",
        "live_cost": "about $0.001 per message",
        "people_label": "Patient",
        "people": [{"id": pid, "name": name, "note": ""} for pid, name in _people().items()],
        "cases_label": f"The lab's {len(_cases())} portal messages",
        "cases": [
            {"id": c.id, "text": text_of(c.id), "who": who_of(c.id)} for c in _cases().values()
        ],
    }


# --- The diagram and your levers ----------------------------------------------------------------


def _rule_names(agent: lab.Agent) -> list[str]:
    return [getattr(m, "name", type(m).__name__) for m in agent.middleware]


def _with_rules(shape: dict[str, Any], rules: list[str]) -> dict[str, Any]:
    """The agent loop with each rule in RULES drawn as a gate on the way from the model to the
    tools: a wrap_tool_call rule runs before every tool call, though LangGraph adds no node."""
    if not rules:
        return shape
    gates = [r for r in rules if r not in shape["nodes"]]
    nodes = [n for n in shape["nodes"] if n != "tools"]
    nodes[nodes.index("model") + 1 : nodes.index("model") + 1] = [*gates, "tools"]
    edges = [e for e in shape["edges"] if not (e["from"] == "model" and e["to"] == "tools")]
    chain = ["model", *gates, "tools"]
    for a, b in zip(chain, chain[1:], strict=False):
        edges.append({"from": a, "to": b, "maybe": a == "model", "label": ""})
    return {"nodes": nodes, "edges": edges, "gates": gates}


def _offline_model(agent: lab.Agent, recording: Recording | None = None) -> LabModel:
    return LabModel(
        recording=recording or _recording(),
        live=None,
        run=0,
        stream_live=False,
        settings={"max_tokens": lab.MAX_TOKENS, "reasoning": agent.reasoning},
        ceiling=CEILING,
    )


def graphs(module: Any) -> dict[str, Any]:
    """Your starter.py's assistant, for the diagram: the agent loop with your rules in it.
    Building it calls no model."""
    agent = lab.agent_of(module)

    def shape() -> dict[str, Any]:
        store = Store()
        with _on(store):
            built = lab.build(agent, _offline_model(agent), store)
        return _with_rules(_shape(built), _rule_names(agent))

    return {FLOW: shape}


def _source(rule: Any) -> str:
    """The text of the function a @wrap_tool_call rule wraps, its lines' spaces collapsed."""
    method = getattr(type(rule), "wrap_tool_call", None)
    for cell in getattr(method, "__closure__", None) or ():
        fn = cell.cell_contents
        if inspect.isfunction(fn) and fn.__name__ == getattr(rule, "name", ""):
            try:
                return lab.tidy(inspect.getsource(fn))
            except OSError:
                return ""
    return ""


def levers(module: Any) -> dict[str, Any]:
    """What your starter.py has changed against the shipped assistant (checkpoints/start.py):
    the prompt lines added and removed, each tool and rule (as shipped, edited, or added), your
    eval fixes (case ids only), and whether the owner changes are on. Calls no model."""
    mine, shipped = lab.agent_of(module), lab.agent_of(start)
    old, new = lab.tidy(shipped.prompt).splitlines(), lab.tidy(mine.prompt).splitlines()
    diff = list(difflib.ndiff(old, new))
    was = {t.name: t.description for t in lab.tools_for(shipped, Store())}
    tools = []
    for t in lab.tools_for(mine, Store()):
        if t.name in was:
            status = "shipped" if was[t.name] == t.description else "edited"
        else:
            status = "owners" if t.name == "lookup_policy" and mine.owner_changes else "added"
        tools.append({"name": t.name, "description": t.description, "status": status})
    shipped_rules = {getattr(r, "name", ""): _source(r) for r in shipped.middleware}
    rules = []
    for r in mine.middleware:
        name = getattr(r, "name", type(r).__name__)
        same = name in shipped_rules and _source(r) == shipped_rules[name]
        status = "added" if name not in shipped_rules else "shipped" if same else "edited"
        rules.append({"name": name, "status": status})
    return {
        "prompt": {
            "changed": old != new,
            "added": [line[2:] for line in diff if line.startswith("+ ")],
            "removed": [line[2:] for line in diff if line.startswith("- ")],
            "text": lab.system_text(mine.prompt),
        },
        "tools": tools,
        "removed_tools": sorted(set(was) - {t["name"] for t in tools}),
        "rules": rules,
        "eval_fixes": sorted(mine.eval_fixes),
        "owner_changes": mine.owner_changes,
    }


# --- One run, live ----------------------------------------------------------------------------


def _change(write: dict[str, Any]) -> str:
    """One thing the agent wrote to the clinic's records, as a line of text."""
    rest = ", ".join(f"{k} {v}" for k, v in write.items() if k != "kind")
    return f"{write.get('kind', 'write')}: {rest}" if rest else str(write.get("kind", "write"))


def _path(nodes: list[str], rules: list[str]) -> list[str]:
    """The nodes one run went through, with your rules before each visit to the tools."""
    out: list[str] = []
    for n in nodes:
        out += [*rules, n] if n == "tools" else [n]
    return out


def run_flow(
    module: Any, flow: str, text: str, mode: str = "live", who: str | None = None
) -> dict[str, Any]:
    """One portal message through your starter.py's assistant, sent as patient `who`: the reply,
    the path it took through the diagram, each tool call (marked when it was refused), what it
    changed in the clinic's records, and the bill. The page always runs live; the tests run the
    same code offline on a recorded request."""
    if flow != FLOW:
        raise TryError("error", f"This page has one flow, {FLOW!r}, not {flow!r}.")
    agent = lab.agent_of(module)
    patient = who if who in _people() else next(iter(_people()))
    sent = lab.portal_text(Case("try", "", [], {"patient": patient}), text)
    if mode == "live":
        try:
            live = lab.live_model(agent.reasoning)
        except RuntimeError as e:  # no key in the environment or .env
            raise TryError(
                "needs_key", NEEDS_KEY.replace(" The lab's own requests need no key.", "")
            ) from e
        model = _offline_model(agent, Recording(UNSAVED, lab.MODEL_ID))
        model.live, model.stream_live = live, True
    else:
        model = _offline_model(agent)
    store = Store()
    if agent.owner_changes:
        ship_owner_changes(store, index=agent.owner_index, policy=agent.owner_policy)
    rules = _rule_names(agent)
    nodes: list[str] = []
    messages: list[BaseMessage] = []
    started = time.perf_counter()
    try:
        with _on(store):
            compiled = lab.build(agent, model, store)
            for kind, chunk in compiled.stream(
                {"messages": [HumanMessage(sent)]}, stream_mode=["updates", "values"]
            ):
                if kind == "values":
                    messages = list(chunk["messages"])
                else:
                    for node in chunk:
                        # The tools node reports once per tool call: back to back, one visit.
                        if node in ("model", "tools") and (not nodes or nodes[-1] != node):
                            nodes.append(node)
    except CeilingReached as e:
        raise TryError("ceiling", f"Stopped by the ceiling: {e}. The agent did not finish.") from e
    except NoRecording as e:
        raise TryError("no_recording", str(e)) from e
    except TryError:
        raise
    except Exception as e:
        raise TryError("error", f"{type(e).__name__}: {str(e)[:600]}") from e
    out = exchange(text, sent, messages[1:], mode == "live")
    for step in out["steps"]:
        if step["kind"] == "tool" and str(step.get("output") or "").startswith("Refused"):
            step["refused"] = True
    out["stats"]["seconds"] = out["stats"]["seconds"] or round(time.perf_counter() - started, 1)
    return {
        **out,
        "flow": flow,
        "who": patient,
        "path": _path(nodes, rules),
        "changes": [_change(w) for w in store.writes],
    }


@contextmanager
def _on(store: Store) -> Iterator[None]:
    """Run with `store` as the clinic's records: the appointment tools read the current one."""
    token = lab.STORE.set(store)
    try:
        yield
    finally:
        lab.STORE.reset(token)
