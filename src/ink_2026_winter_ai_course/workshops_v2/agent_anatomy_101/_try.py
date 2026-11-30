"""The "Try the application" page for this lab: Dala Market's support agent, finished.

In this lab you build the agent yourself, one part at a time, so there is no working agent to
try at the start. This file has the finished one, so you can see where the lab is going: the
system prompt, both tools, and LangChain's create_agent running the loop. Part 3 of the lab
(framework.py) is where you write this call yourself. You don't need to edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=agent_anatomy_101
"""

from functools import cache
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
from ink_2026_winter_ai_course.workshops_v2.shared.try_app import Chat, tool_rows

STAGE = 4  # the agent at the end of build step 4: today's date in the prompt, both tools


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
    }


def turns(case: str) -> list[str]:
    """The messages of one of the lab's own requests, in order."""
    return _cases()[case].turns


def who_of(case: str) -> None:
    """Who sends one of the lab\'s own requests (None: this lab has no sign-in)."""
    return None


def open_chat(who: str | None, case: str | None) -> Chat:
    scenario = lab.Scenario(f"build-stage-{STAGE}", turns(case)[0] if case else "")
    model = lab.make_model(scenario, "offline")
    agent = build_agent(model, lab.make_tools(scenario, ""))
    return Chat(
        agent,
        model,
        make_live=lambda: lab.live_model(lab.MAX_TOKENS),
    )
