"""Stretch Part 6, solved: ask which claim, and get a person's yes before any payout is sent.

uv run lab agent_optimization solutions/ask.py --offline
uv run lab agent_optimization solutions/ask.py --offline --check
"""

from langchain.agents.middleware import AgentMiddleware, HumanInTheLoopMiddleware

from ink_2026_winter_ai_course.workshops_v2.agent_optimization._plumbing import run_ask_cli

ASK_RULE = (
    "If a request could mean more than one claim and the tools cannot settle which, do not "
    "choose one. Ask once, and list the claims it could mean with their IDs and amounts."
)


def approval() -> list[AgentMiddleware]:
    """Pause before issue_payout runs, so a person can approve, edit, or reject it."""
    return [HumanInTheLoopMiddleware(interrupt_on={"issue_payout": True})]


if __name__ == "__main__":
    run_ask_cli(ASK_RULE, approval)
