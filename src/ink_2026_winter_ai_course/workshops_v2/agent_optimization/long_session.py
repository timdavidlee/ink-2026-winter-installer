"""Stretch Part 8: long sessions. One conversation of 15 turns from Aigerim Sadykova. The
plumbing adds a second cache marker on the newest message, so the history is cached too, and
prints every model call's input tokens and cache reads.

    uv run lab agent_optimization long_session.py --offline   # replay the recorded run, no key
    uv run lab agent_optimization long_session.py             # live (needs OPENROUTER_API_KEY)
"""

from langchain.agents.middleware import AgentMiddleware

from ink_2026_winter_ai_course.workshops_v2.agent_optimization._plumbing import run_long_cli


def context_edits() -> list[AgentMiddleware]:
    """Step 10: middleware that clears old tool results once the history passes a threshold."""
    return []


if __name__ == "__main__":
    run_long_cli(context_edits)
