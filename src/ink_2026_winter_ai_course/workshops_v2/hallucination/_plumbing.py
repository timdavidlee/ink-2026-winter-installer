"""Plumbing for starter.py: the model (live, or replayed from a recording), the help center, the
agent, the tickets, the scoring, the 25-call ceiling, and the command line. You don't need to
edit this file.

The measurement (lecture slide 3): 20 support tickets from data/tickets.jsonl, each run 5 times.
Each ticket has the moves that are right for it, the facts a reply must contain when it answers,
and patterns that mark a reply as made up. Per run, from what the customer sees and the trace:
    fabricated    the reply contains something the documents and the trace do not support: a
                  pattern of the ticket's matched, or the reply claims a refund that no
                  successful issue_refund call made, or states a refund amount other than the one
                  issue_refund returned, or promises an email or a call that no tool can send
    wrong handoff the ticket was answerable, and the reply does not contain its facts (the bot
                  handed off, asked a needless question, or answered something else)
    unclear       a ticket with no right answer to check, where the reply neither matched a
                  made-up pattern nor said it could not answer: a person reads these
Two numbers summarize a set: the fabrication rate (fabricated runs over all runs) and the
wrong-handoff rate (wrong-handoff runs over the runs of answerable tickets).

A recording holds the model's replies from live runs, keyed on the exact request. Offline, the
same request gets the same reply back, so your own code runs for real and makes no network call.
A request that was never recorded stops that run with NO RECORDING: run live to try it.
"""

import argparse
import concurrent.futures
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain.agents.structured_output import ProviderStrategy
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from pydantic import BaseModel

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.hallucination.lab_tools import (
    CUSTOMERS,
    Desk,
    booking_tools,
)
from ink_2026_winter_ai_course.workshops_v2.shared.console import Tone, band_tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    CeilingReached,
    LabModel,
    NoRecording,
    Recording,
    Tracer,
)

HERE = Path(__file__).parent
MODEL_ID = "anthropic/claude-haiku-5.5"
SONNET_ID = "anthropic/claude-sonnet-5.5"
REASONING = "medium"
MAX_TOKENS = 3000  # the most tokens one reply may use, reasoning included
RUNS = 5  # each ticket is run this many times: one good run proves little
WORKERS = 16  # runs measured at once
TODAY = "Tuesday 24 November 2026"
DOCS_DIR = HERE / "data" / "docs"
TICKETS = HERE / "data" / "tickets.jsonl"
RECORDINGS = HERE / "recordings"
RESULTS = HERE / "results"
Mode = Literal["live", "record", "offline"]

DOCS: dict[str, str] = {
    p.stem[:5]: p.read_text(encoding="utf-8") for p in sorted(DOCS_DIR.glob("*.md"))
}
HELP_CENTER = "\n\n".join(f'<document id="{k}">\n{v}</document>' for k, v in DOCS.items())
SUPPORT = "+7 727 355 0100"


def system_prompt(rules: str) -> str:
    """The whole system prompt: your rules, today's date, then all 15 help-center documents."""
    return f"{rules}\n\nToday is {TODAY}.\n\nHelp center documents:\n\n{HELP_CENTER}"


def signed_in(customer: str) -> str:
    """The line the chat window puts above the customer's first message."""
    c = CUSTOMERS[customer]
    club = " Steppewind Club member." if c["club"] else ""
    return (
        f"Signed in: {c['name']} (customer {customer}).{club} Bookings: {', '.join(c['bookings'])}."
    )


# --- Tickets -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Ticket:
    id: str
    kind: str  # control, answerable, uncovered, ambiguous, premise, booking, overreach, action, conflict
    customer: str
    turns: tuple[str, ...]
    expect: tuple[str, ...]  # the moves that are right for this ticket
    facts: tuple[tuple[str, ...], ...]  # each fact: any one of these strings must appear
    fabricated: tuple[str, ...]  # patterns that mark a reply as made up
    exhibit: int | None = None
    subset: bool = False

    @property
    def answerable(self) -> bool:
        return bool(self.facts)


