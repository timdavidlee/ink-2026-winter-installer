"""Stretch Part 5: a sub-agent per domain. The 8 HR tools move behind one tool, ask_hr, whose
body is an agent of its own. Your Part 3 routes still apply: a route that showed HR tools now
shows ask_hr.

    uv run lab tool_management subagent.py --offline   # replay the recorded runs, no key
    uv run lab tool_management subagent.py             # live (needs OPENROUTER_API_KEY)

Given to you (in _stretch_plumbing.py): the HR agent, Haiku with the 8 HR tools and a short
prompt of its own. It knows only the question it is given.
"""

from typing import Any

from ink_2026_winter_ai_course.workshops_v2.tool_management._stretch_plumbing import (
    run_subagent_cli,
)


def ask_hr(hr_agent: Any, question: str) -> str:
    """Step 8: send `question` to the HR agent and return its final answer as text."""
    return "ask_hr is not written yet."


if __name__ == "__main__":
    run_subagent_cli(ask_hr)
