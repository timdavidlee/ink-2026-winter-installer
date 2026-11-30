"""Agent Flows lab, extended (the 60-minute version): flows built from more than one loop. Each
flow runs the four hard requests and is compared with the recorded baseline loop.

    uv run lab agent_flows extended.py --offline --flow nested    # Part 5: billing as a nested agent
    uv run lab agent_flows extended.py --offline --flow plan      # Part 6A: plan, then execute
    uv run lab agent_flows extended.py --offline --chat           # Part 6B: a billing chat, nested vs handoff
    uv run lab agent_flows extended.py --offline --flow stages    # Part 6C: a chain of two loops

Given to you: the two models, the requests, and the harness (_plumbing.py); every prompt,
schema, and message the models read (BILLING_PROMPT, Plan, PlanStep, CaseFile, ...; prompts.py);
the tools and BILLING_TOOLS (lab_tools.py); and the Store (telecom.py).
This file is the solution to extended.py.
"""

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
    billing = create_agent(
        large, pick(tools, (*BILLING_TOOLS, "lookup_policy")), system_prompt=BILLING_PROMPT
    )

    def investigate_billing(question: str) -> str:
        result = billing.invoke({"messages": [HumanMessage(question)]})
        return result["messages"][-1].text

    return StructuredTool.from_function(investigate_billing, description=INVESTIGATE_BILLING_DOC)


def build_nested(
    small: FlowModel, large: FlowModel, tools: list[BaseTool], store: Store, checkpointer=None
):
    """Part 5: the baseline loop, with the billing tools moved into a subagent."""
    parent_tools = [t for t in tools if t.name not in BILLING_TOOLS] + [billing_tool(large, tools)]
    return create_agent(large, parent_tools, system_prompt=SYSTEM_PROMPT, checkpointer=checkpointer)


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
    planner = large.with_structured_output(Plan, method="json_schema")
    tools_by_name = {t.name: t for t in tools}

    def plan(state: PlanState) -> dict:
        question = state["messages"][-1].text
        return {
            "plan": planner.invoke(plan_messages(question)),
            "done": [],
            "replans": 0,
        }

    def execute(state: PlanState) -> dict:
        done = list(state["done"])
        for step in state["plan"].steps:
            done.append(run_step(step, tools_by_name))
            if is_surprising(done[-1]):
                return {"done": done, "surprise": True}
        return {"done": done, "surprise": not state["plan"].complete}

    def after_execute(state: PlanState) -> str:
        if state["surprise"] and state["replans"] < MAX_REPLANS:
            return "replan"
        return "reply"

    def replan(state: PlanState) -> dict:
        question = state["messages"][0].text
        plan = planner.invoke(replan_messages(question, state["done"]))
        return {"plan": plan, "replans": state["replans"] + 1}

    def reply(state: PlanState) -> dict:
        question = state["messages"][0].text
        return {"messages": [small.invoke(reply_messages(question, state["done"]))]}

    graph = StateGraph(PlanState)
    graph.add_node("plan", plan)
    graph.add_node("execute", execute)
    graph.add_node("replan", replan)
    graph.add_node("reply", reply)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "execute")
    graph.add_conditional_edges("execute", after_execute, ["replan", "reply"])
    graph.add_edge("replan", "execute")
    graph.add_edge("reply", END)
    return graph.compile()


# --- Part 6B: handoff ---------------------------------------------------------------------


class HandoffState(AgentState):
    active: NotRequired[str]  # "billing" once the general agent has handed off


