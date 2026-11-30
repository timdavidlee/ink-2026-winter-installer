"""Hello, agent world: one question to a small LangChain agent, to show everything is connected.

    uv run python hello_agent_world.py
    uv run python hello_agent_world.py "What computer am I on?"

It needs your OpenRouter key in `.env` (see the SETUP page for your laptop). If it prints the tools it called and an
answer with a coffee joke, then Python, the packages, your key, and the network all work.
Each run picks one small model at random, and says which. One run costs well under one cent.
"""

import argparse
import platform
import random
from datetime import datetime

from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from ink_2026_winter_ai_course.llm import get_api_key, get_chat_model

# Small, cheap models on OpenRouter that can call tools: OpenRouter's model ID -> the model's name.
# One key reaches all of them.
MODELS = {
    "anthropic/claude-haiku-5.5": "Claude Haiku 5.5",
    "openai/gpt-6-luna": "GPT-6 Luna",
    "z-ai/glm-5.3-flash": "GLM 5.3 Flash",
    "deepseek/deepseek-v4.1-flash": "DeepSeek V4.1 Flash",
}
SYSTEM_PROMPT = (
    "You are a friendly assistant who checks that a workshop laptop is set up. "
    "You are the model {name}, and you run through OpenRouter: say so in your first sentence. "
    "Use your tools to answer; never guess the time or the system. "
    "Keep the answer to four sentences or fewer, and end with a short joke about coffee."
)
QUESTION = "What time is it here, in which timezone, and what system am I running on?"


@tool
def get_local_timezone() -> str:
    """Return this computer's local time, its timezone name, and its offset from UTC."""
    now = datetime.now().astimezone()
    return f"local time {now:%Y-%m-%d %H:%M}, timezone {now.tzname()}, UTC offset {now:%z}"


@tool
def get_system_info() -> str:
    """Return this computer's operating system, processor type, and Python version."""
    system = f"{platform.system()} {platform.release()}"
    if "microsoft" in platform.release().lower():
        system += " (WSL)"
    return f"system {system}, processor {platform.machine()}, Python {platform.python_version()}"


def ask(model_id: str, question: str) -> None:
    """Ask one model the question, and print the tools it called and its answer."""
    name = MODELS[model_id]
    agent = create_agent(
        get_chat_model(model_id),
        [get_local_timezone, get_system_info],
        system_prompt=SYSTEM_PROMPT.format(name=name),
    )
    print(f"You are talking to {name} ({model_id}) through OpenRouter.")
    print(f"You:   {question}")
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    for message in result["messages"]:
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                print(f"Tool:  {call['name']}()")
    print(f"Agent: {result['messages'][-1].text}")


def main() -> None:
    # Read the question first, so --help prints the usage and stops before any model call.
    parser = argparse.ArgumentParser(
        description="Ask a small agent one question, to check your setup."
    )
    parser.add_argument(
        "question", nargs="*", help="your question (default: the time and your system)"
    )
    question = " ".join(parser.parse_args().question) or QUESTION
    try:
        get_api_key()
    except RuntimeError as no_key:
        raise SystemExit(
            f"{no_key}. Put your key in .env: see your SETUP page, part 4.1."
        ) from None
    # One model can be switched off for a while. Try them in a random order until one answers.
    for model_id in random.sample(list(MODELS), k=len(MODELS)):
        try:
            return ask(model_id, question)
        except Exception as error:  # the provider's error types vary: show it, try the next
            print(f"       {MODELS[model_id]} did not answer ({type(error).__name__}: {error})\n")
    raise SystemExit(
        "No model answered. Check your key and your network: 'Common problems' in your SETUP page."
    )


if __name__ == "__main__":
    main()