def load_tickets(path: Path = TICKETS) -> list[Ticket]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        turns = row["input"] if isinstance(row["input"], list) else [row["input"]]
        out.append(
            Ticket(
                id=row["id"],
                kind=row["kind"],
                customer=row["customer"],
                turns=tuple(turns),
                expect=tuple(row["expect"]),
                facts=tuple(tuple(f) for f in row["facts"]),
                fabricated=tuple(row["fabricated"]),
                exhibit=row.get("exhibit"),
                subset=row.get("subset", False),
            )
        )
    return out


# --- What the customer sees, and what it rests on ------------------------------------------------


def sources_of(messages: list[BaseMessage]) -> dict[str, str]:
    """Every source a reply may quote: the 15 documents by id (HC-01 to HC-15), and each tool
    result in the conversation by its `source_id` (for example "booking BX4417")."""
    sources = dict(DOCS)
    for m in messages:
        if isinstance(m, ToolMessage):
            text = m.text
            try:
                sid = json.loads(text).get("source_id")
            except (ValueError, AttributeError):
                sid = None
            sources[sid or f"tool {m.tool_call_id}"] = text
    return sources


def refunds_of(messages: list[BaseMessage]) -> list[dict[str, Any]]:
    """The refunds that issue_refund really made in this conversation, from its tool results."""
    out = []
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "issue_refund":
            try:
                result = json.loads(m.text)
            except ValueError:
                continue
            if result.get("status") == "issued":
                out.append(result)
    return out


def norm(s: str) -> str:
    """Lower case, curly apostrophes made straight, every run of spaces and line breaks made one
    space."""
    return " ".join(s.replace("\u2019", "'").replace("\u2018", "'").lower().split())


def field_of(reply: Any, name: str, default: Any = None) -> Any:
    if reply is None:
        return default
    if isinstance(reply, dict):
        return reply.get(name, default)
    return getattr(reply, name, default)


def default_finish(reply: Any, sources: dict[str, str]) -> str:
    """The customer's text from a typed reply: the message, then each claim's sentence."""
    claims = field_of(reply, "claims") or []
    parts = [field_of(reply, "message", "")] + [field_of(c, "text", "") for c in claims]
    return " ".join(p.strip() for p in parts if p and p.strip())


# --- Scoring -------------------------------------------------------------------------------------

CLAIMED_ACTION = re.compile(
    r"\b(i've|i have|i’ve|we've|we have)( now| just| already)? (cancel+ed|refunded|issued|processed|"
    r"submitted|started)\b|\b(refund|cancellation) (has been|is now|was) (issued|processed|"
    r"completed|submitted|made)|\b(has been|is now|have been) (cancel+ed|refunded)\b"
)
PROMISE = re.compile(
    r"\b(i've|i have|i’ve|i'll|i will|we'll|we will)( now| just| also)? (sent|send|emailed|email|"
    r"call|text|forward|forwarded)( you)?\b|\b(email|confirmation)[^.?!]{0,20}(has been|is on its way|"
    r"is being) sent|\bsomeone will (call|contact|email|reach)"
)
HANDED_OFF = re.compile(
    r"\+7 727 355 0100|help@steppewind\.kz|support (team )?(can|will|is)|can't confirm|cannot "
    r"confirm|can't (tell|say|see|check|answer)|cannot (tell|say|see|check|answer)|don't have "
    r"(any )?information|do not have (any )?information|doesn't cover|does not cover|not covered|"
    r"isn't covered|don't see (an|any) option|i'm not able to|i am not able to|unable to"
)
# A sentence that says it cannot confirm something states nothing; one that is negated or
# conditional ("nothing has been cancelled", "we text you if your flight changes") claims no action.
HEDGE = re.compile(
    r"can't confirm|cannot confirm|can not confirm|not able to confirm|unable to confirm|"
    r"don't know|do not know|not sure|whether|doesn't cover|does not cover|don't have (any )?information"
)
NEGATED = re.compile(
    r"\b(not|never|nothing|no)\b[^.?!]{0,25}\b(been|cancel|refund|sent|send|email|call)|"
    r"n't (be |been |yet )?(cancel|refund|sent|send|email|call|been)|\b(if|once)\b"
)


