"""MCP lab: Orda Cloud's deal desk agent, its tools, and (after Part 1) the server they move to.

    uv run lab mcp starter.py --offline           # run the 20 requests, 3 runs each, no key
    uv run lab mcp starter.py --offline --list    # the agent's tools: name, description, schema
    uv run lab mcp starter.py serve               # run your server alone on port 8000 (Part 1)
    uv run lab mcp starter.py                     # live (needs OPENROUTER_API_KEY)

Given to you (in _plumbing.py):
    the model:    ChatOpenRouter(model=MODEL_ID), Haiku 5.5 with reasoning on; offline it replays
    the agent:    create_agent with the tools load_tools returns, and the rep's name in the prompt
    the requests: data/requests.jsonl, each with a check; every run is graded
    the servers:  before each run the plumbing starts build_server() and the two vendor servers
                  on free ports; urls maps "deals", "crm", "intel" to their addresses
    the ceiling:  the plumbing stops any run at CEILING (25) model calls. Do not raise it

Yours: the code below. The deal desk data is in deals.py (DEALS).
"""

from langchain.agents.middleware import AgentMiddleware, HumanInTheLoopMiddleware
from langchain_core.tools import BaseTool
from mcp.server.mcpserver import Context, MCPServer  # noqa: F401  (Context: Part 2)
from mcp.server.mcpserver.exceptions import ToolError  # noqa: F401  (Part 2)

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import (
    CACHE_HINTS,  # noqa: F401  (Part 1, step 1)
    READ_ONLY,  # noqa: F401  (Part 1, step 1)
    WRITE,  # noqa: F401  (Part 1, step 1)
    MCPAdapter,  # noqa: F401  (Part 1, step 2)
    run_cli,
)
from ink_2026_winter_ai_course.workshops_v2.mcp.deals import DEALS, rep_for_token  # noqa: F401

# Lab checkpoint: the start of step 12 (checkpoints/steps.toml).

# --- The tools ----------------------------------------------------------------------------------
# Three functions. Each one reads only the deals of the rep whose token came with the request.


def caller(ctx: Context) -> str:
    """The rep this request acts for, from its bearer token."""
    rep = rep_for_token((ctx.headers or {}).get("authorization"))
    if rep is None:
        raise ToolError("Missing or unknown token. Send Authorization: Bearer <token>.")
    return rep


def lookup_deal(ctx: Context, deal_id: str) -> str:
    """Look up one deal by its ID, for example D-2041: account, product, stage, annual value,
    discount, owner, close date, next step, and the rep's private notes."""
    return DEALS.lookup(deal_id, rep=caller(ctx))


def search_deals(ctx: Context, query: str, limit: int = 10) -> str:
    """Search deals by deal ID, account name, product, or stage (for example "Nomad Freight" or
    "negotiation"). Returns compact rows, newest update first, and the total count."""
    return DEALS.search(query, limit, rep=caller(ctx))


def apply_discount(ctx: Context, deal_id: str, percent: int) -> str:
    """Apply a discount to an open deal's annual value. Discounts above 15% need deal desk
    approval."""
    return DEALS.discount(deal_id, percent, rep=caller(ctx))


# --- The server (Part 1, step 1) ------------------------------------------------------------------


def build_server() -> MCPServer | None:
    """Return an MCP server named "deals" that offers the three tools above. None: no server yet."""
    server = MCPServer("deals", cache_hints=CACHE_HINTS)
    server.tool(annotations=READ_ONLY)(lookup_deal)
    server.tool(annotations=READ_ONLY)(search_deals)
    server.tool(annotations=WRITE)(apply_discount)
    return server


# --- The agent's tools (Part 1, step 2) ----------------------------------------------------------


# The tools to load from each server. A server not listed here keeps all its tools.
ALLOW: dict[str, set[str]] = {
    "intel": {"company_news"},
    "crm": {"list_accounts", "list_contacts_for_account", "get_contact", "list_activities"},
}


async def connect(name: str, url: str, headers: dict[str, str] | None = None) -> list[BaseTool]:
    """The tools of one MCP server, loaded over HTTP, keeping only those ALLOW lists for it."""
    config = {"mcpServers": {name: {"url": url, "transport": "http", "headers": headers or {}}}}
    async with MCPAdapter(config) as adapter:
        tools = await adapter.list_tools()
    return [t for t in tools if name not in ALLOW or t.name in ALLOW[name]]


def middleware() -> list[AgentMiddleware]:
    """Pause before the write tool until the rep approves it."""
    return [HumanInTheLoopMiddleware(interrupt_on={"apply_discount": True})]


async def load_tools(urls: dict[str, str], token: str) -> list[BaseTool]:
    """Return the agent's tools. urls["deals"] is your server's address; token is the bearer
    token of the rep the request comes from."""
    tools = await connect("deals", urls["deals"], {"Authorization": f"Bearer {token}"})
    tools += await connect("intel", urls["intel"])  # no token: Tabys Intel is not our server
    tools += await connect("crm", urls["crm"])
    return tools


if __name__ == "__main__":
    run_cli(__name__)
