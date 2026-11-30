"""Stretch Part 4: tool search without losing the cache. The agent gets all 60 tools back, but
the model sees only the core set and a search over the rest.

    uv run lab tool_management search.py --offline --list grows   # step 5: found tools join the tool list
    uv run lab tool_management search.py --offline --list fixed   # step 6: the tool list never changes
    uv run lab tool_management search.py --list fixed             # live (needs OPENROUTER_API_KEY)

Given to you (in _stretch_plumbing.py): search_tools, a keyword search over the names and
descriptions of the tools outside CORE (no model), and for the fixed list describe_tool, which
returns one tool's full definition, and call_tool, which runs your call_tool below.
"""

from collections.abc import Callable

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call
from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.workshops_v2.tool_management._plumbing import pick  # noqa: F401  (step 5)
from ink_2026_winter_ai_course.workshops_v2.tool_management._stretch_plumbing import run_search_cli

# The ten tools the baseline traces called most (wrong picks left out): always visible.
CORE = [
    "create_ticket",
    "get_payslip",
    "get_reporting_line",
    "list_devices",
    "unlock_account",
    "request_access",
    "get_access_request",
    "report_lost_device",
    "get_hardware_order",
    "get_vpn_status",
]

# Step 7: one more line for the handbook, about when to search.
SEARCH_HINT = ""


@wrap_model_call
def visible_tools(request: ModelRequest, handler: Callable) -> ModelResponse:
    """Step 5 (--list grows): show the model the CORE tools and search_tools, then each tool
    search_tools has found so far (request.state["discovered"]), added at the end."""
    return handler(request)


def call_tool(tools: dict[str, BaseTool], name: str, arguments: dict) -> str:
    """Step 6 (--list fixed): run the catalog tool `name` with `arguments`. `tools` is every
    tool the agent may run, by name. Check the arguments first, and return any problem as text
    the model can act on."""
    return "call_tool is not written yet."


if __name__ == "__main__":
    run_search_cli(CORE, visible_tools, call_tool, SEARCH_HINT)