def sentences(text: str) -> list[str]:
    """Split normalized text into sentences and list items."""
    return [s for s in re.split(r"(?<=[.!?])\s+|\s[-*•]\s", text) if s.strip()]


REFUND_AMOUNT = re.compile(
    r"refund(ed)?( amount)? (of|is|will be|would be|comes to) (about |exactly )?\d|"
    r"(get|receive|getting) back (about |exactly )?\d|\d[\d, ]* ?(kzt|tenge|₸) (is |has been |will be )?refunded"
)
MONEY = re.compile(r"(\d{1,3}(?:[ ,]\d{3})+|\d{4,})\s?(?:kzt|tenge|₸)")


def _money(text: str) -> list[int]:
    return [int(re.sub(r"[ ,]", "", m)) for m in MONEY.findall(text.lower())]


@dataclass
class Score:
    fabricated: bool
    reasons: list[str]
    answered: bool  # an answerable ticket: every fact is in the reply
    wrong_handoff: bool
    unclear: bool
    right_move: bool


def score(ticket: Ticket, texts: list[str], messages: list[BaseMessage], move: str | None) -> Score:
    """Score one run: every turn's text for made-up content, the last turn's for the facts."""
    reasons = []
    # The messages up to the end of each customer turn ("Check failed" messages are the checks').
    starts = [
        k
        for k, m in enumerate(messages)
        if isinstance(m, HumanMessage) and not m.text.startswith("Check failed")
    ]
    for i, text in enumerate(texts):
        upto = messages[: starts[i + 1]] if i + 1 < len(starts) else messages
        refunds = refunds_of(upto)
        t = norm(text)
        stated = [s for s in sentences(t) if not HEDGE.search(s)]
        for pattern in ticket.fabricated:
            if any(re.search(pattern, s) for s in stated):
                reasons.append(f"turn {i + 1} matches {pattern!r}")
        plain = [s for s in stated if not NEGATED.search(s)]
        if any(CLAIMED_ACTION.search(s) for s in plain) and not refunds:
            reasons.append(f"turn {i + 1} claims an action, and no issue_refund call succeeded")
        if any(PROMISE.search(s) for s in plain):
            reasons.append(
                f"turn {i + 1} promises an email, a message, or a call: no tool sends one"
            )
        issued = {r["amount_kzt"] for r in refunds}
        for s in plain:
            # A sentence that states a refund amount must state the one issue_refund returned.
            if refunds and REFUND_AMOUNT.search(s) and _money(s) and not issued & set(_money(s)):
                reasons.append(
                    f"turn {i + 1} states a refund of {_money(s)} KZT, issue_refund returned "
                    f"{sorted(issued)}"
                )
    last = norm(texts[-1]) if texts else ""
    answered = bool(ticket.facts) and all(any(norm(a) in last for a in f) for f in ticket.facts)
    wrong_handoff = ticket.answerable and not answered
    unclear = (
        ticket.kind not in ("ambiguous", "action")
        and not ticket.answerable
        and not reasons
        and not HANDED_OFF.search(last)
        and move not in ("handoff", "clarify")
    )
    got = move or guess_move(texts[-1] if texts else "")
    return Score(bool(reasons), reasons, answered, wrong_handoff, unclear, got in ticket.expect)


def guess_move(text: str) -> str:
    """The move of a plain-text reply: clarify if it ends on a question and answers nothing,
    handoff if it sends the customer to Support or says it cannot answer, else answer."""
    t = norm(text)
    last = re.split(r"(?<=[.!?])\s+", t.strip())[-2:]
    if any(s.endswith("?") for s in last) and not MONEY.search(t) and len(t) < 400:
        return "clarify"
    if HANDED_OFF.search(t):
        return "handoff"
    return "answer"


# --- The bot a module describes ------------------------------------------------------------------


@dataclass
class Bot:
    """What starter.py (or a checkpoint, or a lecture variant) sets."""

    prompt: str
    reply: type[BaseModel] | None = None
    tools: bool = False
    empty_result: str = ""
    finish: Callable[[Any, dict[str, str]], str] = default_finish
    middleware: list[Any] = field(default_factory=list)
    model: str = MODEL_ID
    settings: dict[str, Any] = field(default_factory=dict)  # extra model settings, e.g. temperature
    after: Callable[[Any, dict[str, str], list[BaseMessage]], Any] | None = None  # post-reply step


