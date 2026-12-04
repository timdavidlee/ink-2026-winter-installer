"""The proposer: a stronger model reads one cluster of failing traces plus the whole system, and
returns typed suggestions, each one change to one lever.

Two levers are text the loop can apply on its own: `prompt` (a new system prompt) and `tool_edit`
(a new description for a tool or one of its parameters). Every other lever needs a person:
`tool_code` (a change to a tool's Python), `database`, `policy` (a business decision nobody has
made), and `fix_eval` (the eval's expected answer is wrong). The loop logs those as skipped.
"""

import inspect
import json
from typing import Any, Literal

from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.auto_hillclimb import resort
from ink_2026_winter_ai_course.workshops_v2.auto_hillclimb.agent import Config, tools_for
from ink_2026_winter_ai_course.workshops_v2.shared.harness import LabModel, Recording

PROPOSER_ID = "anthropic/claude-sonnet-5.5"
PROPOSER_REASONING = "medium"
PROPOSER_MAX_TOKENS = 8000
AUTO_LEVERS = {"prompt", "tool_edit"}
HUMAN_LEVERS = {"tool_code", "database", "policy", "fix_eval"}


class Suggestion(BaseModel):
    """One change to one lever, with the failing cases it is meant to fix."""

    lever: Literal["prompt", "tool_edit", "tool_code", "database", "policy", "fix_eval"]
    target: str = Field(
        description='for prompt: "prompt"; for tool_edit: a tool name, or "tool.param" for one '
        "parameter; otherwise the tool, table, policy, or case it is about"
    )
    new_text: str = Field(
        description="for prompt and tool_edit: the complete new text of the target, which "
        "replaces the old text; otherwise the recommendation for the person who owns it"
    )
    rationale: str = Field(description="what in the traces points to this lever")
    evidence: list[str] = Field(description="the case IDs it is meant to fix")
    risk: str = Field(description="what it could break")
    needs_human: bool = Field(description="true for tool_code, database, policy, and fix_eval")


class Suggestions(BaseModel):
    """One to three suggestions for this cluster, the most likely fix first."""

    suggestions: list[Suggestion]


INSTRUCTIONS = """\
You improve a ski resort's guest-services agent. You read one cluster of failing eval cases
(each with a trace of one failing run and why the check failed) and the whole system: the system
prompt, the tools as the model sees them, and the tools' Python code. You propose changes.

How to diagnose, from the bottom up; stop at the first "no":
1. Is the expected answer right, given the tools' code and data? No: fix_eval (needs a person).
2. Has someone decided the rule the case expects? If nothing in the code or the reference pages
   supports it, no: policy (needs a person).
3. Does the tool return what it says it returns? A bug in a tool's code is tool_code (needs a
   person). If a clearer description would let the model use the tool correctly as it is, also
   suggest that tool_edit.
4. Could the model tell how to call the tool and read its result? No: tool_edit, a new
   description for the tool or one of its parameters.
5. Did the model know what was wanted? No: prompt.

Rules for your suggestions:
- Each suggestion is one change to one target. Give one to three, the most likely fix first.
- For prompt and tool_edit, new_text is the complete new text, ready to replace the old text.
  Keep everything in the old text that still holds.
- Write general fixes. Never copy a guest's wording or a case ID into new_text; a change that
  does is rejected.
- Cite the case IDs each suggestion is meant to fix in evidence.
- A change listed under "Already tried and reverted" made the score worse: don't repeat it.
"""


def system_description(config: Config) -> str:
    """The system as the proposer sees it: the prompt, the tool schemas, and resort.py.

    resort.py goes in whole, so any edit to it, a comment included, changes this request: the
    offline replay then stops at NoRecording until the loop is recorded again."""
    schemas = [convert_to_openai_tool(t)["function"] for t in tools_for(config)]
    return "\n".join(
        [
            "## The system prompt (target: prompt)",
            config.prompt.strip(),
            "",
            "## The tools as the model sees them (target: the tool, or tool.param)",
            *(json.dumps(s, ensure_ascii=False) for s in schemas),
            "",
            "## resort.py: the tools' code and the resort's data (the agent cannot see this)",
            inspect.getsource(resort),
        ]
    )


def proposer_model() -> Any:
    return get_chat_model(
        PROPOSER_ID, reasoning={"effort": PROPOSER_REASONING}, max_tokens=PROPOSER_MAX_TOKENS
    )


def propose(
    config: Config,
    cluster: str,
    traces: list[str],
    reverted: list[str],
    rec: Recording,
    live: Any = None,
) -> tuple[list[Suggestion], tuple[int, int]]:
    """Ask the proposer for suggestions on one cluster's failing traces. Returns them and the
    input and output tokens the call used."""
    parts = [
        system_description(config),
        "",
        f"## Failing cases in the cluster {cluster!r}",
        *traces,
        "",
        "## Already tried and reverted",
        *(reverted or ["(nothing yet)"]),
    ]
    model = LabModel(
        recording=rec,
        live=live,
        settings={
            "proposer": PROPOSER_ID,
            "max_tokens": PROPOSER_MAX_TOKENS,
            "reasoning": PROPOSER_REASONING,
        },
        ceiling=1,
    )
    asked = model.with_structured_output(Suggestions, method="json_schema", include_raw=True)
    out = asked.invoke([("system", INSTRUCTIONS), ("human", "\n".join(parts))])
    if out["parsed"] is None:
        raise RuntimeError(f"the proposer's reply did not parse: {out['parsing_error']}")
    used = out["raw"].usage_metadata or {}
    return list(out["parsed"].suggestions), (
        used.get("input_tokens", 0),
        used.get("output_tokens", 0),
    )
