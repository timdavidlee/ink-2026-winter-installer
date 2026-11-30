"""The "Try the application" page for this lab: Steppe Mutual's claims desk agent, as it is at
the start of step 1 (checkpoints/start.py). You don't need to edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=agent_optimization
"""

from functools import cache
from typing import Any

from ink_2026_winter_ai_course.workshops_v2.agent_optimization import _plumbing as lab
from ink_2026_winter_ai_course.workshops_v2.agent_optimization.checkpoints import start
from ink_2026_winter_ai_course.workshops_v2.agent_optimization.claims import INSURER, Store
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
    return {c.id: c for c in load_cases(lab.REQUESTS)}


@cache
def _recording() -> Recording:
    return Recording(lab.RECORDING, lab.MODEL_ID)


@cache
def _people() -> dict[str, str]:
    return {c.extra["policyholder"]: c.extra["name"] for c in _cases().values()}


def _request(who: str | None, case: Case | None) -> lab.Request:
    if case is not None:
        return lab.request_of(case, 0)
    first = next(iter(_cases().values()))
    pid = who if who in _people() else first.extra["policyholder"]
    return lab.Request("R-TRY-1", pid, _people()[pid], first.extra["received_at"])


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    return "\n\n".join(b.get("text", "") for b in content if isinstance(b, dict))


def info() -> dict[str, Any]:
    """What the page shows before any message is sent: the scenario, the people, the requests."""
    agent = lab.agent_of(start)
    prompt = _text(agent.system_prompt(_request(None, None), 1).content)
    return {
        "kind": "chat",
        "company": INSURER,
        "about": (
            f"{INSURER} is an insurer. Its claims desk agent answers policyholders about their "
            "claims, payouts, and what their policy covers. The database has 50,000 claims. "
            "This is the agent at the start of the lab: watch the seconds and the tokens."
        ),
        "lesson": "agent_optimization.html",
        "model": "Haiku 5.5, reasoning on",
        "live_cost": "about $0.002 per message",
        "people_label": "Policyholder",
        "people": [{"id": pid, "name": name, "note": ""} for pid, name in _people().items()],
        "cases_label": "The lab's 10 requests",
        "cases": [
            {"id": c.id, "text": " / ".join(c.turns), "who": c.extra["policyholder"]}
            for c in _cases().values()
        ],
        "tools": tool_rows(lab.tools_for(agent, Store())),
        "prompt": prompt,
        "prompt_note": "Built again before every model call, for this request.",
    }


def turns(case: str) -> list[str]:
    """The messages of one of the lab's own requests, in order."""
    return _cases()[case].turns


def who_of(case: str) -> str:
    """Who sends one of the lab\'s own requests (None: this lab has no sign-in)."""
    return _cases()[case].extra["policyholder"]


def open_chat(who: str | None, case: str | None) -> Chat:
    """A conversation with the day-one agent, built the way _plumbing.measure builds it."""
    agent = lab.agent_of(start)
    chosen = _cases()[case] if case else None
    model = LabModel(
        recording=_recording(),
        live=None,
        run=0,
        stream_live=True,
        settings={"max_tokens": lab.MAX_TOKENS, "reasoning": agent.reasoning},
        ceiling=CEILING,
    )
    claims = Store()
    built = lab.build(agent, model, _request(who, chosen), claims)
    return Chat(
        built,
        model,
        make_live=lambda: lab.live_model(agent.reasoning),
    )
