"""Stretch Part 7: a small-model tool. answer_policy_question(question) answers one question
about the policy wording with one short call: no reasoning, a fixed prompt, and a typed answer.
The agent then calls it in place of get_policy, so the 2,700-token wording never enters the
agent's own context.

    uv run lab agent_optimization policy_tool.py --offline          # the 5 labeled questions, 3 runs each
    uv run lab agent_optimization policy_tool.py --offline --agent  # the agent with the tool, on 2 requests
    uv run lab agent_optimization policy_tool.py                    # live (needs OPENROUTER_API_KEY)
"""

from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage  # noqa: F401
from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.workshops_v2.agent_optimization._plumbing import (
    POLICY_WORDING_TEXT,  # noqa: F401  (the whole wording, about 2,700 tokens)
    response_format,  # noqa: F401  (response_format(PolicyAnswer) asks for this shape)
    run_policy_cli,
)

POLICY_PROMPT = (
    "You answer one question about Steppe Mutual's policy wording, below. Answer only from the "
    "wording. If the wording does not say, set covered to 'not in the wording'.\n\n"
)


class PolicyAnswer(BaseModel):
    answer: str = Field(description="The answer in one or two sentences, with amounts")
    section: str = Field(description="The wording's section, for example B4")
    covered: Literal["yes", "no", "partly", "not in the wording"]


def answer_policy_question(small_model: BaseChatModel, question: str) -> PolicyAnswer:
    """Answer one policy question with one call to the small model."""
    # TODO Step 9.
    raise NotImplementedError("Step 9: write answer_policy_question")


if __name__ == "__main__":
    run_policy_cli(answer_policy_question, PolicyAnswer)
