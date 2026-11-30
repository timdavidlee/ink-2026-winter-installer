"""The prompts and schemas the models read, in every part of the lab: the support agent's
system prompt, the router's prompt (its intents are `INTENTS` in starter.py), the chain's
rewrite step (Part 4), and the prompts, schemas, and messages of Parts 5 and 6 (extended.py).

They are fixed here so the recorded runs replay. A recording is keyed on the exact request,
so if you change any text here, `--offline` stops with `No recorded reply for this request`:
run live to try your own wording.
"""

from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.workshops_v2.agent_flows.telecom import COMPANY, TODAY

SYSTEM_PROMPT = (
    f"You are the support agent for {COMPANY}, a mobile and home internet provider. "
    f"Today is {TODAY}. Use the tools. Before any refund, credit, or plan change, read the "
    "policy with lookup_policy. Answer the customer in at most four sentences."
)
ROUTER_PROMPT = (
    f"You route customer requests for {COMPANY} support. Pick the request's intent and copy "
    "the account number if the customer gives one."
)
# Part 4, the required chain: the rewrite step's prompt and schema, and the loop's prompt once
# the policies are already in it.
REWRITE_PROMPT = (
    "Rewrite the customer's message for the support team as one standalone sentence, and "
    "list the policy topics it needs."
)
PolicyTopic = Literal[
    "duplicate charge", "third-party charge", "outage credit", "plan change", "roaming"
]


class Rewrite(BaseModel):
    """The request, rewritten, and the policies it needs."""

    query: str = Field(
        description="The request as one standalone sentence, with the account number."
    )
    topics: list[PolicyTopic] = Field(
        description="The policy topics the request needs; empty if none."
    )


CHAIN_PROMPT = (
    f"You are the support agent for {COMPANY}, a mobile and home internet provider. "
    f"Today is {TODAY}. Use the tools. The policies this request needs are below: follow them, "
    "and do not look them up again. Answer the customer in at most four sentences.\n\n"
)
# Parts 5 and 6 (extended.py): the prompts and schemas the model reads, fixed here so the
# recorded runs replay.
BILLING_PROMPT = (
    f"You are the billing specialist for {COMPANY}. Today is {TODAY}. Use the tools. Before "
    "any refund, read the policy with lookup_policy. Reply to the support agent in at most "
    "three sentences: what you found, and what you did."
)
INVESTIGATE_BILLING_DOC = (
    "Ask the billing specialist about charges, refunds, and the bill. Write the account number "
    "and the whole billing question. You get back a short answer."
)
HANDOFF_DOC = (
    "Hand the conversation to the billing specialist, who answers the customer from now on. "
    "Use it for any question about charges, refunds, or the bill."
)
BILLING_CHAT_PROMPT = (
    f"You are the billing specialist for {COMPANY}, talking with the customer. Today is "
    f"{TODAY}. Use the tools. Before any refund, read the policy with lookup_policy. Answer the "
    "customer in at most four sentences."
)
ToolName = Literal[
    "get_account",
    "get_bill",
    "refund_charge",
    "check_outage",
    "apply_outage_credit",
    "list_plans",
    "change_plan",
    "lookup_policy",
]


class PlanStep(BaseModel):
    """One tool call in the plan."""

    tool: ToolName
    account_id: int | None = Field(description="The account number, or null.")
    charge_id: str | None = Field(description="For refund_charge: the charge id, or null.")
    outage_id: str | None = Field(description="For apply_outage_credit: the outage id, or null.")
    plan_id: str | None = Field(description="For change_plan: the plan id, or null.")
    topic: str | None = Field(description="For lookup_policy: the policy topic, or null.")


class Plan(BaseModel):
    """The tool calls to run, in order."""

    steps: list[PlanStep]
    complete: bool = Field(
        description="True if these steps resolve the whole request. False if the plan stops "
        "early because a later step needs a value only an earlier result can give."
    )


PLANNER_PROMPT = (
    f"You plan how to resolve a {COMPANY} support request. Today is {TODAY}. Write every step "
    "now, in order, as tool calls. The steps run one after another with no model in between, "
    "so you will not see any result until the whole plan has run. If a step needs a value "
    "you can only learn from an earlier step's result, stop the plan before that step and set "
    "complete to false: you will be called again with the results. Read the policy before "
    "any refund, credit, or plan change. The tools:\n"
    "- get_account(account_id): name, region, plan, and any plan change already booked\n"
    "- get_bill(account_id): this month's charges with their charge ids, credits, total due\n"
    "- refund_charge(account_id, charge_id): refund one charge in full\n"
    "- check_outage(account_id): outages in the account's region, with their outage ids\n"
    "- apply_outage_credit(account_id, outage_id): the $5.00 credit for one ended outage\n"
    "- list_plans(): every plan with its plan id and price\n"
    "- change_plan(account_id, plan_id): book a plan change for 2026-12-01\n"
    "- lookup_policy(topic): the policy on duplicate charge, third-party charge, outage "
    "credit, plan change, or roaming"
)
REPLAN_PROMPT = (
    "Here is every step that has run so far and what it returned. Write the rest of the plan."
)
REPLY_PROMPT = (
    f"You write the reply to a {COMPANY} customer, from the support actions below and what "
    "they returned. Say what was done and what was not. At most four sentences."
)
IssueKind = Literal[
    "duplicate_charge", "third_party_charge", "outage_credit", "plan_change", "question"
]


class Issue(BaseModel):
    """One thing the customer wants, with the ids that act on it."""

    kind: IssueKind
    charge_id: str | None = Field(description="The charge to refund, or null.")
    outage_id: str | None = Field(description="The outage to credit, or null.")
    plan_id: str | None = Field(description="The plan to change to, or null.")
    facts: str = Field(description="What the records show, in one sentence.")


class CaseFile(BaseModel):
    """What the investigation found: the account and every issue, ready to act on."""

    account_id: int
    issues: list[Issue]


INVESTIGATE_PROMPT = (
    f"You investigate {COMPANY} support requests. Today is {TODAY}. Use the tools to find the "
    "facts and the ids behind every part of the request, and read the policy for each one. "
    "Change nothing. Return the case file."
)
RESOLVE_PROMPT = (
    f"You resolve {COMPANY} support cases. Today is {TODAY}. The case file below lists what "
    "was found. Act on each issue with the tools, following its policy, then answer the "
    "customer in at most four sentences."
)
TRANSFERRED = "Transferred. The billing specialist answers from now on."


def plan_messages(question: str) -> list:
    """6A: what the planner reads the first time."""
    return [SystemMessage(PLANNER_PROMPT), HumanMessage(question)]


def replan_messages(question: str, done: list[str]) -> list:
    """6A: what the planner reads when it runs again: the request and every step so far."""
    ran = "\n".join(done)
    return [*plan_messages(question), HumanMessage(f"{REPLAN_PROMPT}\n\n{ran}")]


def reply_messages(question: str, done: list[str]) -> list:
    """6A: what the small model reads to write the customer's reply."""
    ran = "\n".join(done)
    return [SystemMessage(REPLY_PROMPT), HumanMessage(f"Request: {question}\n\nActions:\n{ran}")]


def case_file_message(case: BaseModel) -> HumanMessage:
    """6C: what the resolve loop reads: the case file, and nothing else."""
    return HumanMessage(f"Case file: {case.model_dump_json()}")
