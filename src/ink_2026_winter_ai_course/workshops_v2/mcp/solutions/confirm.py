"""Stretch Part 8, solution: apply_discount asks first; the client shows the question and
answers it.

    uv run lab mcp solutions/confirm.py --offline
"""

from typing import Annotated, Any

from mcp.server.mcpserver import Context, Elicit, ElicitationResult, MCPServer, Resolve
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import WRITE, run_confirm_cli
from ink_2026_winter_ai_course.workshops_v2.mcp.deals import DEALS, rep_for_token


class Confirm(BaseModel):
    """The rep's answer: yes or no."""

    confirm: bool


def ask_first(deal_id: str, percent: int) -> Elicit[Confirm]:
    """The question the server asks before it applies a discount."""
    return Elicit(f"Apply a {percent}% discount to {deal_id}?", Confirm)


def build_confirm_server() -> MCPServer | None:
    """Return an MCP server named "confirm" whose apply_discount asks the rep to confirm before
    it applies anything. None: not written yet."""
    server = MCPServer("confirm")

    @server.tool(annotations=WRITE)
    def apply_discount(
        ctx: Context,
        deal_id: str,
        percent: int,
        reply: Annotated[ElicitationResult[Confirm], Resolve(ask_first)],
    ) -> str:
        """Apply a discount to an open deal's annual value, after the rep confirms. Discounts
        above 15% need deal desk approval."""
        if reply.action != "accept" or not reply.data.confirm:
            return "The rep did not confirm. Nothing was changed."
        rep = rep_for_token((ctx.headers or {}).get("authorization"))
        if rep is None:
            raise ToolError("Missing or unknown token. Send Authorization: Bearer <token>.")
        return DEALS.discount(deal_id, percent, rep=rep)

    return server


def answer(question: dict[str, Any]) -> dict[str, Any]:
    """The client side: the rep's reply to one question a server asks. question has "message"
    and "requested_schema". Return {"action": "accept", "content": {...}}, or "decline"."""
    print(f"rep, asked: {question['message']} -> yes")
    return {"action": "accept", "content": {"confirm": True}}


if __name__ == "__main__":
    run_confirm_cli(build_confirm_server, answer)
