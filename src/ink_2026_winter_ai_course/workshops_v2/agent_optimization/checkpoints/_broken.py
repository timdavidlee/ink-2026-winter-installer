"""Agent Optimization lab: Steppe Mutual's claims desk agent, measured over 10 requests, 5 runs each.

    uv run lab agent_optimization starter.py --offline           # replay the recorded runs, no key
    uv run lab agent_optimization starter.py --offline --calls   # also print every model call's tokens
    uv run lab agent_optimization starter.py                     # live (needs OPENROUTER_API_KEY)

Given to you (in _plumbing.py):
    the model:   ChatOpenRouter(model=MODEL_ID), Haiku 5.5 with reasoning on; offline it replays
    the agent:   create_agent with lookup_claim, list_claims, run_sql, get_policy
    the requests: data/requests.jsonl, each with a check; every run is graded
    the ceiling: the plumbing stops any run at CEILING (25) model calls. Do not raise it

Yours: the functions below. The plumbing calls system_prompt before every model call, and
list_claims each time the model calls the list_claims tool.
"""

import json

from langchain_core.messages import SystemMessage
from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.workshops_v2.agent_optimization._plumbing import (
    HANDBOOK,
    Request,
    lab_clock,  # noqa: F401  (Step 4)
    run_cli,
)
from ink_2026_winter_ai_course.workshops_v2.agent_optimization.claims import Store

CACHE = {"type": "ephemeral"}  # Part 2: cache the prompt up to here

# Lab checkpoint: the start of step 4 (checkpoints/steps.toml).


def system_prompt(request: Request, call: int) -> SystemMessage:
    """Build the system prompt for model call `call` (1, 2, ...) of one request. The header says
    who sent the request; the handbook is the desk's rules and the database layout."""
    header = (
        f"Request {request.id} from policyholder {request.policyholder} ({request.name}), "
        f"received {request.received_at}."
    )
    return SystemMessage(
        content=[
            {
                "type": "text",
                "text": f"Current time: {lab_clock(request, call)}\n\n" + HANDBOOK,
                "cache_control": CACHE,
            },
            {"type": "text", "text": header},
        ]
    )


def list_claims(store: Store, policyholder_id: str) -> str:
    """The list_claims tool: one policyholder's claims, as JSON text for the model."""
    rows = store.rows(
        "SELECT claim_id, line, cause, filed_at, status, approved_cents FROM claims "
        "WHERE policyholder_id = ? ORDER BY filed_at DESC LIMIT 20",
        (policyholder_id,),
    )
    total = store.one(
        "SELECT COUNT(*) AS n FROM claims WHERE policyholder_id = ?", (policyholder_id,)
    )
    return json.dumps({"total_count": total["n"], "shown": len(rows), "claims": rows})


# The most rows run_sql returns (None: every row). Step 1c.
SQL_ROW_LIMIT: int | None = 50

# Stretch only: tools to take away from the agent, and tools to add.
DROP_TOOLS: tuple[str, ...] = ()


def extra_tools(store: Store) -> list[BaseTool]:
    """Stretch: tools to add to the agent, bound to this run's store."""
    return []


if __name__ == "__main__":
    run_cli(__name__)
