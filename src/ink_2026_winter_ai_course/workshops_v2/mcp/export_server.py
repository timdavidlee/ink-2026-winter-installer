"""Stretch Part 7: state without sessions. A long list comes back as a handle and pages.

    uv run lab mcp export_server.py --offline   # one request that needs every open deal
    uv run lab mcp export_server.py             # live (needs OPENROUTER_API_KEY)

The agent is starter.py's (step 10), plus your server's two tools. The rep's token goes to your
server too. The run prints each tool call, so you can see the handle passed from call to call.

Yours: build_export_server. Each request to an MCP server stands alone, and any copy of the
server behind a load balancer may answer it, so the server keeps nothing between calls: the
handle itself carries what get_export needs.
"""

from mcp.server.mcpserver import Context, MCPServer  # noqa: F401

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import READ_ONLY, run_export_cli  # noqa: F401
from ink_2026_winter_ai_course.workshops_v2.mcp.deals import DEALS, rep_for_token, row_view  # noqa: F401

PAGE = 3  # deals per page of an export


def build_export_server() -> MCPServer | None:
    """Return an MCP server named "exports" with start_export(query) -> export_id and
    get_export(export_id, page). None: not written yet."""
    return None


if __name__ == "__main__":
    run_export_cli(build_export_server)
