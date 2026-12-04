"""The "Try the application" page for this lab: Dala Market's support agent, finished, and
your own framework.py drawn as a graph.

In this lab you build the agent yourself, one part at a time, so there is no working agent to
try at the start. This file has the finished one, so you can see where the lab is going: the
system prompt, both tools, and LangChain's create_agent running the loop. You don't need to
edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=agent_anatomy_101

The diagram is your framework.py (Part 3), not your starter.py. The loop in starter.py's
run_turn is plain Python: there is no graph in it to read, and a drawing of a model-and-tools
loop would show a loop before you have written one. framework.py's build_agent returns a
LangGraph graph from create_agent, so the page can draw what you wrote (the model, the tools,
and a box for your before_model hook) and redraw it each time you save.

Once build_agent is written, each message runs your framework.py's agent, and the reply shows
the path it took through the diagram: the lab's own requests replay offline on the same
recordings, and a message you type runs live. Until then, the finished agent below answers.
"""

from functools import cache
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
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
    _shape,
    own_file,
    tool_rows,
)

STAGE = 4  # the agent at the end of build step 4: today's date in the prompt, both tools
GRAPH_FILE = "framework.py"
FLOW = "your agent"  # the diagram's one card
FINISHED = "the finished agent"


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
            "and refunds. This is the finished agent, built with LangChain's create_agent: in "
            "the lab you build the same agent by hand, one part at a time."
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
        "graph_note": (
            "Part 3 of the lab (step 9). Until build_agent is written, the finished agent "
            "answers here. Once it is, every message runs your agent instead, and the reply "
            "lights the path it took on this diagram. It is drawn again each time you save."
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


def pick(model: BaseChatModel, tools: list[BaseTool], finished: Any) -> Pick:
    """The agent for the next message: your framework.py's, built again with the chat's model
    and tools, once build_agent is written; the finished agent until then."""
    why = ""
    try:
        agent = own_file("agent_anatomy_101")[1].build_agent(model, tools)
        nodes = frozenset(_shape(agent)["nodes"])  # fails here if build_agent returned no graph
    except NotImplementedError:
        why = f"{Path(GRAPH_FILE).name} is not written yet"
    except Exception as e:  # a half-saved file, or a build_agent that fails
        why = f"{Path(GRAPH_FILE).name} does not build right now ({type(e).__name__})"
    else:
        return Pick(
            agent,
            by=f"your {Path(GRAPH_FILE).name}",
            flow=FLOW,
            nodes=nodes,
            no_recording=(
                f"Your {Path(GRAPH_FILE).name} sent the model something the recording does not have. "
                "Type the question to run your agent live."
            ),
        )
    return Pick(finished, by=f"{FINISHED}: {why}")


def open_chat(who: str | None, case: str | None) -> Chat:
    scenario = lab.Scenario(f"build-stage-{STAGE}", turns(case)[0] if case else "")
    model = lab.make_model(scenario, "offline")
    tools = lab.make_tools(scenario, "")
    finished = build_agent(model, tools)
    return Chat(
        finished,
        model,
        make_live=lambda: lab.live_model(lab.MAX_TOKENS),
        pick=lambda: pick(model, tools, finished),
    )
