"""Agent Anatomy 101 lab: Dala Market's support agent, built one part at a time.

    uv run lab agent_anatomy_101 starter.py --offline                  # one turn, replayed, no key
    uv run lab agent_anatomy_101 starter.py --offline --test           # the five test questions
    uv run lab agent_anatomy_101 starter.py                            # live (needs OPENROUTER_API_KEY)
    uv run lab agent_anatomy_101 starter.py --offline --max-tokens 220 # Part 2: a short reply limit
    uv run lab agent_anatomy_101 starter.py --offline --runaway        # Part 2: add the endless tool

Given to you (in _plumbing.py):
    the model:   ChatOpenRouter(model=MODEL_ID) with reasoning on; offline it replays
    the tools:   lookup_order(order_id), check_refund_eligibility(order_id), in lab_tools.py
                 (lookup_order itself is written in shop.py, in make_tools)
    the ceiling: the plumbing stops any run at CEILING (25) model calls. Do not raise it
    the printing: each model call's channels, then the message list and the number of steps
    the tests:   --test runs five customer questions through your run_turn and gives a score

Yours: SYSTEM_PROMPT, TOOLS, and run_turn below.
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage  # noqa: F401
from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101._plumbing import (
    CEILING,  # noqa: F401
    MODEL_ID,  # noqa: F401
    run_cli,
)

# The first message of every turn: who the agent is. Step 3 adds to it.
SYSTEM_PROMPT = (
    "You are the support agent for Dala Market, an online store. "
    "Today is 2026-11-20. Use the tools."
)

# The names of the tools your agent gets, from lab_tools.py. Steps 2 and 4 add to it.
TOOLS: list[str] = ["lookup_order", "check_refund_eligibility"]

# Stretch, tool failure: the text lookup_order raises when an order does not exist.
# {order_id} becomes the order number.
LOOKUP_ERROR = "No order {order_id}. Do not guess. Ask the customer to check the order number."

MAX_STEPS = 5  # Part 2: our own step budget, well under the ceiling of 25


def run_turn(
    model: BaseChatModel, messages: list[BaseMessage], tools: list[BaseTool]
) -> list[BaseMessage]:
    """Run one turn of the agent. Append every message to `messages` and return it.
    `messages` starts with the system prompt and the customer's question. `tools` holds
    the tools named in TOOLS."""
    tools_by_name = {t.name: t for t in tools}
    model_with_tools = model.bind_tools(tools)
    step = 0
    total_input = 0
    while True:
        if step == MAX_STEPS:
            messages.append(
                AIMessage(
                    f"I stopped after {MAX_STEPS} steps without finishing. "
                    "A person from our team will follow up."
                )
            )
            print(f"BUDGET: stopped after {MAX_STEPS} steps")
            break
        ai = model_with_tools.invoke(messages)
        step += 1
        messages.append(ai)
        step_input = (ai.usage_metadata or {}).get("input_tokens", 0)
        total_input += step_input
        print(f"input tokens: {step_input:,} this step, {total_input:,} so far")
        if ai.response_metadata.get("finish_reason") == "length":
            print("WARNING: this reply hit max_tokens and was cut off")
        if not ai.tool_calls:
            break
        for call in ai.tool_calls:
            try:
                result = tools_by_name[call["name"]].invoke(call["args"])
            except Exception as e:  # the error goes back to the model as a tool result
                result = f"Error: {e}"
            messages.append(ToolMessage(content=str(result), tool_call_id=call["id"]))
    return messages


if __name__ == "__main__":
    run_cli(run_turn, SYSTEM_PROMPT, TOOLS, LOOKUP_ERROR)
