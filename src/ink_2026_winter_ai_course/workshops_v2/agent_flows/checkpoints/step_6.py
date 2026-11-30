"""Agent Flows lab: Kestrel Mobile's support product, built as different flows and measured on
the same 15 requests.

    uv run lab agent_flows starter.py --offline --flow loop    # the recorded baseline: all through the loop
    uv run lab agent_flows starter.py --offline --routes       # Part 2: what your router picks
    uv run lab agent_flows starter.py --offline                # Part 2: your router into code paths
    uv run lab agent_flows starter.py --offline --only m4      # one request (ids are in data/requests.jsonl)
    uv run lab agent_flows starter.py                          # live (needs OPENROUTER_API_KEY)

Given to you:
    two models:   `large` is ChatOpenRouter(model=MODEL_ID), Sonnet 5.5, for the agent loop;
                  `small` is ChatOpenRouter(model=SMALL_MODEL_ID), Haiku 5.5, for the router.
                  Offline, both replay recorded replies (_plumbing.py)
    the prompts:  SYSTEM_PROMPT, ROUTER_PROMPT (Part 2), REWRITE_PROMPT, Rewrite, and
                  CHAIN_PROMPT (Part 4) (prompts.py)
    the tools:    get_account, get_bill, refund_charge, check_outage, apply_outage_credit,
                  list_plans, change_plan, lookup_policy, and policy_text (Part 4) (lab_tools.py)
    the store:    Store, with store.account(), store.active_outage(), store.bill_cents(); and
                  dollars(), DUE_DATE (Part 2) (telecom.py)
    the requests: 15 support requests, labeled easy, medium, hard, each with a check
                  (data/requests.jsonl)
    the harness:  runs every request 3 times and prints model calls, tokens, cost, seconds,
                  and pass or fail. The ceiling stops any run at 25 model calls (_plumbing.py)
    the baseline: build_loop below, the single agent loop. Its numbers are recorded in
                  results/loop.json
"""

import re
from typing import Literal

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage  # noqa: F401
from langgraph.graph import END, START, MessagesState, StateGraph
from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.workshops_v2.agent_flows._plumbing import FlowModel, run_cli
from ink_2026_winter_ai_course.workshops_v2.agent_flows.lab_tools import policy_text  # noqa: F401
from ink_2026_winter_ai_course.workshops_v2.agent_flows.prompts import (
    CHAIN_PROMPT,  # noqa: F401
    REWRITE_PROMPT,  # noqa: F401
    ROUTER_PROMPT,  # noqa: F401
    SYSTEM_PROMPT,
    Rewrite,  # noqa: F401
)
from ink_2026_winter_ai_course.workshops_v2.agent_flows.telecom import DUE_DATE, Store, dollars  # noqa: F401

# What each intent means. The router model reads this text, so it decides the routes.
INTENTS = (
    "outage_status: the customer only asks whether the network is down, or when "
    "service will be back. bill_amount: the customer only asks how much they owe, or when it "
    "is due. plan_change: the customer only wants to change their plan. other: anything "
    "else, including refunds, credits, questions about why a charge or a bill changed, and "
    "requests with more than one part."
)


class Route(BaseModel):
    """Where one support request goes."""

    intent: Literal["outage_status", "bill_amount", "plan_change", "other"] = Field(
        description=INTENTS
    )
    account_id: int | None = Field(
        description="The account number in the request, or null if there is none."
    )


class SupportState(MessagesState):
    """What flows through the graph: the messages, the route the router picked, and (Part 3)
    the cascade's draft and the tier that answered."""

    route: Route
    draft: list  # Part 3: the small model's messages
    tier: str | None  # Part 3: "small" or "large"


def build_loop(small: FlowModel, large: FlowModel, tools: list, store: Store):
    """The baseline: every request goes through one agent loop on the large model, with all
    eight tools."""
    return create_agent(large, tools, system_prompt=SYSTEM_PROMPT)


def classify(small: FlowModel, question: str) -> Route:
    """Ask the small model where one request goes. One model call; returns a Route."""
    router = small.with_structured_output(Route, method="json_schema")
    return router.invoke([SystemMessage(ROUTER_PROMPT), HumanMessage(question)])


def outage_status_reply(store: Store, account_id: int | None) -> str:
    """Code path: answer "is there an outage?" from the database. No model call."""
    account = store.account(account_id)
    if account is None:
        return f"I can't find account {account_id}. Please check the number."
    outage = store.active_outage(account["region"])
    if outage is None:
        return f"There is no outage in {account['region']} right now."
    return (
        f"Yes: there is an outage in {account['region']} since {outage['started_at']} "
        f"({outage['cause']}). We expect service back by {outage['restore_eta']}."
    )


def bill_amount_reply(store: Store, account_id: int | None) -> str:
    """Code path: answer "how much is my bill?" from the database. No model call."""
    if store.account(account_id) is None:
        return f"I can't find account {account_id}. Please check the number."
    return (
        f"Your bill for November 2026 is {dollars(store.bill_cents(account_id))}, due {DUE_DATE}."
    )