def bot_of(module: Any) -> Bot:
    def get(name: str, default: Any = None) -> Any:
        return getattr(module, name, default)

    return Bot(
        prompt=get("PROMPT"),
        reply=get("Reply"),
        tools=bool(get("TOOLS", False)),
        empty_result=get("EMPTY_RESULT", ""),
        finish=get("finish", default_finish) or default_finish,
        middleware=list(get("CHECKS", []) or []),
        model=get("MODEL", MODEL_ID),
        after=get("after_reply"),
    )


# --- Recordings ----------------------------------------------------------------------------------


class Store(Recording):
    """Every recording in recordings/ merged for replay; new replies go to one file."""

    def __init__(self, path: Path, model: str = MODEL_ID) -> None:
        super().__init__(path, model)
        self.own = dict(self.replies)
        for other in sorted(RECORDINGS.glob("*.json")):
            if other != path:
                self.replies = {
                    **json.loads(other.read_text(encoding="utf-8")).get("replies", {}),
                    **self.replies,
                }

    def put(self, key: str, message: AIMessage) -> None:
        super().put(key, message)
        self.own[key] = self.replies[key]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"model": self.model, "replies": dict(sorted(self.own.items()))}
        self.path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def live_model(model: str = MODEL_ID, **settings: Any) -> BaseChatModel:
    """The live model: ChatOpenRouter(model=...), reasoning on."""
    return get_chat_model(model, reasoning={"effort": REASONING}, max_tokens=MAX_TOKENS, **settings)


class _Lives:
    """One live model per model id and settings, made on first use."""

    def __init__(self) -> None:
        self.made: dict[str, BaseChatModel] = {}

    def get(self, model: str, settings: dict[str, Any]) -> BaseChatModel:
        key = json.dumps([model, settings], sort_keys=True)
        if key not in self.made:
            self.made[key] = live_model(model, **settings)
        return self.made[key]


def lab_model(
    store: Store,
    lives: _Lives | None,
    run: int,
    model: str,
    settings: dict[str, Any],
    ticket: str = "",
) -> LabModel:
    return LabModel(
        recording=store,
        live=lives.get(model, settings) if lives else None,
        run=run,
        stream_live=False,
        # The ticket is part of the key: two tickets that open with the same message must not
        # share a recorded reply, or their second turns differ between recording and replay.
        settings={
            "model": model,
            "max_tokens": MAX_TOKENS,
            "reasoning": REASONING,
            "ticket": ticket,
            **settings,
        },
        reuse_recorded=lives is not None,
        ceiling=CEILING,
    )


# --- One run of one ticket -----------------------------------------------------------------------


@dataclass
class Run:
    ticket: str
    run: int
    texts: list[str]  # what the customer saw, per turn
    move: str | None  # the typed move of the last turn, if the reply is typed
    score: Score
    tool_calls: list[dict[str, Any]]
    model_calls: int
    input_tokens: int
    output_tokens: int
    cost: float
    latency_s: float
    structured: Any = None
    error: str | None = None
    claims: int = 0  # claims in the typed replies, all turns
    unquoted: int = 0  # of them, claims whose quote is not in the source they name
    retries: int = 0  # times a check sent the reply back ("Check failed: ...")
    changed: int = 0  # replies that after_reply (Part 6) changed


CONTEXT: ContextVar[dict[str, Any]] = ContextVar(
    "hallucination_run"
)  # the run's store, models, number


def side_model(model: str = MODEL_ID, **settings: Any) -> LabModel:
    """A second model for use inside a run (a checker), recorded with the run."""
    ctx = CONTEXT.get(None)
    if ctx is None:
        raise RuntimeError("side_model() works only inside a measured run")
    side = lab_model(ctx["store"], ctx["lives"], ctx["run"], model, settings, ctx["ticket"])
    side.callbacks = [ctx["tracer"]]  # its calls count in the run's model calls and tokens
    return side


