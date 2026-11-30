"""Agent Flows lab, extended (the 60-minute version): flows built from more than one loop. Each
flow runs the four hard requests and is compared with the recorded baseline loop.

    uv run lab agent_flows extended.py --offline --flow nested    # Part 5: billing as a nested agent
    uv run lab agent_flows extended.py --offline --flow plan      # Part 6A: plan, then execute
    uv run lab agent_flows extended.py --offline --chat           # Part 6B: a billing chat, nested vs handoff
    uv run lab agent_flows extended.py --offline --flow stages    # Part 6C: a chain of two loops

Given to you: the two models, the requests, and the harness (_plumbing.py); every prompt,
schema, and message the models read (BILLING_PROMPT, Plan, PlanStep, CaseFile, ...; prompts.py);
the tools and BILLING_TOOLS (lab_tools.py); and the Store (telecom.py).
Yours: the functions marked TODO.
"""

# ruff: noqa: F401

from typing import NotRequired

from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import wrap_model_call
from langchain.agents.structured_output import ProviderStrategy
from langchain.tools import ToolRuntime
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import Command

from ink_2026_winter_ai_course.workshops_v2.agent_flows._plumbing import FlowModel, run_extended_cli
from ink_2026_winter_ai_course.workshops_v2.agent_flows.lab_tools import BILLING_TOOLS
from ink_2026_winter_ai_course.workshops_v2.agent_flows.prompts import (
    BILLING_CHAT_PROMPT,
    BILLING_PROMPT,
    HANDOFF_DOC,
    INVESTIGATE_BILLING_DOC,
    INVESTIGATE_PROMPT,
    RESOLVE_PROMPT,
    SYSTEM_PROMPT,
    TRANSFERRED,
    CaseFile,
    Plan,
    PlanStep,
    case_file_message,
    plan_messages,
    replan_messages,
    reply_messages,
)
from ink_2026_winter_ai_course.workshops_v2.agent_flows.telecom import Store

READ_TOOLS = ("get_account", "get_bill", "check_outage", "list_plans", "lookup_policy")
WRITE_TOOLS = ("refund_charge", "apply_outage_credit", "change_plan", "lookup_policy")
MAX_REPLANS = 2


def pick(tools: list[BaseTool], names) -> list[BaseTool]:
    """The tools with these names, in the order given."""
    by_name = {t.name: t for t in tools}
    return [by_name[n] for n in names]


# --- Part 5: nest a loop ------------------------------------------------------------------


def billing_tool(large: FlowModel, tools: list[BaseTool]) -> BaseTool:
    """Part 5: the billing subagent, wrapped as one tool. The parent sees only its answer."""
    # TODO Part 5.
    raise NotImplementedError("Part 5: write billing_tool")


def build_nested(
    small: FlowModel, large: FlowModel, tools: list[BaseTool], store: Store, checkpointer=None
):
    """Part 5: the baseline loop, with the billing tools moved into a subagent."""
    # TODO Part 5.
    raise NotImplementedError("Part 5: write build_nested")


# --- Part 6A: plan, then execute ----------------------------------------------------------


class PlanState(MessagesState):
    """What flows through the plan graph: the plan, the steps done so far, how many times it
    re-planned, and whether the last step surprised it."""

    plan: Plan
    done: list[str]  # every step that ran, with what it returned
    replans: int
    surprise: bool  # a step failed, or the plan stopped early: plan again


def run_step(step: PlanStep, tools_by_name: dict[str, BaseTool]) -> str:
    """Run one plan step with plain code and return what the tool said."""
    tool = tools_by_name[step.tool]
    args = {k: v for k, v in step.model_dump().items() if k in tool.args and v is not None}
    try:
        result = tool.invoke(args)
    except Exception as e:  # a missing argument: the plan could not know the value
        result = f"Error: {type(e).__name__}: {str(e).splitlines()[0]}"
    return f"{step.tool}({args}) -> {result}"


def is_surprising(result: str) -> bool:
    """A step the plan did not expect: a refusal, a missing record, or an error."""
    said = result.split(" -> ", 1)[1]
    return said.startswith(("Refused", "No ", "Error"))


def build_plan(small: FlowModel, large: FlowModel, tools: list[BaseTool], store: Store):
    """Part 6A: the large model writes the whole plan once; plain code runs it; the planner is
    called again only when a step surprises it; the small model writes the reply."""
    # TODO Part 6A.
    raise NotImplementedError("Part 6A: write build_plan")


# --- Part 6B: handoff ---------------------------------------------------------------------


class HandoffState(AgentState):
    active: NotRequired[str]  # "billing" once the general agent has handed off


def build_handoff(
    small: FlowModel, large: FlowModel, tools: list[BaseTool], store: Store, checkpointer=None
):
    """Part 6B: one agent whose prompt and tools switch to the billing specialist's after the
    general agent calls transfer_to_billing. The switch is kept in state, so it lasts for
    every later turn of the conversation (the checkpointer keeps the state between turns)."""

    # TODO Part 6B.
    raise NotImplementedError("Part 6B: write build_handoff")


# --- Part 6C: a chain of loops ------------------------------------------------------------


class StagesState(MessagesState):
    """What flows through the stages: the investigator's case file and the problems the
    validation found."""

    case_file: CaseFile
    problems: list[str]


def validate_case_file(case: CaseFile, store: Store) -> list[str]:
    """Check the case file against the records before anything acts on it. Return the problems
    found, one string each; an empty list means the case file matches the records, so resolve
    runs."""
    # TODO Part 6C.
    raise NotImplementedError("Part 6C: write validate_case_file")


def build_stages(small: FlowModel, large: FlowModel, tools: list[BaseTool], store: Store):
    """Part 6C: investigate (a read-only loop that returns a typed case file), validate the case
    file in code, then resolve (a loop that acts, given only the case file)."""
    # TODO Part 6C.
    raise NotImplementedError("Part 6C: write build_stages")


FLOWS = {"nested": build_nested, "plan": build_plan, "stages": build_stages}
CHATS = {"nested": build_nested, "handoff": build_handoff}

if __name__ == "__main__":
    run_extended_cli(FLOWS, CHATS)
