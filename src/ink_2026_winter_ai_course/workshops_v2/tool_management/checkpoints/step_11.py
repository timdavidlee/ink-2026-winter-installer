"""Tool Management lab: Tengri Group's helpdesk agent and its 60 tools, measured over 20 requests,
5 runs each.

    uv run lab tool_management starter.py --offline               # replay the recorded runs, no key
    uv run lab tool_management starter.py --offline --confusion   # also print the confusion table
    uv run lab tool_management starter.py --offline --calls       # also print every model call's tools
    uv run lab tool_management starter.py                         # live (needs OPENROUTER_API_KEY)

Given to you (in _plumbing.py):
    the model:    ChatOpenRouter(model=MODEL_ID), Haiku 5.5 with reasoning on; offline it replays
    the agent:    create_agent with every tool of the catalog registered, so any of them can run
    the requests: data/requests.jsonl, each with its acceptable tools and a check on the reply
    the ceiling:  the plumbing stops any run at CEILING (25) model calls. Do not raise it

Yours: the catalog choice (Part 2), and scope_tools with its routes (Part 3).
"""

from collections.abc import Callable

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call

from ink_2026_winter_ai_course.workshops_v2.tool_management._plumbing import (
    pick,
    run_cli,
    ticket_of,
    tools_in,
)

# Lab checkpoint: the start of step 11 (checkpoints/steps.toml).

# Part 2: "as_shipped" is the 60-tool catalog the agent has today. "edited" is the finished
# Part 2 edit: read PART2.diff, then switch.
CATALOG = "edited"

# Part 3: the tool groups (GROUPS in _plumbing.py) that each form category sees.
ROUTES: dict[str, list[str]] = {
    "access": ["helpdesk", "it_accounts", "hr_people"],
    "devices": ["helpdesk", "it_devices"],
    "tickets": ["helpdesk"],
    "leave": ["helpdesk", "hr_time_off"],
    "pay": ["helpdesk", "hr_pay"],
    "policy": ["helpdesk", "knowledge"],
}


@wrap_model_call
def scope_tools(request: ModelRequest, handler: Callable) -> ModelResponse:
    """Part 3: narrow the tools the model sees on this call, from the ticket's form category.
    Every tool stays registered with the agent; this only changes what the model is shown."""
    ticket = ticket_of(request)
    allowed = tools_in(ROUTES[ticket.category])
    return handler(request.override(tools=pick(request.tools, allowed)))


if __name__ == "__main__":
    run_cli(__name__)