def build_handoff(
    small: FlowModel, large: FlowModel, tools: list[BaseTool], store: Store, checkpointer=None
):
    """Part 6B: one agent whose prompt and tools switch to the billing specialist's after the
    general agent calls transfer_to_billing. The switch is kept in state, so it lasts for
    every later turn of the conversation (the checkpointer keeps the state between turns)."""

    def transfer_to_billing(runtime: ToolRuntime) -> Command:
        return Command(
            update={
                "active": "billing",
                "messages": [ToolMessage(TRANSFERRED, tool_call_id=runtime.tool_call_id)],
            }
        )

    transfer = StructuredTool.from_function(transfer_to_billing, description=HANDOFF_DOC)
    general = [t for t in tools if t.name not in BILLING_TOOLS] + [transfer]
    billing = pick(tools, (*BILLING_TOOLS, "lookup_policy"))

    @wrap_model_call
    def active_agent(request, handler):
        if request.state.get("active") == "billing":
            request = request.override(system_prompt=BILLING_CHAT_PROMPT, tools=billing)
        else:
            request = request.override(tools=general)
        return handler(request)

    return create_agent(
        large,
        [*general, *pick(tools, BILLING_TOOLS)],
        system_prompt=SYSTEM_PROMPT,
        middleware=[active_agent],
        state_schema=HandoffState,
        checkpointer=checkpointer,
    )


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
    account = store.account(case.account_id)
    if account is None:
        return [f"no account {case.account_id}"]
    problems = []
    for issue in case.issues:
        if issue.charge_id and not store.one(
            "SELECT 1 AS x FROM charges WHERE charge_id = ? AND account_id = ?",
            (issue.charge_id, case.account_id),
        ):
            problems.append(f"{issue.kind}: no charge {issue.charge_id} on the account")
        if issue.outage_id and not store.one(
            "SELECT 1 AS x FROM outages WHERE outage_id = ? AND region = ?",
            (issue.outage_id, account["region"]),
        ):
            problems.append(f"{issue.kind}: no outage {issue.outage_id} in {account['region']}")
        if issue.plan_id and not store.one(
            "SELECT 1 AS x FROM plans WHERE plan_id = ?", (issue.plan_id,)
        ):
            problems.append(f"{issue.kind}: no plan {issue.plan_id}")
        if issue.kind == "duplicate_charge" and not issue.charge_id:
            problems.append("duplicate_charge: no charge id")
    return problems


def build_stages(small: FlowModel, large: FlowModel, tools: list[BaseTool], store: Store):
    """Part 6C: investigate (a read-only loop that returns a typed case file), validate the case
    file in code, then resolve (a loop that acts, given only the case file)."""
    investigator = create_agent(
        large,
        pick(tools, READ_TOOLS),
        system_prompt=INVESTIGATE_PROMPT,
        response_format=ProviderStrategy(CaseFile),
    )
    resolver = create_agent(large, pick(tools, WRITE_TOOLS), system_prompt=RESOLVE_PROMPT)

    def investigate(state: StagesState) -> dict:
        question = state["messages"][-1].text
        result = investigator.invoke({"messages": [HumanMessage(question)]})
        return {"case_file": result["structured_response"]}

    def validate(state: StagesState) -> dict:
        return {"problems": validate_case_file(state["case_file"], store)}

    def after_validate(state: StagesState) -> str:
        return "stop" if state["problems"] else "resolve"

    def resolve(state: StagesState) -> dict:
        result = resolver.invoke({"messages": [case_file_message(state["case_file"])]})
        return {"messages": result["messages"][1:]}

    def stop(state: StagesState) -> dict:
        text = "We could not confirm the details of your request. A person will follow up today."
        return {"messages": [AIMessage(text)]}

    graph = StateGraph(StagesState)
    graph.add_node("investigate", investigate)
    graph.add_node("validate", validate)
    graph.add_node("resolve", resolve)
    graph.add_node("stop", stop)
    graph.add_edge(START, "investigate")
    graph.add_edge("investigate", "validate")
    graph.add_conditional_edges("validate", after_validate, ["resolve", "stop"])
    graph.add_edge("resolve", END)
    graph.add_edge("stop", END)
    return graph.compile()


FLOWS = {"nested": build_nested, "plan": build_plan, "stages": build_stages}
CHATS = {"nested": build_nested, "handoff": build_handoff}

if __name__ == "__main__":
    run_extended_cli(FLOWS, CHATS)