def build_router(
    small: FlowModel, large: FlowModel, tools: list, store: Store, fallback=build_loop
):
    """Part 2: the router into code paths. One small-model call picks the intent; two intents
    are answered by plain code; everything else goes to the node `fallback` builds: the
    baseline loop, unless Part 3 passes the cascade."""

    def route(state: SupportState) -> dict:
        return {"route": classify(small, state["messages"][-1].text)}

    def pick_branch(state: SupportState) -> str:
        r = state["route"]
        if r.intent in ("outage_status", "bill_amount") and r.account_id is not None:
            return r.intent
        return "fallback"  # other, plan_change, or no account number

    def outage_status(state: SupportState) -> dict:
        return {"messages": [AIMessage(outage_status_reply(store, state["route"].account_id))]}

    def bill_amount(state: SupportState) -> dict:
        return {"messages": [AIMessage(bill_amount_reply(store, state["route"].account_id))]}

    graph = StateGraph(SupportState)
    graph.add_node("route", route)
    graph.add_node("outage_status", outage_status)
    graph.add_node("bill_amount", bill_amount)
    graph.add_node("fallback", fallback(small, large, tools, store))
    graph.add_edge(START, "route")
    graph.add_conditional_edges("route", pick_branch, ["outage_status", "bill_amount", "fallback"])
    for node in ("outage_status", "bill_amount", "fallback"):
        graph.add_edge(node, END)
    return graph.compile()


# Part 3: words that mean the draft gave up ("escalat" is a prefix: it matches escalate and
# escalation), and the record values a draft can cite: an amount, a charge id, an outage id,
# a date, or a time.
GIVE_UP = ("i can't", "i cannot", "unable to", "not able to", "escalat", "colleague", "specialist")
RECORD_VALUE = re.compile(r"\$\d+\.\d\d|CH-\d+|OUT-\d+|\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2}")


def check_draft(draft: list) -> list[str]:
    """Part 3: the cascade's check, in plain code. `draft` is the small model's messages: its
    tool calls, the tool results (`m.type == "tool"`), and its reply last. Return the reasons
    the draft fails; an empty list means it passes."""
    tool_results = [str(m.content) for m in draft if m.type == "tool"]
    reply = draft[-1].text
    reasons = []
    if not tool_results:
        reasons.append("no tool was called")
    if any(words in reply.lower() for words in GIVE_UP):
        reasons.append("the draft says it could not help")
    values = RECORD_VALUE.findall(reply)
    if not values:
        reasons.append("the draft cites no record")
    elif not any(v in result for v in values for result in tool_results):
        reasons.append("the draft cites a value no tool returned")
    return reasons


def build_escalation(small: FlowModel, large: FlowModel, tools: list, store: Store):
    """Part 3 (given): the cascade. The small model tries first, with the same tools; your
    check_draft runs on its draft; on a failure the request goes to the baseline loop, which
    starts again from the question."""
    small_agent = create_agent(small, tools, system_prompt=SYSTEM_PROMPT)
    loop = build_loop(small, large, tools, store)

    def try_small(state: SupportState) -> dict:
        question = state["messages"][-1].text
        return {"draft": small_agent.invoke({"messages": [HumanMessage(question)]})["messages"]}

    def check(state: SupportState) -> str:
        return "escalate" if check_draft(state["draft"]) else "accept"

    def accept(state: SupportState) -> dict:
        return {"messages": [state["draft"][-1]], "tier": "small"}

    def escalate(state: SupportState) -> dict:
        question = state["messages"][-1].text
        result = loop.invoke({"messages": [HumanMessage(question)]})
        return {"messages": result["messages"][1:], "tier": "large"}

    graph = StateGraph(SupportState)
    graph.add_node("try_small", try_small)
    graph.add_node("accept", accept)
    graph.add_node("escalate", escalate)
    graph.add_edge(START, "try_small")
    graph.add_conditional_edges("try_small", check, ["accept", "escalate"])
    graph.add_edge("accept", END)
    graph.add_edge("escalate", END)
    return graph.compile()


def build_cascade(small: FlowModel, large: FlowModel, tools: list, store: Store):
    """Part 3: the router, with the cascade in place of the loop as its fallback."""
    return build_router(small, large, tools, store, fallback=build_escalation)


class ChainState(MessagesState):
    """Part 4: the messages, the rewritten request, and the policies retrieved for it."""

    rewrite: Rewrite
    policies: str


def build_chain(small: FlowModel, large: FlowModel, tools: list, store: Store):
    """Part 4: a required chain ahead of the loop: rewrite the request, retrieve its policies,
    then run the loop with the policies already in its system prompt."""
    rewriter = small.with_structured_output(Rewrite, method="json_schema")

    def rewrite(state: ChainState) -> dict:
        question = state["messages"][-1].text
        return {"rewrite": rewriter.invoke([SystemMessage(REWRITE_PROMPT), HumanMessage(question)])}

    def retrieve(state: ChainState) -> dict:
        found = [policy_text(store, topic) for topic in state["rewrite"].topics]
        return {"policies": "\n".join(found) or "No policy applies."}

    def loop(state: ChainState) -> dict:
        agent = create_agent(large, tools, system_prompt=CHAIN_PROMPT + state["policies"])
        question = state["messages"][-1].text
        result = agent.invoke({"messages": [HumanMessage(question)]})
        return {"messages": result["messages"][1:]}

    graph = StateGraph(ChainState)
    graph.add_node("rewrite", rewrite)
    graph.add_node("retrieve", retrieve)
    graph.add_node("loop", loop)
    graph.add_edge(START, "rewrite")
    graph.add_edge("rewrite", "retrieve")
    graph.add_edge("retrieve", "loop")
    graph.add_edge("loop", END)
    return graph.compile()


FLOWS = {
    "loop": build_loop,
    "router": build_router,
    "cascade": build_cascade,
    "chain": build_chain,
}

if __name__ == "__main__":
    run_cli(FLOWS, default="router", classify=classify)
