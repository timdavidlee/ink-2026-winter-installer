"""Stretch Part 8, solved: clear old tool results at a threshold, keeping the newest one.

uv run lab agent_optimization solutions/long_session.py --offline
"""

from langchain.agents.middleware import AgentMiddleware, ClearToolUsesEdit, ContextEditingMiddleware

from ink_2026_winter_ai_course.workshops_v2.agent_optimization._plumbing import run_long_cli

TRIGGER = 3_000  # tokens of history before old tool results are cleared
KEEP = 1  # the newest tool result always stays


def context_edits() -> list[AgentMiddleware]:
    """Clear old tool results once the history passes TRIGGER tokens."""
    return [ContextEditingMiddleware(edits=[ClearToolUsesEdit(trigger=TRIGGER, keep=KEEP)])]


if __name__ == "__main__":
    run_long_cli(context_edits)
