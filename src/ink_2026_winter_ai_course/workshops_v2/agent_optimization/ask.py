"""Stretch Part 6: ask instead of guessing. Nurlan Bekov has three approved claims and writes
"Please pay out my claim." The agent can now send money: it has an issue_payout tool.

    uv run lab agent_optimization ask.py --offline           # three runs of the conversation, no key
    uv run lab agent_optimization ask.py --offline --check   # step 8: do clear requests still get answers?
    uv run lab agent_optimization ask.py                     # live (needs OPENROUTER_API_KEY)

The agent is the one starter.py describes, plus issue_payout. A second turn ("The windscreen
one, please.") is sent only when the agent asks which claim. Any pause for approval is answered
"approve" by the plumbing, standing in for an adjuster.
"""

from langchain.agents.middleware import AgentMiddleware

from ink_2026_winter_ai_course.workshops_v2.agent_optimization._plumbing import run_ask_cli

# Step 8b, "Write the rule down": one line for the system prompt, for requests that could mean
# more than one claim.
ASK_RULE = ""


def approval() -> list[AgentMiddleware]:
    """Step 8a, "Get a person's yes": middleware that pauses before a tool runs, so a person can
    say yes first."""
    return []


if __name__ == "__main__":
    run_ask_cli(ASK_RULE, approval)
