"""Stretch Part 7, solved: one small-model call with a fixed, cached prompt and a typed answer.

uv run lab agent_optimization solutions/policy_tool.py --offline
uv run lab agent_optimization solutions/policy_tool.py --offline --agent
"""

from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.workshops_v2.agent_optimization._plumbing import (
    POLICY_WORDING_TEXT,
    response_format,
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
    prompt = {
        "type": "text",
        "text": POLICY_PROMPT + POLICY_WORDING_TEXT,
        "cache_control": {"type": "ephemeral"},
    }
    reply = small_model.bind(response_format=response_format(PolicyAnswer)).invoke(
        [SystemMessage(content=[prompt]), HumanMessage(question)]
    )
    return PolicyAnswer.model_validate_json(reply.text)


if __name__ == "__main__":
    run_policy_cli(answer_policy_question, PolicyAnswer)
