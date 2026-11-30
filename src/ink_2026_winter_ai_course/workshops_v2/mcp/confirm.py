"""Stretch Part 8: ask the rep in the middle of a tool call.

    uv run lab mcp confirm.py --offline   # "Apply a 10% discount to D-2041.", 3 runs
    uv run lab mcp confirm.py             # live (needs OPENROUTER_API_KEY)

The agent is starter.py's (step 10), with your server's apply_discount in place of the deals
server's, and no approval middleware: your server asks the rep itself. A server that needs an
answer mid-call returns "input required" with its question; the client asks the person and
sends the same call again with the answer. MCPAdapter turns the question into a LangGraph
interrupt, and the plumbing passes it to your answer() and resumes the run.

Yours: build_confirm_server (the server side) and answer (the client side).
"""

from typing import Annotated, Any  # noqa: F401

from mcp.server.mcpserver import (  # noqa: F401
    Context,
    Elicit,
    ElicitationResult,
    MCPServer,
    Resolve,
)
from pydantic import BaseModel

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import WRITE, run_confirm_cli  # noqa: F401
from ink_2026_winter_ai_course.workshops_v2.mcp.deals import DEALS, rep_for_token  # noqa: F401


class Confirm(BaseModel):
    """The rep's answer: yes or no."""

    confirm: bool


def build_confirm_server() -> MCPServer | None:
    """Return an MCP server named "confirm" whose apply_discount asks the rep to confirm before
    it applies anything. None: not written yet."""
    return None


def answer(question: dict[str, Any]) -> dict[str, Any]:
    """The client side: the rep's reply to one question a server asks. question has "message"
    and "requested_schema". Return {"action": "accept", "content": {...}}, or "decline"."""
    return {"action": "decline"}


if __name__ == "__main__":
    run_confirm_cli(build_confirm_server, answer)
