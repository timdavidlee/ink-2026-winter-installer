"""Stretch Part 7: force the first step. tool_choice is the bluntest lever: on the first model
call, the model must call one named tool. On the edited catalog, no routes.

    uv run lab tool_management first_step.py --offline   # replay the recorded runs, no key
    uv run lab tool_management first_step.py             # live (needs OPENROUTER_API_KEY)
"""

from collections.abc import Callable

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call
from langchain_core.messages import AIMessage

from ink_2026_winter_ai_course.workshops_v2.tool_management._stretch_plumbing import (
    run_first_step_cli,
)


@wrap_model_call
def first_step(request: ModelRequest, handler: Callable) -> ModelResponse:
    """Step 10: on the first model call of a request only, make the model call
    hr_get_employee, the employee lookup."""
    if not any(isinstance(m, AIMessage) for m in request.messages):
        request = request.override(tool_choice="hr_get_employee")
    return handler(request)


if __name__ == "__main__":
    run_first_step_cli(first_step)