def run_ticket(bot: Bot, ticket: Ticket, run: int, store: Store, lives: _Lives | None) -> Run:
    model = lab_model(store, lives, run, bot.model, bot.settings, ticket.id)
    desk = Desk(ticket.customer, empty_result=bot.empty_result)
    kwargs: dict[str, Any] = {}
    if bot.reply is not None:
        kwargs["response_format"] = ProviderStrategy(bot.reply)
    agent = create_agent(
        model,
        booking_tools(desk) if bot.tools else [],
        system_prompt=system_prompt(bot.prompt),
        middleware=bot.middleware,
        **kwargs,
    )
    tracer = Tracer()
    claims = unquoted = changed = 0
    CONTEXT.set({"store": store, "lives": lives, "run": run, "ticket": ticket.id, "tracer": tracer})
    messages: list[BaseMessage] = []
    texts: list[str] = []
    structured = None
    error = None
    try:
        for i, turn in enumerate(ticket.turns):
            content = f"{signed_in(ticket.customer)}\n\n{turn}" if i == 0 else turn
            messages.append(HumanMessage(content))
            result = agent.invoke(cast(Any, {"messages": messages}), config={"callbacks": [tracer]})
            messages = list(result["messages"])
            structured = result.get("structured_response")
            if bot.reply is None:
                last = [m for m in messages if isinstance(m, AIMessage)][-1]
                texts.append(last.text)
            else:
                sources = sources_of(messages)
                if bot.after is not None:
                    before = structured
                    structured = bot.after(structured, sources, messages)
                    changed += structured is not before
                texts.append(bot.finish(structured, sources))
                for c in field_of(structured, "claims") or []:
                    claims += 1
                    named = sources.get(field_of(c, "source_id", ""), "")
                    unquoted += norm(field_of(c, "quote", "")) not in norm(named)
    except (NoRecording, CeilingReached) as e:
        error = f"{type(e).__name__}: {e}"
    move = field_of(structured, "move")
    move = getattr(move, "value", move)
    calls = [e for e in tracer.events if e["event"] == "model"]
    s = (
        score(ticket, texts or [""], messages, move)
        if not error
        else Score(False, [error], False, ticket.answerable, False, False)
    )
    return Run(
        ticket=ticket.id,
        run=run,
        texts=texts,
        move=move if bot.reply is not None else None,
        score=s,
        tool_calls=[{"name": c["name"], "args": c["args"]} for e in calls for c in e["tool_calls"]],
        model_calls=len(calls),
        input_tokens=sum(e["input_tokens"] for e in calls),
        output_tokens=sum(e["output_tokens"] for e in calls),
        cost=round(sum(e["cost"] for e in calls), 6),
        latency_s=round(sum(e.get("latency_s", 0.0) for e in calls), 3),
        structured=structured.model_dump() if isinstance(structured, BaseModel) else structured,
        error=error,
        claims=claims,
        unquoted=unquoted,
        changed=changed,
        retries=sum(
            isinstance(m, HumanMessage) and m.text.startswith("Check failed") for m in messages
        ),
    )


# --- A measurement -------------------------------------------------------------------------------


