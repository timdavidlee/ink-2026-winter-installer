"""The "Try the application" page for this lab: Orda Cloud's deal desk agent, as it is at the
start of step 1 (checkpoints/start.py): three plain Python tools, one service account. You
don't need to edit this file.

    uv run lab-site      # then open http://127.0.0.1:8602/try.html?lab=mcp
"""

import asyncio
import atexit
import threading
from contextlib import ExitStack
from functools import cache
from typing import Any

from ink_2026_winter_ai_course.workshops_v2.mcp import _plumbing as lab
from ink_2026_winter_ai_course.workshops_v2.mcp.checkpoints import start
from ink_2026_winter_ai_course.workshops_v2.mcp.deals import COMPANY, REP_A, REP_B, REPS
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    Case,
    Recording,
    load_cases,
)
from ink_2026_winter_ai_course.workshops_v2.shared.try_app import Chat, tool_rows

_SERVERS = ExitStack()  # the lab's local MCP servers: started once, stopped with the site
_SERVERS_LOCK = threading.Lock()
atexit.register(_SERVERS.close)
_urls: dict[str, str] | None = None


def _server_urls(lab_file: lab.LabFile) -> dict[str, str]:
    """The addresses of the lab's servers on 127.0.0.1, started on first use."""
    global _urls
    with _SERVERS_LOCK:
        if _urls is None:
            _urls = _SERVERS.enter_context(
                lab.all_servers(lab_file.build_server, lab_file.extra_servers)
            )
        return _urls


@cache
def _cases() -> dict[str, Case]:
    return {c.id: c for c in load_cases(lab.SETS["requests"])}


@cache
def _recording() -> Recording:
    return lab.all_recordings()


def _tools(lab_file: lab.LabFile, rep: str) -> list[Any]:
    return asyncio.run(lab_file.load_tools(_server_urls(lab_file), lab.token_of(rep)))


def info() -> dict[str, Any]:
    """What the page shows before any message is sent: the scenario, the people, the requests."""
    lab_file = lab.lab_file_of(start)
    return {
        "kind": "chat",
        "company": COMPANY,
        "about": (
            f"{COMPANY} sells fleet tracking software to businesses. Its deal desk agent helps "
            "the sales reps with their deals: the stage, the next step, a discount. This is the "
            "agent at the start of the lab. Try asking one rep about another rep's deal."
        ),
        "lesson": "mcp.html",
        "model": "Haiku 5.5, reasoning on",
        "live_cost": "about $0.001 per message",
        "people_label": "Sales rep",
        "people": [
            {"id": rep, "name": REPS[rep]["name"], "note": f"Rep {letter}"}
            for rep, letter in ((REP_A, "A"), (REP_B, "B"))
        ],
        "cases_label": f"The lab's {len(_cases())} requests",
        "cases": [
            {"id": c.id, "text": " / ".join(c.turns), "who": lab.rep_of(c)}
            for c in _cases().values()
        ],
        "tools": tool_rows(_tools(lab_file, REP_A)),
        "prompt": lab.system_prompt(REP_A),
        "prompt_note": "It names the rep who is asking.",
    }


def turns(case: str) -> list[str]:
    """The messages of one of the lab's own requests, in order."""
    return _cases()[case].turns


def who_of(case: str) -> str:
    """Who sends one of the lab\'s own requests (None: this lab has no sign-in)."""
    return lab.rep_of(_cases()[case])


def open_chat(who: str | None, case: str | None) -> Chat:
    """A conversation with the day-one agent, built the way _plumbing.measure builds it."""
    lab_file = lab.lab_file_of(start)
    chosen = _cases()[case] if case else None
    rep = lab.rep_of(chosen) if chosen else (who if who in (REP_A, REP_B) else REP_A)
    model = lab.MCPLabModel(
        recording=_recording(),
        live=None,
        run=0,
        stream_live=True,
        settings=lab.SETTINGS,
        ceiling=CEILING,
    )
    approver = lab.Approver(" ".join(chosen.turns) if chosen else "", answer=lab_file.answer)
    agent = lab.SyncAgent(lab.build_agent(lab_file, model, _tools(lab_file, rep), rep), approver)
    return Chat(
        agent,
        model,
        make_live=lab.live_model,
    )
