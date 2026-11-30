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

# Lab checkpoint: the start of step 3 (checkpoints/steps.toml).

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
EMPTY_RESULT = ""


if __name__ == "__main__":
    run_cli(__name__)
