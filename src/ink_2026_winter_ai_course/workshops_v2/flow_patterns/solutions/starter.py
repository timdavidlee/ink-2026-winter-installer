"""Flow Patterns lab: Shanyrak Insurance's back-office assistant, built as three flow patterns
and measured against one agent loop on the same requests.

    uv run lab flow_patterns starter.py --offline                  # the baseline: the agent loop
    uv run lab flow_patterns starter.py --offline --part fallback  # step 1
    uv run lab flow_patterns starter.py --offline --part router    # step 2
    uv run lab flow_patterns starter.py --offline --part fan_out   # step 3
    uv run lab flow_patterns starter.py --offline --compare        # step 4: every pattern
    uv run lab flow_patterns starter.py --offline --part cascade   # stretch, step 5
    uv run lab flow_patterns starter.py --part router              # live (needs OPENROUTER_API_KEY)

Given to you:
    office:       every pattern gets `office`: office.small (Haiku 5.5), office.large
                  (Sonnet 5.5), office.store (the database), office.tools (the eight tools).
                  Offline, both models replay recorded replies (_plumbing.py)
    the store:    office.store.claim(id), .find_claims(holder, policy_id, words) (insurer.py)
    the prompts:  SYSTEM_PROMPT, EXTRACT_PROMPT and ClaimRef (step 1), ROUTER_PROMPT and Route
                  (step 2), RANK_PROMPT, Ranked, and ANSWER_PROMPT (step 3) (prompts.py)
    the searches: SEARCHES, the three searches step 3 runs, and hits_text (lab_tools.py)
    the replies:  Reply(text, path), Lookup(step, claim, candidates), claim_status_reply,
                  ask_which, provider_total_reply: the text the code paths send (_plumbing.py)
    the requests: 14 back-office requests, each with a check (data/requests.jsonl)
    the baseline: agent_loop below. Its numbers are recorded in results/loop.json

Yours: the functions below marked TODO.
"""

import re
import time  # noqa: F401
from concurrent.futures import ThreadPoolExecutor  # noqa: F401

from langchain.agents import create_agent
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage  # noqa: F401

from ink_2026_winter_ai_course.workshops_v2.flow_patterns._plumbing import (
    Lookup,  # noqa: F401
    Office,
    Reply,
    ask_which,
    claim_status_reply,
    provider_total_reply,  # noqa: F401
    run_cli,
)
from ink_2026_winter_ai_course.workshops_v2.flow_patterns.insurer import Store
from ink_2026_winter_ai_course.workshops_v2.flow_patterns.lab_tools import (
    SEARCHES,  # noqa: F401
    Hit,
    hits_text,
)
from ink_2026_winter_ai_course.workshops_v2.flow_patterns.prompts import (
    ANSWER_PROMPT,
    EXTRACT_PROMPT,  # noqa: F401
    RANK_PROMPT,  # noqa: F401
    ROUTER_PROMPT,  # noqa: F401
    SYSTEM_PROMPT,
    ClaimRef,  # noqa: F401
    Ranked,  # noqa: F401
    Route,
)

# --- The baseline: one agent loop for every request ------------------------------------------


def agent_loop(office: Office, question: str) -> Reply:
    """The baseline: the large model picks every step, with all eight tools, until it answers."""
    agent = create_agent(office.large, office.tools, system_prompt=SYSTEM_PROMPT)
    messages = agent.invoke({"messages": [HumanMessage(question)]})["messages"]
    return Reply(messages[-1].text, "loop")


# --- Step 1: fallback (slide 9): code first, the LLM only when code fails -----------------

CLAIM_ID = re.compile(r"\bC-\d{4}\b", re.IGNORECASE)  # a claim id, like C-1042


def find_claim(office: Office, text: str) -> Lookup:
    """Find the claim a request means. Try plain code first, then one small-model call, then a
    search, and ask the user when nothing finds exactly one claim."""
    # a. Code first: a claim id in the text goes straight to SQL. No model call.
    match = CLAIM_ID.search(text)
    if match and (claim := office.store.claim(match.group())):
        return Lookup("regex", claim=claim)
    # b. One small-model call reads the messy text.
    extract = office.small.with_structured_output(ClaimRef, method="json_schema")
    ref = extract.invoke([SystemMessage(EXTRACT_PROMPT), HumanMessage(text)])
    if claim := office.store.claim(ref.claim_id):
        return Lookup("extract", claim=claim)
    # c. Search with what the model found; then the policyholder alone; then ask.
    found = office.store.find_claims(
        ref.holder, ref.policy_id, ref.words
    ) or office.store.find_claims(ref.holder, ref.policy_id)
    if len(found) == 1:
        return Lookup("search", claim=found[0])
    return Lookup("ask", candidates=found[:3])


