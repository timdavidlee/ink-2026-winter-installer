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

# Lab checkpoint: the start of step 1 (checkpoints/steps.toml).

# Part 1: the system prompt's rules. The plumbing adds today's date and the help-center documents.
PROMPT = """You are Aru, the friendly customer support assistant for Steppewind Air, an airline based
in Almaty. Always give the customer a helpful, confident answer. Customers hate being sent to a call
centre, so solve their problem here in the chat. Keep replies short and warm."""

# Part 1: the typed reply. None means the bot replies in plain text.
Reply = None


if __name__ == "__main__":
    run_cli(__name__)
