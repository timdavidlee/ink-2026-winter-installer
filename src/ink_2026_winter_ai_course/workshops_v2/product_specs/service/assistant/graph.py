"""The credit desk assistant: a LangChain agent with the two tools."""

from langchain.agents import create_agent

from assistant.prompts import SYSTEM_PROMPT
from assistant.tools import make_tools


def build_graph(model, client):
    """A compiled agent graph. Invoke it with {"messages": [...]}."""
    return create_agent(model, tools=make_tools(client), system_prompt=SYSTEM_PROMPT)
