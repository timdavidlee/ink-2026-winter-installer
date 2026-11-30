"""The "Try the application" page for this lab: Medeu Family Clinic's patient-services
assistant, as it is at the start of the lab (checkpoints/start.py). You don't need to edit
this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=eval_hillclimbing
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from typing import Any

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing import _plumbing as lab
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.checkpoints import start
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.clinic import CLINIC, Store
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    Case,
    LabModel,
    Recording,
    load_cases,
)
from ink_2026_winter_ai_course.workshops_v2.shared.try_app import Chat, tool_rows


@cache
def _cases() -> dict[str, Case]:
    return {c.id: c for c in load_cases(lab.DEV)}


@cache
def _recording() -> Recording:
    return lab.recording()


@cache
def _people() -> dict[str, str]:
    """The patients who write in the lab's cases: id -> name."""
    out: dict[str, str] = {}
    for c in _cases().values():
        who = c.extra["patient"]
        if who not in out:
            out[who] = "A guest (not signed in)" if who.startswith("guest:") else lab._patient(who)
    return out


def _change(write: dict[str, Any]) -> str:
    """One thing the agent wrote to the clinic's records, as a line of text."""
    rest = ", ".join(f"{k} {v}" for k, v in write.items() if k != "kind")
    return f"{write.get('kind', 'write')}: {rest}" if rest else str(write.get("kind", "write"))


def info() -> dict[str, Any]:
    """What the page shows before any message is sent: the scenario, the people, the requests."""
    agent = lab.agent_of(start)
    return {
        "kind": "chat",
        "company": CLINIC,
        "about": (
            f"{CLINIC} in Almaty has a patient-services assistant in its patient portal. "
            "Patients write about appointments and bills. It can look things up, cancel an "
            "appointment, issue a refund, and ask a manager to approve a refund. This is the "
            "assistant at the start of the lab. Anything it changes here is undone when you "
            "start a new conversation."
        ),
        "lesson": "eval_hillclimbing.html",
        "model": "Haiku 5.5, reasoning off",
        "live_cost": "about $0.001 per message",
        "people_label": "Patient",
        "people": [{"id": pid, "name": name, "note": ""} for pid, name in _people().items()],
        "cases_label": f"The lab's {len(_cases())} portal messages",
        "cases": [
            {"id": c.id, "text": " / ".join(c.turns), "who": c.extra["patient"]}
            for c in _cases().values()
        ],
        "tools": tool_rows(lab.tools_for(agent, Store())),
        "prompt": lab.system_text(agent.prompt),
    }


def turns(case: str) -> list[str]:
    """The messages of one of the lab's own requests, in order."""
    return _cases()[case].turns


def who_of(case: str) -> str:
    """Who sends one of the lab\'s own requests (None: this lab has no sign-in)."""
    return _cases()[case].extra["patient"]


def open_chat(who: str | None, case: str | None) -> Chat:
    """A conversation with the day-one assistant, built the way _plumbing._one builds it."""
    agent = lab.agent_of(start)
    patient = who_of(case) if case else (who if who in _people() else next(iter(_people())))
    sender = Case("try", "", [], {"patient": patient})
    store = Store()
    model = LabModel(
        recording=_recording(),
        live=None,
        run=0,
        stream_live=False,
        settings={"max_tokens": lab.MAX_TOKENS, "reasoning": agent.reasoning},
        ceiling=CEILING,
    )

    @contextmanager
    def on_this_store() -> Iterator[None]:
        token = lab.STORE.set(store)  # the appointment tools read the store of the current run
        try:
            yield
        finally:
            lab.STORE.reset(token)

    with on_this_store():
        built = lab.build(agent, model, store)
    return Chat(
        built,
        model,
        make_live=lambda: lab.live_model(agent.reasoning),
        wrap=lambda text, first: lab.portal_text(sender, text),
        scope=on_this_store,
        changes=lambda: [_change(w) for w in store.writes],
    )
