"""Stretch Part 6: a built-in selector. Before each model call, a small model picks the tools
the agent's model may see, from the 29 tools of the edited catalog (no routes).

    uv run lab tool_management selector.py --offline   # replay the recorded runs, no key
    uv run lab tool_management selector.py             # live (needs OPENROUTER_API_KEY)

The small model is Haiku with no reasoning, recorded and replayed like the agent's.
"""

from langchain.agents.middleware import AgentMiddleware, LLMToolSelectorMiddleware
from langchain_core.language_models import BaseChatModel

from ink_2026_winter_ai_course.workshops_v2.tool_management._stretch_plumbing import (
    run_selector_cli,
)


def selector(small_model: BaseChatModel) -> list[AgentMiddleware]:
    """Step 9: the middleware that picks the tools for each model call."""
    return [
        LLMToolSelectorMiddleware(
            model=small_model,
            max_tools=6,
            always_include=["create_ticket"],
            on_parsing_failure="all",
        )
    ]


if __name__ == "__main__":
    run_selector_cli(selector)
