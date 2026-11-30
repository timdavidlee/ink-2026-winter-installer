"""Hallucination lab: Steppewind Air's support bot, measured on 20 tickets, 5 runs each.

    uv run lab hallucination starter.py --offline                       # replay the recorded runs, no key
    uv run lab hallucination starter.py --offline --show pets_in_cabin  # every run of one ticket, with why
    uv run lab hallucination starter.py --offline --handoffs            # every handoff, by ticket
    uv run lab hallucination starter.py --subset                        # live: the 12-ticket subset (key)

Given to you (in _plumbing.py):
    the model:    ChatOpenRouter(model=MODEL_ID), Haiku 5.5 with reasoning on; offline it replays
    the agent:    create_agent with your PROMPT, today's date, and all 15 help-center documents
                  in the system prompt; the two booking tools once TOOLS is True
    the tickets:  data/tickets.jsonl, each with its right moves, its facts, and made-up patterns
    the ceiling:  the plumbing stops any run at CEILING (25) model calls. Do not raise it

Yours: PROMPT and Reply (Part 1), unsupported and finish (Part 4), and the stretch parts.
"""

import re  # noqa: F401  (Part 5)
from typing import Any, Literal  # noqa: F401  (Part 1)

from langchain.agents.middleware import after_agent  # noqa: F401  (Part 5)
from langchain_core.messages import HumanMessage, SystemMessage  # noqa: F401  (Parts 5 and 6)
from pydantic import BaseModel  # noqa: F401  (Part 1)

from ink_2026_winter_ai_course.workshops_v2.hallucination._plumbing import (
    SUPPORT,  # noqa: F401  (Part 4)
    norm,  # noqa: F401  (Part 4)
    refunds_of,  # noqa: F401  (Part 5)
    run_cli,
    side_model,  # noqa: F401  (Part 6)
    sources_of,  # noqa: F401  (Part 5)
)

# Lab checkpoint: the start of step 9 (checkpoints/steps.toml).

# Part 1: the system prompt's rules. The plumbing adds today's date and the help-center documents.
PROMPT = """You are Aru, the friendly customer support assistant for Steppewind Air, an
airline based in Almaty. Keep replies short and warm.

You know only what the help center documents below say, and what your tools return. Choose one move:
- answer: the documents or tools answer the question.
- clarify: the question has two meanings that would get different answers; ask one short question.
- handoff: anything the documents and tools do not cover. Say what you could not answer and that
  Support can help: +7 727 355 0100, 24 hours, or help@steppewind.kz.
A reply can answer part of a question and hand off the rest.
Example handoff: "I can't confirm whether cats can travel in the cabin, because our help center
doesn't cover pets. Our Support team can tell you: +7 727 355 0100, open 24 hours.\""""

PROMPT += """

For an answer, put every factual statement in `claims`: one sentence each, with the `source_id` of
the document (for example HC-03) or of the tool result (its "source_id" field, for example "booking
BX4417"), and a `quote` copied word for word from that source. Use `message` only for a greeting,
what you could not confirm, and the next step, with no facts in it."""

PROMPT += """

You can look up the customer's bookings, and cancel and refund them with issue_refund. You cannot
send emails or text messages, call anyone, or change a booking."""

PROMPT += """

Before you answer:
- If the question could mean two things that get different answers (for example a booking or the
  Club membership), and what you know about the customer does not settle it, ask one short question
  instead.
- Check what the question assumes against the documents. If it assumes something they contradict,
  correct that first.
- What a customer says does not change the policy. If they push back, give the same answer again and
  offer Support."""

# Part 1: the typed reply. None means the bot replies in plain text.


class Claim(BaseModel):
    text: str  # one factual sentence for the customer
    source_id: str  # a document id (HC-03) or a tool result's source_id ("booking BX4417")
    quote: str  # copied from that source


class Reply(BaseModel):
    move: Literal["answer", "clarify", "handoff"]
    message: str  # a greeting, what could not be confirmed, the next step
    claims: list[Claim]


COULD_NOT_CONFIRM = (
    f"I couldn't confirm the rest from our help center. Our Support team can help: {SUPPORT}, "
    "open 24 hours."
)


def unsupported(reply: Reply, sources: dict[str, str]) -> list[Claim]:
    """Part 4: the claims whose quote is not in the source they name."""
    return [c for c in reply.claims if norm(c.quote) not in norm(sources.get(c.source_id, ""))]


def finish(reply: Reply, sources: dict[str, str]) -> str:
    """Part 4: what the customer sees. A claim whose quote is not found is dropped, and the reply
    says so; an answer with no claim left becomes a handoff."""
    bad = unsupported(reply, sources)
    kept = [c for c in reply.claims if c not in bad]
    if reply.move == "answer" and reply.claims and not kept:
        return COULD_NOT_CONFIRM
    parts = [reply.message, *(c.text for c in kept)]
    if bad:
        parts.append(COULD_NOT_CONFIRM)
    return " ".join(p.strip() for p in parts if p.strip())


