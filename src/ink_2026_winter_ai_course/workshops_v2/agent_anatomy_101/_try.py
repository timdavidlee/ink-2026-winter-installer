"""The "Try the application" page for this lab: Dala Market's support agent, three ways, and
your own framework.py drawn as a graph.

In this lab you build the agent yourself, one part at a time, so there is no working agent to
try at the start. The page lets you pick which agent answers:

    the finished agent   this file's, so you can see where the lab is going: the system prompt,
                         both tools, and LangChain's create_agent running the loop
    your starter.py      your run_turn, SYSTEM_PROMPT, and TOOLS as they are now (Parts 1 and 2),
                         read again each time you save
    your framework.py    your build_agent (Part 3, step 9); its replies light their path on the
                         diagram

Every message is live, on your OpenRouter key, the lab's own test questions included: your own
files send the model requests no recording has. You don't need to edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=agent_anatomy_101

The diagram is your framework.py (Part 3), not your starter.py. The loop in starter.py's
run_turn is plain Python: there is no graph in it to read, and a drawing of a model-and-tools
loop would show a loop before you have written one. framework.py's build_agent returns a
LangGraph graph from create_agent, so the page can draw what you wrote (the model, the tools,
and a box for your before_model hook) and redraw it each time you save.

Pick your framework.py's agent once build_agent is written, and each reply shows the path it
took through the diagram.
"""

from functools import cache
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101 import _plumbing as lab
from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101.lab_tools import (
    TOOL_ORDER,
    named_tools,
)
from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101.shop import SHOP, Store
from ink_2026_winter_ai_course.workshops_v2.shared.harness import Case, load_cases
from ink_2026_winter_ai_course.workshops_v2.shared.try_app import (
    Chat,
    Pick,
    TryError,
    _shape,
    own_file,
    tool_rows,
)

STAGE = 4  # the agent at the end of build step 4: today's date in the prompt, both tools
GRAPH_FILE = "framework.py"
HAND_FILE = "starter.py"  # Parts 1 and 2: your run_turn, the loop by hand
FLOW = "your agent"  # the diagram's one card
FINISHED = "the finished agent"
# The agents you can pick on the page, the first one picked when it opens.
AGENTS = {
    "finished": "The finished agent",
    "starter": f"Your {HAND_FILE} (Parts 1 and 2)",
    "framework": f"Your {GRAPH_FILE} (Part 3)",
}
LIVE_ONLY = True  # your own files send requests no recording has, so every message runs live


def build_agent(model: BaseChatModel, tools: list[BaseTool]) -> Any:
    """The finished agent: the model, the two tools, and the system prompt, in one create_agent
    call. create_agent runs the loop: call the model, run the tools it asks for, call it again.
    The page sends the whole conversation with each message, so the agent needs no memory of its own."""
    return create_agent(
        model,
        tools,
        system_prompt=lab.SYSTEM_PROMPT,
    )


@cache
def _cases() -> dict[str, Case]:
    return {c.id: c for c in load_cases(lab.BUILD_CASES)}


def info() -> dict[str, Any]:
    """What the page shows before any message is sent: the scenario, the people, the requests."""
    return {
        "kind": "chat",
        "company": SHOP,
        "about": (
            f"{SHOP} is an online store. Its support agent answers customers about their orders "
            "and refunds. Pick which agent answers: the finished one, built with LangChain's "
            "create_agent, or your own, as far as you have built it."
        ),
        "lesson": "agent_anatomy_101.html",
        "model": "Haiku 5.5, reasoning on",
        "live_cost": "about $0.001 per message",
        "people": [],
        "cases_label": "The lab's 5 test questions",
        "cases": [
            {"id": c.id, "text": " / ".join(c.turns), "who": None} for c in _cases().values()
        ],
        "tools": tool_rows(named_tools(Store(), list(TOOL_ORDER))),
        "prompt": lab.SYSTEM_PROMPT,
        "hint": "Order numbers to try: 4417, 4418, 4459.",
        "agents_note": (
            f"Your {HAND_FILE} answers as it is now: steps 1 to 8 change it. It is read again "
            "each time you save. Changing this starts a new conversation."
        ),
        "graph_note": (
            "Part 3 of the lab (step 9). Pick your framework.py above once build_agent is "
            "written: each reply lights the path it took on this diagram. It is drawn again "
            "each time you save."
        ),
    }


