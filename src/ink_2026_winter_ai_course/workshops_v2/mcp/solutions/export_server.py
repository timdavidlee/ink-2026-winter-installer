"""Stretch Part 7, solution: the export handle carries the query; the token is checked on every
call, so a handle copied into another rep's conversation reads only that rep's deals.

    uv run lab mcp solutions/export_server.py --offline
"""

import base64
import json
import math

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import READ_ONLY, run_export_cli
from ink_2026_winter_ai_course.workshops_v2.mcp.deals import DEALS, rep_for_token, row_view

PAGE = 3  # deals per page of an export


def caller(ctx: Context) -> str:
    """The rep this request acts for, from its bearer token."""
    rep = rep_for_token((ctx.headers or {}).get("authorization"))
    if rep is None:
        raise ToolError("Missing or unknown token. Send Authorization: Bearer <token>.")
    return rep


def build_export_server() -> MCPServer | None:
    """Return an MCP server named "exports" with start_export(query) -> export_id and
    get_export(export_id, page). None: not written yet."""
    server = MCPServer("exports")

    @server.tool(annotations=READ_ONLY)
    def start_export(ctx: Context, query: str) -> str:
        """Start an export of every deal that matches query (the words search_deals takes, for
        example "open"). Returns an export_id and the number of pages: pass the export_id to
        get_export, one page at a time."""
        found = DEALS.matches(query, rep=caller(ctx))
        handle = base64.urlsafe_b64encode(json.dumps({"q": query}).encode()).decode()
        pages = max(1, math.ceil(len(found) / PAGE))
        return json.dumps({"export_id": handle, "deals": len(found), "pages": pages})

    @server.tool(annotations=READ_ONLY)
    def get_export(ctx: Context, export_id: str, page: int = 1) -> str:
        """One page of an export that start_export began: up to 3 deals, and the page count."""
        try:
            query = json.loads(base64.urlsafe_b64decode(export_id))["q"]
        except (ValueError, KeyError):
            return "Unknown export_id. Start a new export with start_export."
        found = DEALS.matches(query, rep=caller(ctx))
        pages = max(1, math.ceil(len(found) / PAGE))
        if not 1 <= page <= pages:
            return f"No page {page}: this export has pages 1 to {pages}."
        rows = found[(page - 1) * PAGE : page * PAGE]
        return json.dumps(
            {"page": page, "pages": pages, "deals": [row_view(d) for d in rows]},
            ensure_ascii=False,
        )

    return server


if __name__ == "__main__":
    run_export_cli(build_export_server)
