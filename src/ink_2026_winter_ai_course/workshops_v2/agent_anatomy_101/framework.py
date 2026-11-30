"""Part 3 (stretch): the same agent, built with LangChain's create_agent.

    uv run lab agent_anatomy_101 framework.py --offline            # one turn; compare with your hand loop
    uv run lab agent_anatomy_101 framework.py --offline --memory   # a second turn on the same thread_id

The plumbing gives build_agent the same model and tools as starter.py, and calls
agent.invoke(..., config=THREAD) once per turn. Yours: the TODOs below.
"""

from typing import Any

from langchain.agents import create_agent  # noqa: F401
from langchain.agents.middleware import before_model  # noqa: F401
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101._plumbing import (
    SYSTEM_PROMPT,  # noqa: F401
    run_framework_cli,
)


def build_agent(model: BaseChatModel, tools: list[BaseTool]) -> Any:
    """Return the agent: the model, the tools, and the system prompt, in one create_agent call."""
    # TODO Step 9a: build it with create_agent.
    # TODO Step 9b: add a before_model hook that prints the message count and the
    #      running token usage.
    # TODO Step 9c: add a checkpointer, so a second turn remembers the first.
    raise NotImplementedError("Step 9a: build the agent with create_agent")


if __name__ == "__main__":
    run_framework_cli(build_agent)