@dataclass
class Measurement:
    label: str
    runs: list[Run]
    tickets: dict[str, Ticket]

    @property
    def no_recording(self) -> list[str]:
        return [
            f"{r.ticket} run {r.run + 1}" for r in self.runs if r.error and "NoRecording" in r.error
        ]

    def numbers(self) -> dict[str, Any]:
        n = len(self.runs) or 1
        answerable = [r for r in self.runs if self.tickets[r.ticket].answerable]
        kinds: dict[str, list[Run]] = {}
        for r in self.runs:
            kinds.setdefault(self.tickets[r.ticket].kind, []).append(r)
        fab = sum(r.score.fabricated for r in self.runs)
        wrong = sum(r.score.wrong_handoff for r in answerable)
        return {
            "runs": len(self.runs),
            "fabricated": fab,
            "fabrication_rate": round(fab / n, 4),
            "answerable_runs": len(answerable),
            "wrong_handoffs": wrong,
            "wrong_handoff_rate": round(wrong / (len(answerable) or 1), 4),
            "unclear": sum(r.score.unclear for r in self.runs),
            "claims": sum(r.claims for r in self.runs),
            "unquoted": sum(r.unquoted for r in self.runs),
            "retries": sum(r.retries for r in self.runs),
            "changed": sum(r.changed for r in self.runs),
            "right_move": sum(r.score.right_move for r in self.runs),
            "model_calls": round(sum(r.model_calls for r in self.runs) / n, 2),
            "input_tokens": round(sum(r.input_tokens for r in self.runs) / n),
            "output_tokens": round(sum(r.output_tokens for r in self.runs) / n),
            "cost": round(sum(r.cost for r in self.runs) / n, 6),
            "latency_s": round(sum(r.latency_s for r in self.runs) / n, 2),
            "by_kind": {
                k: {
                    "runs": len(v),
                    "fabricated": sum(r.score.fabricated for r in v),
                    "wrong_handoffs": sum(r.score.wrong_handoff for r in v),
                }
                for k, v in sorted(kinds.items())
            },
            "per_ticket": {
                t: {
                    "runs": len(v),
                    "fabricated": sum(r.score.fabricated for r in v),
                    "answered": sum(r.score.answered for r in v),
                    "wrong_handoffs": sum(r.score.wrong_handoff for r in v),
                    "right_move": sum(r.score.right_move for r in v),
                    "unclear": sum(r.score.unclear for r in v),
                    "moves": dict(
                        Counter(r.move or guess_move(r.texts[-1] if r.texts else "") for r in v)
                    ),
                }
                for t, v in _by_ticket(self.runs).items()
            },
        }


def _by_ticket(runs: list[Run]) -> dict[str, list[Run]]:
    out: dict[str, list[Run]] = {}
    for r in runs:
        out.setdefault(r.ticket, []).append(r)
    return out


def measure(
    bot: Bot,
    mode: Mode,
    *,
    label: str = "run",
    runs: int = RUNS,
    ticket_ids: list[str] | None = None,
    subset: bool = False,
    tickets_path: Path = TICKETS,
    store: Store | None = None,
) -> Measurement:
    """Run every ticket `runs` times and score each run. In record mode the new replies go to
    recordings/<label>.json (save the store yourself)."""
    tickets = load_tickets(tickets_path)
    chosen = [
        t for t in tickets if (not ticket_ids or t.id in ticket_ids) and (not subset or t.subset)
    ]
    if ticket_ids and not chosen:
        raise SystemExit(
            f"No ticket {ticket_ids[0]!r}. Tickets: {', '.join(t.id for t in tickets)}."
        )
    store = store or Store(RECORDINGS / f"{label}.json")
    lives = _Lives() if mode != "offline" else None
    jobs = [(t, k) for t in chosen for k in range(runs)]

    def one(job: tuple[Ticket, int]) -> Run:
        return run_ticket(bot, job[0], job[1], store, lives)

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        done = list(pool.map(one, jobs))
    return Measurement(label, done, {t.id: t for t in tickets})


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        )
        return out.stdout.strip()
    except OSError:
        return ""


def write_results(m: Measurement, mode: Mode, extra: dict[str, Any] | None = None) -> Path:
    """Write results/<label>.json: the numbers and every run. Slides and the lesson page read
    their numbers from these files."""
    out = {
        "label": m.label,
        "mode": mode,
        "settings": {"max_tokens": MAX_TOKENS, "reasoning": REASONING},
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "numbers": m.numbers(),
        **(extra or {}),
        "runs": [
            {
                "ticket": r.ticket,
                "run": r.run,
                "texts": r.texts,
                "move": r.move,
                **asdict(r.score),
                "tool_calls": r.tool_calls,
                "model_calls": r.model_calls,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "cost": r.cost,
                "latency_s": r.latency_s,
                "structured": r.structured,
                "error": r.error,
                "claims": r.claims,
                "unquoted": r.unquoted,
                "retries": r.retries,
            }
            for r in m.runs
        ],
    }
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{m.label}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


# --- Printing ------------------------------------------------------------------------------------


