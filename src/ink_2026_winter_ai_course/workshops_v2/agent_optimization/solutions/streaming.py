"""Step 7, solved: acknowledge at once, show each step, then the answer.

uv run lab agent_optimization solutions/streaming.py --offline
"""

from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from ink_2026_winter_ai_course.workshops_v2.agent_optimization._plumbing import (
    run_stream_cli,
    status_line,
)


def answer(agent: Any, question: str, say: Callable[[str], None]) -> None:
    """Answer one question. say(text) puts a line on the policyholder's screen."""
    say("Thanks, I'm checking that for you now.")
    updates = agent.stream({"messages": [HumanMessage(question)]}, stream_mode="updates")
    for update in updates:
        for data in update.values():
            for message in (data or {}).get("messages", []):
                if not isinstance(message, AIMessage):
                    continue
                for call in message.tool_calls:
                    say(status_line(call))
                if not message.tool_calls and message.text:
                    say(message.text)


if __name__ == "__main__":
    run_stream_cli(answer)
