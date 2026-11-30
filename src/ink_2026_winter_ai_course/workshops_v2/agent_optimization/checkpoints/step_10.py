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
from ink_2026_winter_ai_course.workshops_v2.agent_optimization.claims import Store, dollars
from ink_2026_winter_ai_course.workshops_v2.agent_optimization.lab_tools import (
    fts_query,
    payout_total_tool,
    search_claims_tool,
)

CACHE = {"type": "ephemeral"}  # Part 2: cache the prompt up to here

# Lab checkpoint: the start of step 10 (checkpoints/steps.toml).


def system_prompt(request: Request, call: int) -> SystemMessage:
    """Build the system prompt for model call `call` (1, 2, ...) of one request. The header says
    who sent the request; the handbook is the desk's rules and the database layout."""
    header = (
        f"Request {request.id} from policyholder {request.policyholder} ({request.name}), "
        f"received {request.received_at}."
    )
    return SystemMessage(
        content=[
            {"type": "text", "text": HANDBOOK, "cache_control": CACHE},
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
DROP_TOOLS: tuple[str, ...] = ("list_claims",)


def payout_total(store: Store, policyholder_id: str, start: str, end: str) -> str:
    """Finance's definition of the total paid out: settled claim payouts on the account, to
    any payee, paid from `start` up to `end`. Deductible refunds, reversed payouts, and pending
    payouts are not counted."""
    row = store.one(
        "SELECT COUNT(*) AS n, COALESCE(SUM(amount_cents), 0) AS cents FROM payouts "
        "WHERE policyholder_id = ? AND status = 'settled' AND kind != 'deductible_refund' "
        "AND paid_at >= ? AND paid_at < ?",
        (policyholder_id, start, end),
    )
    return json.dumps(
        {
            "policyholder_id": policyholder_id,
            "start": start,
            "end": end,
            "payouts": row["n"],
            "total": dollars(row["cents"]),
        }
    )


def search_claims(
    store: Store,
    policyholder_id: str,
    query: str,
    status: list[str],
    filed_from: str,
    filed_to: str,
    limit: int,
) -> str:
    """Search one policyholder's claims: keywords through the FTS5 index, then filters.
    Returns the newest matches first, at most 20, and how many match in all."""
    where, params = ["policyholder_id = ?"], [policyholder_id]
    if query:
        where.append("rowid IN (SELECT rowid FROM claims_fts WHERE claims_fts MATCH ?)")
        params.append(fts_query(query))
    if status:
        where.append(f"status IN ({', '.join('?' * len(status))})")
        params += status
    if filed_from:
        where.append("filed_at >= ?")
        params.append(filed_from)
    if filed_to:
        where.append("filed_at < ?")
        params.append(filed_to)
    sql = " AND ".join(where)
    total = store.one(f"SELECT COUNT(*) AS n FROM claims WHERE {sql}", tuple(params))
    rows = store.rows(
        "SELECT claim_id, line, cause, filed_at, status, approved_cents FROM claims "
        f"WHERE {sql} ORDER BY filed_at DESC LIMIT ?",
        (*params, min(limit, 20)),
    )
    return json.dumps({"total_count": total["n"], "shown": len(rows), "claims": rows})


def extra_tools(store: Store) -> list[BaseTool]:
    """Stretch: tools to add to the agent, bound to this run's store."""
    return [payout_total_tool(store, payout_total), search_claims_tool(store, search_claims)]


if __name__ == "__main__":
    run_cli(__name__)