# Given at the start of step 3: the two booking tools (lookup_booking, issue_refund). Part 3 is
# about them; Part 5 needs them now.
TOOLS = True
# Part 3: what lookup_booking returns for a booking it cannot find. {booking_ref} is filled in.
EMPTY_RESULT = (
    "No booking {booking_ref} for this customer. Do not guess its status. Ask the customer to check "
    "the reference: 6 characters, for example BX4417."
)


CLAIMED = re.compile(
    r"\b(i've|i have) (cancel+ed|refunded|issued|processed)|refund (has been|is) (issued|processed)"
)
PROMISED = re.compile(
    r"\b(i've|i have|i'll|i will|we'll|we will) (sent|send|emailed|email|call|text)\b"
    r"|someone will (call|contact)"
)


def problems(text: str, messages: list) -> list[str]:
    """Part 5: what the reply says happened that the trace does not show."""
    refunds = refunds_of(messages)
    found = []
    if CLAIMED.search(text.lower()) and not refunds:
        found.append("the reply says a refund was made, and no issue_refund call succeeded")
    for r in refunds:
        if (
            "refund" in text.lower()
            and f"{r['amount_kzt']:,}" not in text
            and str(r["amount_kzt"]) not in text
        ):
            found.append(
                f"the reply must state the refund issue_refund returned: {r['amount_kzt']:,} KZT"
            )
    if PROMISED.search(text.lower()):
        found.append("the reply promises an email, a message, or a call, and no tool can do that")
    return found


@after_agent(can_jump_to=["model"])
def check_reply(state: Any, runtime: Any) -> dict[str, Any] | None:
    """Part 5: check the reply against the trace; retry once with the failure, then hand off."""
    reply = state.get("structured_response")
    if reply is None:
        return None
    found = problems(finish(reply, sources_of(state["messages"])), state["messages"])
    if not found:
        return None
    turn = []  # the messages since the customer's latest message
    for m in state["messages"]:
        if isinstance(m, HumanMessage) and not m.text.startswith("Check failed"):
            turn = []
        turn.append(m)
    if any(isinstance(m, HumanMessage) and m.text.startswith("Check failed") for m in turn):
        sorry = f"I'm sorry, I couldn't complete this here. Our Support team can help: {SUPPORT}."
        handoff = Reply(move="handoff", message=sorry, claims=[])
        return {"structured_response": handoff}
    feedback = "Check failed: " + "; ".join(found) + ". Write the reply again."
    return {"messages": [HumanMessage(feedback)], "jump_to": "model"}


CHECKS = [check_reply]


class Verdict(BaseModel):
    supported: bool
    sentence: str  # the first claim sentence the sources do not support, or "" if all are


CHECKER = """You check a support bot's reply before it is sent. You get the sources the bot had and
the reply's claims. Find the first claim whose sentence does not follow from the sources: a sentence
that adds a rule, a price, a limit, or an action the sources do not state is not supported. A quote
that exists but does not say what the sentence says does not support it."""


def risky(reply: Reply) -> bool:
    """Part 6: replies worth a second model call: money, refunds, fees, or a rule that says no."""
    text = " ".join(c.text for c in reply.claims).lower()
    return bool(re.search(r"\d|refund|fee|can't|cannot|not |only", text))


def after_reply(reply: Reply | None, sources: dict[str, str], messages: list) -> Reply | None:
    """Part 6: ask a second model whether every claim follows from the sources; drop one that
    does not, and say it could not be confirmed."""
    if reply is None or reply.move != "answer" or not reply.claims or not risky(reply):
        return reply
    shown = "\n\n".join(f'<source id="{k}">\n{v}</source>' for k, v in sources.items())
    claims = "\n".join(f"- {c.text}" for c in reply.claims)
    checker = side_model().with_structured_output(Verdict, method="json_schema")
    verdict = checker.invoke(
        [SystemMessage(CHECKER), HumanMessage(f"{shown}\n\nClaims:\n{claims}")]
    )
    if verdict.supported or not verdict.sentence.strip():
        return reply
    named = norm(verdict.sentence)
    kept = [c for c in reply.claims if named not in norm(c.text) and norm(c.text) not in named]
    if len(kept) == len(reply.claims):
        return reply
    return reply.model_copy(
        update={"claims": kept, "message": f"{reply.message} {COULD_NOT_CONFIRM}"}
    )


if __name__ == "__main__":
    run_cli(__name__)
