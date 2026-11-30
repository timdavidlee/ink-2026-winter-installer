"""Stretch Part 5: design the tool for the agent, not for the API.

    uv run lab mcp contact_server.py --offline   # who is the main contact, at three accounts
    uv run lab mcp contact_server.py             # live (needs OPENROUTER_API_KEY)

It runs the three requests in data/contact_requests.jsonl twice: first with the agent's tools
from starter.py (Sauda CRM's four tools, as step 9 allowed them), then with those four replaced by your
server's one tool. It prints the model calls and the pass rate of each.

Yours: build_contact_server. Its tool calls Sauda CRM itself, as a client: call_tool(crm_url,
"list_accounts", {"name": "Nomad Freight"}) returns that tool's result, read as JSON.
"""

from mcp.server.mcpserver import MCPServer

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import (
    READ_ONLY,  # noqa: F401
    call_tool,  # noqa: F401
    run_contact_cli,
)


def build_contact_server(crm_url: str) -> MCPServer | None:
    """Return an MCP server named "contacts" with one tool, find_contact(company, role), that
    makes the CRM calls inside. None: not written yet."""
    return None


if __name__ == "__main__":
    run_contact_cli(build_contact_server)