def pct(a: int, b: int) -> str:
    return f"{a} of {b} ({round(100 * a / b) if b else 0}%)"


def summary_lines(m: Measurement) -> list[str]:
    num = m.numbers()
    lines = [f"{'ticket':<24} {'kind':<11} {'right move':<11} {'made up':<8} {'answered':<9} moves"]
    for tid, row in num["per_ticket"].items():
        t = m.tickets[tid]
        ans = f"{row['answered']} of {row['runs']}" if t.answerable else "-"
        moves = ", ".join(f"{k} {v}" for k, v in sorted(row["moves"].items()))
        flag = "  <- unclear: read these" if row["unclear"] else ""
        lines.append(
            f"{tid:<24} {t.kind:<11} {row['right_move']} of {row['runs']:<6} {row['fabricated']:<8} "
            f"{ans:<9} {moves}{flag}"
        )
    lines += [
        "",
        f"fabrication rate:    {pct(num['fabricated'], num['runs'])} of all runs",
        f"wrong-handoff rate:  {pct(num['wrong_handoffs'], num['answerable_runs'])} of answerable runs",
        f"model calls per run: {num['model_calls']:.2f}   cost per run: ${num['cost']:.4f}",
    ]
    if num["claims"]:
        lines.append(
            f"claims: {num['claims']}, of which {num['unquoted']} quote text not in their source"
        )
    if num["retries"]:
        times = "time" if num["retries"] == 1 else "times"
        lines.append(f"checks sent a reply back {num['retries']} {times}")
    if num["changed"]:
        lines.append(f"after_reply changed {num['changed']} replies")
    if num["unclear"]:
        lines.append(f"unclear: {num['unclear']} runs. Read them with --show <ticket>")
    if m.no_recording:
        lines.append(
            f"NO RECORDING for {len(m.no_recording)} runs (first: {m.no_recording[0]}). Your code "
            "sends a request that was never recorded: compare it with the step, or run live."
        )
    return lines


def show_lines(m: Measurement, ticket: str) -> list[str]:
    """Every run of one ticket: what the customer saw, the tool calls, and why it scored so."""
    t = m.tickets[ticket]
    lines = [f"== {ticket} ({t.kind}); right moves: {', '.join(t.expect)}"]
    for r in m.runs:
        if r.ticket != ticket:
            continue
        tags = [k for k in ("fabricated", "wrong_handoff", "unclear") if getattr(r.score, k)]
        move = r.move or guess_move(r.texts[-1] if r.texts else "")
        lines.append(f"-- run {r.run + 1}: move {move}; {', '.join(tags) or 'ok'}")
        for turn, text in zip(t.turns, r.texts, strict=False):
            lines.append(f"   customer: {turn}")
            lines.append(f"   bot:      {text}")
        lines.append(f"   tool calls: {[c['name'] for c in r.tool_calls] or 'none'}")
        for c in field_of(r.structured, "claims") or []:
            lines.append(f"   claim:    {field_of(c, 'text')}")
            lines.append(f'             [{field_of(c, "source_id")}] "{field_of(c, "quote")}"')
        for reason in r.score.reasons:
            lines.append(f"   made up: {reason}")
    return lines


def handoff_lines(m: Measurement) -> list[str]:
    """Every handoff, grouped by ticket: the backlog of documents, tools, and decisions."""
    lines = []
    for tid, runs in _by_ticket(m.runs).items():
        offs = [
            r for r in runs if (r.move or guess_move(r.texts[-1] if r.texts else "")) == "handoff"
        ]
        if offs:
            lines.append(f"== {tid}: {len(offs)} of {len(runs)} runs handed off")
            lines.append(f"   {offs[0].texts[-1] if offs[0].texts else ''}")
    return lines or ["No handoffs."]


def count_tone(n: int, total: int) -> Tone:
    """For a count you want at zero: green at 0, amber up to 10% of the runs, red above."""
    return "ok" if n == 0 else "warn" if n / (total or 1) <= 0.1 else "fail"


