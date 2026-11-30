"""Step 7: the wait the policyholder feels. Three requests go through your
answer(); every line it puts on the screen is shown with the time it appeared.

    uv run lab agent_optimization streaming.py --offline   # replay the recorded runs, no key
    uv run lab agent_optimization streaming.py             # live (needs OPENROUTER_API_KEY)

Offline, the times are the recorded ones: each model call takes as long as it took live.
The agent is the one starter.py describes.
"""

from collections.abc import Callable
from typing import Any

from langchain_core.messages import HumanMessage

from ink_2026_winter_ai_course.workshops_v2.agent_optimization._plumbing import (
    run_stream_cli,
    status_line,  # noqa: F401  (Step 7c)
)


def answer(agent: Any, question: str, say: Callable[[str], None]) -> None:
    """Answer one question. say(text) puts a line on the policyholder's screen."""
    result = agent.invoke({"messages": [HumanMessage(question)]})
    say(result["messages"][-1].text)


if __name__ == "__main__":
    run_stream_cli(answer)
