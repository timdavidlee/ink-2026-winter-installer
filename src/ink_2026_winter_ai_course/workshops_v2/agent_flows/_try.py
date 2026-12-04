"""The "Try the application" page for this lab: each flow in your starter.py, drawn again each
time you save it, and run live: send a request through the flow you pick and see its reply, the
path it took through the diagram, and its bill. You don't need to edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=agent_flows

Every run here is live, on your OpenRouter key. Nothing is replayed and nothing is saved.
"""

import time
from collections import deque
from functools import cache
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from ink_2026_winter_ai_course.workshops_v2.agent_flows import _plumbing as lab
from ink_2026_winter_ai_course.workshops_v2.agent_flows.lab_tools import make_tools
from ink_2026_winter_ai_course.workshops_v2.agent_flows.telecom import COMPANY, Store
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    Case,
    CeilingReached,
    NoRecording,
    Recording,
    load_cases,
)
from ink_2026_winter_ai_course.workshops_v2.shared.try_app import (
    NEEDS_KEY,
    TryError,
    _shape,
    tool_rows,
)

GRAPH_FILE = "starter.py"
ALSO_READ = ("prompts.py",)  # starter.py reads its prompts from here; an edit there counts too
UNSAVED = lab.RECORDINGS / "_try_live_unsaved.json"  # never written: live replies stay in memory


@cache
def _recording() -> Recording:
    return Recording(lab.RECORDING, lab.MODEL_ID)


@cache
def _cases() -> dict[str, Case]:
    return {c.id: c for c in load_cases(lab.REQUESTS)}


def text_of(case: str) -> str:
    """One of the lab's own requests, as the customer wrote it."""
    return " / ".join(_cases()[case].turns)


def info() -> dict[str, Any]:
    """What the page shows: the scenario, the two models, the tools, the lab's 15 requests."""
    return {
        "kind": "flows",
        "company": COMPANY,
        "about": (
            "Kestrel Mobile's support product answers customers about bills, outages, and plan "
            "changes. In this lab you build other shapes for it than one agent loop: a router, "
            "a cascade, and a chain. This page draws each flow in your starter.py and runs it."
        ),
        "lesson": "agent_flows.html",
        "model": "Sonnet 5.5 (large) and Haiku 5.5 (small), reasoning on",
        "live_cost": "about $0.01 per request through the loop, less through a code path",
        "cases_label": "The lab's 15 requests",
        "cases": [{"id": c.id, "text": text_of(c.id), "who": None} for c in _cases().values()],
        "tools": tool_rows(make_tools(Store())),
    }


def _build(module: Any, name: str, small: Any, large: Any, store: Store) -> Any:
    return module.FLOWS[name](small, large, make_tools(store), store)


def graphs(module: Any) -> dict[str, Any]:
    """Each flow in your starter.py's FLOWS, as the harness builds it. Building one calls no
    model; a flow you have not written yet raises NotImplementedError, as in a run."""
    small, large = lab.make_models("offline", _recording(), 0, lab.Budget())
    return {
        name: (lambda name=name: _build(module, name, small, large, Store()))
        for name in module.FLOWS
    }


def _node_of(namespace: tuple[str, ...], node: str) -> str:
    """A streamed node as the diagram names it: `route`, or `fallback:try_small` one level in.
    Deeper nodes (the model inside try_small) count as the node they are inside."""
    names = [part.split(":")[0] for part in namespace] + [node]
    return ":".join(names[:2])


def _steps(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each tool call in the order it ran, with its arguments and its result, from the trace."""
    asked: deque[dict[str, Any]] = deque()
    steps = []
    for e in events:
        if e["event"] == "model":
            asked.extend(e["tool_calls"])
        elif e["event"] == "tool":
            args = next((c["args"] for c in asked if c["name"] == e["name"]), {})
            for c in list(asked):
                if c["name"] == e["name"]:
                    asked.remove(c)
                    break
            steps.append({"kind": "tool", "name": e["name"], "args": args, "output": e["output"]})
    return steps


def run_flow(module: Any, flow: str, text: str, mode: str = "live") -> dict[str, Any]:
    """One request through one flow of your starter.py: the reply, the nodes it went through in
    order, each tool call, what it changed in the account, and the bill. The page always runs
    live; the tests run the same code offline on a recorded request."""
    if flow not in getattr(module, "FLOWS", {}):
        raise TryError("error", f"Your starter.py has no flow {flow!r} in FLOWS.")
    budget = lab.Budget()
    try:
        recording = Recording(UNSAVED, lab.MODEL_ID) if mode == "live" else _recording()
        small, large = lab.make_models(mode, recording, 0, budget)  # type: ignore[arg-type]
    except RuntimeError as e:  # no key in the environment or .env
        raise TryError(
            "needs_key", NEEDS_KEY.replace(" The lab's own requests need no key.", "")
        ) from e
    store = Store()
    try:
        compiled = _build(module, flow, small, large, store)
    except NotImplementedError as e:
        raise TryError("error", f"Not written yet: {e}") from e
    known = set(_shape(compiled)["nodes"])
    tracer = lab.FlowTracer()
    path: list[str] = []
    state: dict[str, Any] = {}
    started = time.perf_counter()
    try:
        for namespace, kind, chunk in compiled.stream(
            {"messages": [HumanMessage(text)]},
            config={"callbacks": [tracer]},
            stream_mode=["updates", "values"],
            subgraphs=True,
        ):
            if kind == "values" and not namespace:
                state = chunk
            elif kind == "updates":
                for node in chunk:
                    name = _node_of(namespace, node)
                    # Back-to-back updates of one node are one step: the tools node reports
                    # once per tool call it runs, and the steps inside a nested agent (the model
                    # inside try_small) are one visit to the node that holds them.
                    if name in known and (not path or path[-1] != name):
                        path.append(name)
    except CeilingReached as e:
        raise TryError("ceiling", f"Stopped by the ceiling: {e}. The flow did not finish.") from e
    except NoRecording as e:
        raise TryError("no_recording", str(e)) from e
    except TryError:
        raise
    except Exception as e:
        raise TryError("error", f"{type(e).__name__}: {str(e)[:600]}") from e
    replies = [m for m in state.get("messages", []) if isinstance(m, AIMessage)]
    calls = [e for e in tracer.events if e["event"] == "model"]
    split = lab.by_model(tracer)
    return {
        "flow": flow,
        "you": text,
        "sent": text,
        "path": path,
        "branch": lab.branch_of(state),
        "steps": _steps(tracer.events),
        "reply": replies[-1].text if replies else "",
        "changes": list(store.writes),
        "stats": {
            "live": mode == "live",
            "model_calls": len(calls),
            "small_calls": split["small"]["calls"],
            "large_calls": split["large"]["calls"],
            "input_tokens": sum(e["input_tokens"] for e in calls),
            "output_tokens": sum(e["output_tokens"] for e in calls),
            "cost": round(sum(e["cost"] for e in calls), 6),
            "seconds": round(time.perf_counter() - started, 1),
        },
    }