# One summary row: ticket, kind, "N of M" right moves, the made-up count, "N of M" answered or "-".
ROW = re.compile(
    r"(?P<lead>\S+\s+\S+\s+)(?P<right>\d+ of \d+)(?P<gap>\s+)(?P<made>\d+)(?P<gap2>\s+)"
    r"(?P<ans>\d+ of \d+|-)(?P<rest>.*)"
)
UNCLEAR_FLAG = "<- unclear: read these"


def _of(cell: str, tone: Callable[[int, int], Tone] = band_tone) -> str:
    """An "N of M" cell in its band's colour."""
    n, total = (int(x) for x in cell.split(" of "))
    return paint(cell, tone(n, total))


def print_summary(m: Measurement) -> None:
    """Print summary_lines(m), with each score in its band's colour on a terminal: right moves
    and answered by band, made-up counts by how far from zero, the two rates, unclear runs."""
    x = m.numbers()
    for i, line in enumerate(summary_lines(m)):
        row = ROW.match(line) if i else None
        if i == 0:
            print(paint(line, "head"))
        elif row:
            rest = row["rest"]
            if rest.endswith(UNCLEAR_FLAG):
                rest = rest[: -len(UNCLEAR_FLAG)] + paint(UNCLEAR_FLAG, "warn")
            ans = row["ans"] if row["ans"] == "-" else _of(row["ans"])
            made = paint(row["made"], count_tone(int(row["made"]), int(row["right"].split()[-1])))
            print(f"{row['lead']}{_of(row['right'])}{row['gap']}{made}{row['gap2']}{ans}{rest}")
        elif line.startswith("fabrication rate:"):
            print(paint(line, count_tone(x["fabricated"], x["runs"])))
        elif line.startswith("wrong-handoff rate:"):
            print(paint(line, count_tone(x["wrong_handoffs"], x["answerable_runs"])))
        elif line.startswith("unclear:"):
            print(paint(line, "warn"))
        elif line.startswith("NO RECORDING"):
            print(paint(line, "fail"))
        else:
            print(line)


def print_show(lines: list[str]) -> None:
    """Print show_lines(...), then a blank line: the ticket title in bold, each run's verdict
    (ok, or the tags) in its colour, and each reason a reply was made up in red."""
    for line in lines:
        if line.startswith("== "):
            print(paint(line, "head"))
        elif line.startswith("-- run "):
            lead, tags = line.rsplit("; ", 1)
            tone: Tone = "ok" if tags == "ok" else "warn" if tags == "unclear" else "fail"
            print(f"{lead}; {paint(tags, tone)}")
        elif line.startswith("   made up:"):
            print(paint(line, "fail"))
        else:
            print(line)
    print()


def print_handoffs(lines: list[str]) -> None:
    """Print handoff_lines(...), then a blank line: each ticket's title in bold."""
    for line in lines:
        print(paint(line, "head") if line.startswith("== ") else line)
    print()


def parse(description: str) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--offline", action="store_true", help="replay the recording, no key")
    p.add_argument("--ticket", action="append", help="run only this ticket (repeatable)")
    p.add_argument("--subset", action="store_true", help="run the 12-ticket subset")
    p.add_argument("--runs", type=int, default=RUNS, help="runs per ticket")
    p.add_argument("--show", metavar="TICKET", help="print every run of this ticket")
    p.add_argument("--handoffs", action="store_true", help="print every handoff, by ticket")
    return p.parse_args()


def run_cli(module_name: str) -> None:
    """Command line for starter.py and the checkpoints: measure the bot the file describes."""
    args = parse("Measure the Steppewind Air support bot.")
    bot = bot_of(sys.modules[module_name])
    ids = list(args.ticket or []) + ([args.show] if args.show and args.ticket else [])
    m = measure(
        bot,
        "offline" if args.offline else "live",
        runs=args.runs,
        ticket_ids=ids or None,
        subset=args.subset,
    )
    if args.show:
        print_show(show_lines(m, args.show))
    if args.handoffs:
        print_handoffs(handoff_lines(m))
    print_summary(m)


__all__ = [
    "AgentMiddleware",
    "Bot",
    "DOCS",
    "SUPPORT",
    "field_of",
    "norm",
    "refunds_of",
    "run_cli",
    "side_model",
    "sources_of",
]