def turns(case: str) -> list[str]:
    """The messages of one of the lab's own requests, in order."""
    return _cases()[case].turns


def who_of(case: str) -> None:
    """Who sends one of the lab\'s own requests (None: this lab has no sign-in)."""
    return None


def graphs(module: Any) -> dict[str, Any]:
    """Your framework.py's agent, for the diagram. Building it calls no model; until step 9a it
    raises NotImplementedError, and the page says where the file comes in: Part 3, step 9."""
    scenario = lab.Scenario(f"build-stage-{STAGE}")
    model = lab.make_model(scenario, "offline")

    def build() -> Any:
        try:
            return module.build_agent(model, lab.make_tools(scenario, ""))
        except NotImplementedError as e:
            raise NotImplementedError(
                f"Empty until Part 3 (stretch step 9), where you write build_agent. Next: {e}"
            ) from e

    return {FLOW: build}


def _answered(history: list[BaseMessage]) -> list[BaseMessage]:
    """The conversation so far, as the model may be sent it: a tool call your run_turn never
    answered (step 2, before the loop) is kept as words only, since a model refuses a request
    that asks for a tool and never gives it the result."""
    done = {str(m.tool_call_id) for m in history if isinstance(m, ToolMessage)}
    out: list[BaseMessage] = []
    for m in history:
        if isinstance(m, AIMessage) and any(str(c["id"]) not in done for c in m.tool_calls):
            m = AIMessage(m.text or f"(asked for {', '.join(c['name'] for c in m.tool_calls)})")
        out.append(m)
    return out


class HandLoop:
    """Your starter.py's run_turn, called the way the page calls an agent: .invoke() gets the
    conversation and returns it with this turn's messages added. Each message reads your
    SYSTEM_PROMPT and TOOLS again, so a saved change counts from the next message."""

    def __init__(self, module: Any, model: BaseChatModel) -> None:
        self.module, self.model = module, model

    def invoke(self, inputs: dict[str, Any], config: Any = None) -> dict[str, Any]:
        m = self.module
        setup = lab.Setup(m.SYSTEM_PROMPT, tuple(m.TOOLS))
        tools = lab.make_tools(lab.Scenario("try-page"), m.LOOKUP_ERROR, setup)
        messages: list[BaseMessage] = [
            SystemMessage(m.SYSTEM_PROMPT),
            *_answered(inputs["messages"]),
        ]
        sent = len(messages)
        try:
            returned = m.run_turn(self.model, messages, tools)
        except NotImplementedError as e:
            raise TryError("error", f"{HAND_FILE}: run_turn is not written yet. {e}") from e
        new = (returned if isinstance(returned, list) else messages)[sent:]
        return {"messages": [*inputs["messages"], *new]}


def pick(choice: str, model: BaseChatModel, tools: list[BaseTool], finished: Any) -> Pick:
    """The agent for the next message, read from your file again if you saved it: the finished
    agent, your starter.py's run_turn, or your framework.py's build_agent."""
    if choice == "finished":
        return Pick(finished, by=FINISHED)
    file = HAND_FILE if choice == "starter" else GRAPH_FILE
    name = Path(file).name
    try:
        module = own_file("agent_anatomy_101", file)[1]
        if choice == "starter":
            return Pick(HandLoop(module, model), by=f"your {name}")
        agent = module.build_agent(model, tools)
        nodes = frozenset(_shape(agent)["nodes"])  # fails here if build_agent returned no graph
    except NotImplementedError as e:
        raise TryError(
            "error", f"{name}: build_agent is not written yet (Part 3, step 9). {e}"
        ) from e
    except Exception as e:  # a half-saved file, or a build_agent that fails
        raise TryError(
            "error", f"{name} does not build right now: {type(e).__name__}: {str(e)[:400]}"
        ) from e
    return Pick(agent, by=f"your {name}", flow=FLOW, nodes=nodes)


def open_chat(who: str | None, case: str | None, agent: str = "finished") -> Chat:
    """A new conversation with the agent you picked. Every message runs live (LIVE_ONLY)."""
    scenario = lab.Scenario(f"build-stage-{STAGE}")
    model = lab.make_model(scenario, "offline")  # the page switches it to live for each message
    tools = lab.make_tools(scenario, "")
    finished = build_agent(model, tools)
    return Chat(
        finished,
        model,
        make_live=lambda: lab.live_model(lab.MAX_TOKENS),
        pick=lambda: pick(agent, model, tools, finished),
    )
