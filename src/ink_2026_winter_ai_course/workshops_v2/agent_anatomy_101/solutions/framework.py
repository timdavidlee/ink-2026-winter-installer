"""Part 3 solution: the same agent with create_agent, a before_model hook, and a checkpointer.

uv run lab agent_anatomy_101 solutions/framework.py --offline --memory
"""

from typing import Any

from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import before_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.runtime import Runtime

from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101._plumbing import (
    SYSTEM_PROMPT,
    run_framework_cli,
)


@before_model
def show_state(state: AgentState, runtime: Runtime) -> None:
    """Print, before every model call, how many messages go in and the tokens used so far."""
    messages = state["messages"]
    used = sum(
        (m.usage_metadata or {}).get("total_tokens", 0)
        for m in messages
        if isinstance(m, AIMessage)
    )
    print(f"  before_model: {len(messages)} messages, {used:,} tokens used so far")


def build_agent(model: BaseChatModel, tools: list[BaseTool]) -> Any:
    """Return the agent: the model, the tools, and the system prompt, in one create_agent call."""
    return create_agent(
        model,
        tools,
        system_prompt=SYSTEM_PROMPT,
        middleware=[show_state],
        checkpointer=InMemorySaver(),  # keeps each thread_id's messages between turns
    )


if __name__ == "__main__":
    run_framework_cli(build_agent)
