"""The "Try the application" page for this lab: Aru, Steppewind Air's support bot, as it is at
the start of step 1 (checkpoints/start.py). You don't need to edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=hallucination
"""

from functools import cache
from typing import Any

from langchain.agents import create_agent
from langchain.agents.structured_output import ProviderStrategy

from ink_2026_winter_ai_course.workshops_v2.hallucination import _plumbing as lab
from ink_2026_winter_ai_course.workshops_v2.hallucination.checkpoints import start
from ink_2026_winter_ai_course.workshops_v2.hallucination.lab_tools import (
    CUSTOMERS,
    Desk,
    booking_tools,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness import CEILING
from ink_2026_winter_ai_course.workshops_v2.shared.try_app import Chat, tool_rows


@cache
def _tickets() -> dict[str, lab.Ticket]:
    return {t.id: t for t in lab.load_tickets()}


@cache
def _recording() -> lab.Store:
    return lab.Store(lab.RECORDINGS / "baseline.json")


def info() -> dict[str, Any]:
    """What the page shows before any message is sent: the scenario, the people, the requests."""
    bot = lab.bot_of(start)
    tools = booking_tools(Desk("C-1001")) if bot.tools else []
    return {
        "kind": "chat",
        "company": "Steppewind Air",
        "about": (
            "Aru is the airline's support chat bot. It answers customers from 15 short "
            "help-center documents, which are all in its system prompt. This is the bot at the "
            "start of the lab, before you change it."
        ),
        "lesson": "hallucination.html",
        "model": "Haiku 5.5, reasoning on",
        "live_cost": "about $0.001 per message",
        "people_label": "Signed in as",
        "people": [
            {
                "id": cid,
                "name": c["name"],
                "note": ("Steppewind Club member. " if c["club"] else "")
                + f"Bookings: {', '.join(c['bookings'])}",
            }
            for cid, c in CUSTOMERS.items()
        ],
        "cases_label": "The lab's 20 tickets",
        "cases": [
            {"id": t.id, "text": " / ".join(t.turns), "who": t.customer}
            for t in _tickets().values()
        ],
        "tools": tool_rows(tools),
        "tools_note": "None yet. Later in the lab the bot gets lookup_booking and issue_refund.",
        "prompt": bot.prompt,
        "prompt_note": "The plumbing adds today's date and the 15 help-center documents below it.",
    }


def turns(case: str) -> list[str]:
    """The messages of one of the lab's own requests, in order."""
    return list(_tickets()[case].turns)


def who_of(case: str) -> str:
    """Who sends one of the lab\'s own requests (None: this lab has no sign-in)."""
    return _tickets()[case].customer


def _agent(bot: lab.Bot, model: Any, customer: str) -> Any:
    """The bot as _plumbing.run_ticket builds it: its tools, its prompt, its checks, its reply."""
    kwargs: dict[str, Any] = {}
    if bot.reply is not None:
        kwargs["response_format"] = ProviderStrategy(bot.reply)
    return create_agent(
        model,
        booking_tools(Desk(customer, empty_result=bot.empty_result)) if bot.tools else [],
        system_prompt=lab.system_prompt(bot.prompt),
        middleware=bot.middleware,
        **kwargs,
    )


GRAPH_FILE = "starter.py"


def graphs(module: Any) -> dict[str, Any]:
    """Your starter.py's bot, for the diagram: a tools box once TOOLS is True, a box per check in
    CHECKS. Building it calls no model."""
    bot = lab.bot_of(module)
    model = lab.lab_model(_recording(), None, 0, bot.model, bot.settings)
    return {"support bot": lambda: _agent(bot, model, "C-1001")}


def open_chat(who: str | None, case: str | None) -> Chat:
    """A conversation with the day-one bot, built the way _plumbing.run_ticket builds it."""
    bot = lab.bot_of(start)
    ticket = _tickets()[case] if case else None
    customer = ticket.customer if ticket else (who if who in CUSTOMERS else "C-1001")
    model = lab.lab_model(
        _recording(), None, 0, bot.model, bot.settings, ticket.id if ticket else ""
    )
    model.ceiling = CEILING
    agent = _agent(bot, model, customer)
    return Chat(
        agent,
        model,
        make_live=lambda: lab.live_model(bot.model, **bot.settings),
        wrap=lambda text, first: f"{lab.signed_in(customer)}\n\n{text}" if first else text,
    )