def fallback(office: Office, question: str) -> Reply:
    """Step 1 (given): answer a claim-status request through find_claim."""
    found = find_claim(office, question)
    if found.claim is not None:
        return Reply(claim_status_reply(found.claim), found.step)
    return Reply(ask_which(found.candidates), found.step)


# --- Step 2: LLM router (slide 7): one small call, then fixed code paths ---------------------

CONFIDENCE = 0.7  # below this, the request goes to the unknown branch


def route(small, question: str) -> Route:
    """Ask the small model for the request's intent, its fields, and its confidence. One call."""
    router_model = small.with_structured_output(Route, method="json_schema")
    return router_model.invoke([SystemMessage(ROUTER_PROMPT), HumanMessage(question)])


def router(office: Office, question: str) -> Reply:
    """Route the request: a known intent the router is sure of takes a code path; anything else
    goes to the agent loop (the unknown branch)."""
    r = route(office.small, question)
    if r.intent == "unknown" or r.confidence < CONFIDENCE:
        return agent_loop(office, question)  # the unknown branch
    if r.intent == "claim_status":
        return Reply(fallback(office, question).text, "claim_status")
    reply = provider_total_reply(office.store, r)
    return reply if reply is not None else agent_loop(office, question)


# --- Step 3: fan out and rank (slide 8): search everywhere in parallel, then rank ------------


def fan_out(store: Store, question: str) -> list[Hit]:
    """Run the three searches in SEARCHES at the same time, with no model call. Return every
    hit, in the order of SEARCHES."""
    with ThreadPoolExecutor(max_workers=len(SEARCHES)) as pool:
        results = pool.map(lambda search: search(store, question), SEARCHES)
    return [hit for hits in results for hit in hits]


def rank(small, question: str, hits: list[Hit]) -> list[Hit]:
    """Ask the small model which hits answer the question. One call; return at most 3 hits,
    best first."""
    ranker = small.with_structured_output(Ranked, method="json_schema")
    ranked = ranker.invoke(
        [
            SystemMessage(RANK_PROMPT),
            HumanMessage(f"Question: {question}\n\nResults:\n{hits_text(hits)}"),
        ]
    )
    by_id = {hit.id: hit for hit in hits}
    return [by_id[i] for i in ranked.ids if i in by_id][:3]


def fan_out_and_rank(office: Office, question: str) -> Reply:
    """Step 3 (given): fan out, rank, then one small-model call writes the answer from the top
    hits."""
    started = time.perf_counter()
    hits = fan_out(office.store, question)
    office.search_seconds = time.perf_counter() - started
    top = rank(office.small, question, hits) if hits else []
    answer = office.small.invoke(
        [
            SystemMessage(ANSWER_PROMPT),
            HumanMessage(f"Question: {question}\n\nResults:\n{hits_text(top)}"),
        ]
    )
    return Reply(answer.text, f"{len(hits)} hits -> {len(top)}")


# --- Stretch, step 5: escalation cascade (slide 10): the small model first -----------------

# Words that mean the answer gave up, and the record values an answer can cite: an id or an
# amount.
GIVE_UP = ("i can't", "i cannot", "unable to", "not able to", "no information", "escalat")
RECORD_VALUE = re.compile(r"\b(?:C|P|PMT|INV|ADJ|DOC|N)-\d+\b|\$[\d,]+\.\d\d")


def check_answer(messages: list[BaseMessage]) -> list[str]:
    """The cascade's check, in plain code. `messages` is the small model's run: its tool calls,
    the tool results (`m.type == "tool"`), and its answer last. Return the reasons the answer
    fails; an empty list means it passes."""
    answer = messages[-1].text
    reasons = []
    if any(word in answer.lower() for word in GIVE_UP):
        reasons.append("the answer gives up")
    seen = " ".join(m.text for m in messages if m.type == "tool")
    if not any(value in seen for value in RECORD_VALUE.findall(answer)):
        reasons.append("the answer cites no id or amount from a tool result")
    return reasons


def cascade(office: Office, question: str) -> Reply:
    """Stretch (given): the small model runs the agent loop first; on a failed check the large
    model's agent loop starts again from the question."""
    small_agent = create_agent(office.small, office.tools, system_prompt=SYSTEM_PROMPT)
    messages = small_agent.invoke({"messages": [HumanMessage(question)]})["messages"]
    if check_answer(messages):
        return Reply(agent_loop(office, question).text, "large")
    return Reply(messages[-1].text, "small")


PATTERNS = {
    "loop": agent_loop,
    "fallback": fallback,
    "router": router,
    "fan_out": fan_out_and_rank,
    "cascade": cascade,
}

if __name__ == "__main__":
    run_cli(PATTERNS)
