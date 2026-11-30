"""Plumbing for starter.py: the forward-pass client (decision and extraction models), the LLM steps,
the harness that runs every pipeline on the 24 emails, the comparison table, and the command line.
You don't need to edit this file. The text the models read is in prompts.py.

What runs live and what replays:
    decision and extraction calls   live on your key, or replayed with --offline. A full run of the
                                    mixed pipeline (24 emails x 5 runs) costs about $0.03 live
    the LLM-only pipeline           always replayed from recordings/llm.json, with the waiting
                                    time and cost each call measured when it was recorded
    the cascade's hand-on           replayed: it sends the LLM-only request (thinking off), with the
                                    company rules once Part 4 is written
    the reply step                  replayed: written from the answer key's facts, the same for
                                    every pipeline. It is not graded; it shows where time and money go

A request that was never recorded (for example your own field specs, with --offline) stops with
a message: drop --offline to run it live.
"""

import argparse
import hashlib
import json
import statistics
import subprocess
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
from langchain_core.messages import HumanMessage, SystemMessage

from ink_2026_winter_ai_course.llm import get_api_key, get_chat_model
from ink_2026_winter_ai_course.workshops_v2.decision_extract.freight import (
    FACTS,
    HERE,
    SEVERITIES,
    Email,
    fact_right,
    load_emails,
)
from ink_2026_winter_ai_course.workshops_v2.decision_extract.prompts import (
    ACTION_OPTIONS,
    LLM_PROMPT,
    LLM_PROMPT_WITH_RULES,
    REPLY_PROMPT,
    FactsAndDecision,
)
from ink_2026_winter_ai_course.workshops_v2.shared.console import BAND_TONE, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    LATENCY_KEY,
    LabModel,
    NoRecording,
    Recording,
    usage_of,
)

LLM_ID = "anthropic/claude-haiku-5.5"
LLM_PRICE = (0.10, 0.50)  # dollars per million input and output tokens (shared/verified.md)
THINKING = {"on": {"effort": "medium"}, "off": {"enabled": False}}
MAX_TOKENS = 2000
RUNS = 5  # each email runs 5 times: one run can't show whether the answer is stable
WORKERS = 8  # emails run side by side, so a live run takes seconds, not minutes
RECORDINGS = HERE / "recordings"
RESULTS = HERE / "results"
FORWARD = RECORDINGS / "forward.json"
LLM = RECORDINGS / "llm.json"
Mode = Literal["live", "record", "offline"]


# --- One model call, as the harness sees it ---------------------------------------------------


@dataclass
class Call:
    """One model call's answers, waiting time, and cost.

    For a decision call, `answers` maps each question to its pick, and `top` to the pick's
    probability. For an extraction call, `answers` maps each field to its value (None: the text
    does not say). For an LLM call, `answers` holds the facts, `action`, and `severity`.
    """

    model: str
    answers: dict[str, Any]
    latency_s: float
    cost: float
    top: dict[str, float] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)  # an LLM call's token counts

    def top_probability(self, question: str = "action") -> float:
        """The probability of the pick for one decision question (1.0 for an LLM: it gives none)."""
        return self.top.get(question, 1.0)


# --- Decision and extraction models through OpenRouter -----------------------------------------


class ForwardPass:
    """Decision and extraction calls: live through OpenRouter's `/decisions` and `/extractions`
    endpoints, recorded, or replayed from recordings/forward.json. A recorded call keeps the
    waiting time and cost measured live, so an offline table shows real numbers."""

    def __init__(self, mode: Mode, path: Path = FORWARD) -> None:
        self.mode, self.path = mode, path
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.calls: dict[str, dict[str, Any]] = data.get("calls", {})
        self.lock = threading.Lock()
        self.memo: dict[str, dict[str, Any]] = {}
        self._client: Any = None

    def decide(self, model: str, state: str, questions: dict, run: int = 0) -> Call:
        """Ask a decision model typed questions about `state`. Returns each pick and its probability."""
        entry = self._call(
            "decisions", {"model": model, "state": state, "questions": questions}, run
        )
        answers, top = {}, {}
        for qid, answer in entry["response"]["answers"].items():
            kind = answer.get("type")
            probs = {k: float(v) for k, v in (answer.get("probabilities") or {}).items()}
            if kind == "choice":
                answers[qid] = answer.get("choice")
            elif kind == "score":
                best = (
                    max(probs, key=lambda k: probs[k])
                    if probs
                    else str(round(answer.get("score", 0)))
                )
                if best.isdigit() and int(best) < len(SEVERITIES):  # levels keyed by index
                    answers[qid] = SEVERITIES[int(best)]
                else:  # keyed by the level's text, "Major: damage ..."
                    answers[qid] = best.split(":")[0].strip()
            elif kind == "noul":
                p = float(answer.get("noul", 0.0))
                answers[qid], probs = p >= 0.5, {"true": p, "false": 1 - p}
            else:  # a refusal, or a type this lab does not use
                answers[qid] = None
            top[qid] = max(probs.values()) if probs else 0.0
        return Call(model, answers, entry["latency_s"], _cost(entry["response"]), top)

    def extract(self, model: str, state: str, fields: dict, run: int = 0) -> Call:
        """Ask an extraction model for typed fields from `state`. A field it can't find is None."""
        entry = self._call("extractions", {"model": model, "state": state, "fields": fields}, run)
        answers = {name: a.get("value") for name, a in entry["response"]["answers"].items()}
        return Call(model, answers, entry["latency_s"], _cost(entry["response"]))

    def _call(self, kind: str, body: dict, run: int) -> dict[str, Any]:
        digest = hashlib.sha256(json.dumps([kind, body], sort_keys=True).encode()).hexdigest()
        key = f"{digest[:16]}/{run}"
        with self.lock:
            if key in self.memo:  # the same call twice in one run of the lab: pay once
                return self.memo[key]
            if self.mode == "record" and key in self.calls:  # recorded earlier: pay once
                return self.calls[key]
        if self.mode == "offline":
            if key not in self.calls:
                raise NoRecording(
                    f"No recorded reply for this request ({key}) in {self.path.name}. "
                    "Offline replays the shipped requests only: drop --offline to run your "
                    "own field specs or questions live (about $0.03 for a full run)."
                )
            return self.calls[key]
        started = time.perf_counter()
        response = self._live(kind, body)
        entry = {"response": response, "latency_s": round(time.perf_counter() - started, 3)}
        with self.lock:
            self.memo[key] = entry
            if self.mode == "record":
                self.calls[key] = entry
        return entry

    def _live(self, kind: str, body: dict) -> dict[str, Any]:
        with self.lock:
            if self._client is None:
                from openrouter import OpenRouter

                self._client = OpenRouter(api_key=get_api_key().get_secret_value())
        endpoint = getattr(self._client.alpha, kind)
        for attempt in range(4):
            try:
                return endpoint.create(**body).model_dump(mode="json")
            except Exception as error:
                status = getattr(error, "status_code", None)
                busy = status == 429 or (status or 0) >= 500
                retry = busy or isinstance(error, httpx.TransportError)  # busy, not wrong
                if not retry or attempt == 3:
                    raise ForwardError(
                        f"The {kind} call to {body['model']} failed"
                        + (f" ({status})" if status else "")
                        + f": {str(error).strip()[:300]}"
                    ) from error
                time.sleep(2**attempt)
        raise AssertionError("unreachable")

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"calls": dict(sorted(self.calls.items()))}
        self.path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


class ForwardError(Exception):
    """A decision or extraction call that OpenRouter refused, for example a field spec it can't read."""


def _cost(response: dict[str, Any]) -> float:
    return float((response.get("usage") or {}).get("cost") or 0.0)


# --- The LLM steps (Haiku 5.5) ----------------------------------------------------------------


class LLMSteps:
    """The LLM-only pipeline's one call, and the reply step. Replayed from recordings/llm.json."""

    def __init__(self, record: bool = False, path: Path = LLM) -> None:
        self.record = record
        self.rules = False  # True once Part 4 is written: a hand-on reads the company rules too
        self.recording = Recording(path, model=LLM_ID)
        self._live: dict[str, Any] = {}

    def model(self, thinking: str, run: int) -> LabModel:
        live = None
        if self.record:
            if thinking not in self._live:
                self._live[thinking] = get_chat_model(
                    LLM_ID, reasoning=THINKING[thinking], max_tokens=MAX_TOKENS
                )
            live = self._live[thinking]
        return LabModel(  # recording: a request already recorded replays, so it is paid once
            recording=self.recording,
            live=live,
            run=run,
            settings={"thinking": thinking},
            reuse_recorded=self.record,
        )

    def facts_and_decision(
        self, email: Email, run: int = 0, thinking: str = "off", rules: bool | None = None
    ) -> Call:
        """The LLM-only pipeline's step: Haiku pulls the five facts and decides, in one call.
        With `rules`, its prompt also holds the company rules (None: once Part 4 is written)."""
        rules = self.rules if rules is None else rules
        llm = self.model(thinking, run).with_structured_output(
            FactsAndDecision, method="json_schema", include_raw=True
        )
        prompt = LLM_PROMPT_WITH_RULES if rules else LLM_PROMPT
        out = llm.invoke([SystemMessage(prompt), HumanMessage(email.text)])
        parsed = out["parsed"].model_dump() if out["parsed"] is not None else {}
        return _llm_call(f"{LLM_ID} (thinking {thinking})", parsed, out["raw"])

    def write_reply(self, email: Email) -> Call:
        """The reply step, the same for every pipeline: written from the answer key's facts."""
        what = "goods lost or short" if email.lost else _what(email)
        prompt = REPLY_PROMPT.format(shipment_id=email.id, what=what, action=email.action)
        reply = self.model("off", 0).invoke([HumanMessage(prompt)])
        return _llm_call(LLM_ID, {"reply": reply.text}, reply)

    def save(self) -> None:
        self.recording.save()


def _llm_call(model: str, answers: dict, message: Any) -> Call:
    usage = usage_of(message)
    cost = (
        usage["cost"]
        or (usage["input_tokens"] * LLM_PRICE[0] + usage["output_tokens"] * LLM_PRICE[1]) / 1e6
    )
    latency = message.response_metadata.get(LATENCY_KEY, usage["latency_s"]) or 0.0
    extra = {"output_tokens": usage["output_tokens"], "reasoning_tokens": usage["reasoning"]}
    return Call(model, answers, float(latency), round(cost, 8), extra=extra)


def _what(email: Email) -> str:
    parts = []
    if email.facts["claim_usd"] is not None:
        parts.append(f"goods damaged, quote {email.facts['claim_usd']} USD")
    if email.facts["days_late"]:
        parts.append(f"{email.facts['days_late']} days late")
    return ", ".join(parts) or "a problem with the delivery"


# --- One pipeline run, and its score ----------------------------------------------------------


@dataclass
class Outcome:
    """One email on one run through one pipeline."""

    email: str
    run: int
    facts: dict[str, Any]
    action: str | None
    severity: str | None
    latency_s: float  # waiting time: steps that run side by side count once
    cost: float
    handed_on: bool = False
    top: float | None = None  # the decision model's probability for its action

    def key(self) -> str:
        """The whole answer as text, to check whether runs agree."""
        return json.dumps([self.facts, self.action, self.severity], sort_keys=True, default=str)


Runner = Callable[[Email, int], Outcome]


def run_pipeline(runner: Runner, emails: list[Email], runs: int) -> list[Outcome]:
    """Run every email `runs` times, emails side by side. Each outcome's numbers are its own."""
    jobs = [(e, r) for e in emails for r in range(runs)]
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        return list(pool.map(lambda job: runner(*job), jobs))


def summarize(outcomes: list[Outcome], emails: list[Email]) -> dict[str, Any]:
    """The table's numbers for one pipeline."""
    by_id = {e.id: e for e in emails}
    waits = [o.latency_s for o in outcomes]
    fields_right = [
        sum(fact_right(n, o.facts.get(n), by_id[o.email].facts[n]) for n in FACTS) / len(FACTS)
        for o in outcomes
    ]
    answers: dict[str, set[str]] = {}
    for o in outcomes:
        answers.setdefault(o.email, set()).add(o.key())
    severities = [o for o in outcomes if o.severity is not None]
    return {
        "runs": len(outcomes),
        "cost_per_1000": round(1000 * statistics.fmean(o.cost for o in outcomes), 4),
        "median_s": round(statistics.median(waits), 3),
        "max_s": round(max(waits), 3),
        "fields": round(statistics.fmean(fields_right), 4),
        "action": round(statistics.fmean(o.action == by_id[o.email].action for o in outcomes), 4),
        "severity": round(
            statistics.fmean(o.severity == by_id[o.email].severity for o in severities), 4
        )
        if severities
        else None,
        "stable": round(statistics.fmean(len(a) == 1 for a in answers.values()), 4),
        "handed_on": round(statistics.fmean(o.handed_on for o in outcomes), 4),
    }


def wrong_actions(outcomes: list[Outcome], emails: list[Email]) -> str:
    """Each email whose action broke the policy: the wrong answer, in how many runs, and the
    decision model's mean probability for it (none for an LLM)."""
    by_id = {e.id: e for e in emails}
    wrong: dict[tuple[str, str | None], list[Outcome]] = {}
    for o in outcomes:
        if o.action != by_id[o.email].action:
            wrong.setdefault((o.email, o.action), []).append(o)
    runs = {o.email for o in outcomes}
    per = len(outcomes) // max(len(runs), 1)
    parts = []
    for (email, action), outs in sorted(wrong.items()):
        probs = [o.top for o in outs if o.top is not None and not o.handed_on]
        p = f", p {statistics.fmean(probs):.2f}" if probs else ""
        parts.append(f"{email}: {action} {len(outs)}/{per}{p}")
    return "; ".join(parts)


def invented(outcomes: list[Outcome], emails: list[Email]) -> dict[str, list[str]]:
    """Facts filled in where the email does not give one: {fact: [email ids]}."""
    by_id = {e.id: e for e in emails}
    out: dict[str, set[str]] = {}
    for o in outcomes:
        for name in FACTS:
            want, got = by_id[o.email].facts[name], o.facts.get(name)
            if want is None and not fact_right(name, got, None):
                out.setdefault(name, set()).add(o.email)
    return {name: sorted(ids) for name, ids in out.items()}


# --- The table ----------------------------------------------------------------------------------


def band(value: float | None, good: float, fair: float, lower: bool = False) -> str:
    """A score's band as a tag: [good], [fair], or [poor]."""
    if value is None:
        return ""
    ok = (value <= good, value <= fair) if lower else (value >= good, value >= fair)
    return "[good]" if ok[0] else "[fair]" if ok[1] else "[poor]"


def banded(value_text: str, b: str, width: int = 6) -> str:
    """A value, then its band tag padded to `width`, together in the band's colour."""
    cell = f"{value_text} {b:>{width}}"
    return paint(cell, BAND_TONE[b.strip("[]")]) if b else cell


def print_table(rows: list[tuple[str, dict[str, Any]]], baseline: dict[str, Any] | None) -> None:
    """One row per pipeline. Cost and waiting time are banded against LLM-only, thinking off."""
    head = (
        f"{'Pipeline':<34}{'Cost /1,000':>18}{'Median wait':>18}{'Slowest':>9}"
        f"{'Fields':>14}{'Action':>14}{'Severity':>14}{'Stable':>14}"
    )
    print(paint(head, "head"))
    print("-" * len(head))
    for label, s in rows:
        rel_cost = s["cost_per_1000"] / baseline["cost_per_1000"] if baseline else None
        rel_wait = s["median_s"] / baseline["median_s"] if baseline else None
        print(
            f"{label:<34}"
            + banded(
                f"{'$' + format(s['cost_per_1000'], '.4f'):>11}", band(rel_cost, 0.5, 1.0, True)
            )
            + banded(f"{format(s['median_s'], '.2f') + ' s':>11}", band(rel_wait, 0.5, 1.0, True))
            + f"{format(s['max_s'], '.1f') + ' s':>9}"
            + "".join(
                banded(f"{_pct(s[k]):>7}", band(s[k], *bands))
                for k, bands in (
                    ("fields", (0.9, 0.75)),
                    ("action", (0.9, 0.75)),
                    ("severity", (0.9, 0.75)),
                    ("stable", (1.0, 0.9)),
                )
            )
        )
        if s.get("handed_on"):
            print(f"{'':<34}handed on to the LLM: {_pct(s['handed_on'])} of runs")


def _pct(value: float | None) -> str:
    return "  -  " if value is None else f"{100 * value:.0f}%"


# --- Results files ----------------------------------------------------------------------------


def write_results(
    label: str, models: list[str], outcomes: list[Outcome], emails: list[Email]
) -> Path:
    """Write results/<label>.json: the summary and every outcome, for decks and lesson pages."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{label}.json"
    data = {
        "label": label,
        "models": models,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "summary": summarize(outcomes, emails),
        "invented": invented(outcomes, emails),
        "outcomes": [o.__dict__ for o in sorted(outcomes, key=lambda o: (o.email, o.run))],
    }
    path.write_text(json.dumps(data, indent=1, default=str) + "\n", encoding="utf-8")
    return path


def _git_sha() -> str:
    done = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        cwd=HERE,
        check=False,
    )
    return done.stdout.strip()


# --- The command line -------------------------------------------------------------------------


@dataclass
class Lab:
    """What starter.py's functions get: the forward-pass client, the LLM steps, and the emails."""

    forward: ForwardPass
    llm: LLMSteps
    emails: list[Email]
    runs: int


def make_lab(mode: Mode, only: list[str] | None = None, runs: int = RUNS) -> Lab:
    """Load the emails (only some, with --only) and set up the models for one run of the lab."""
    emails = load_emails()
    if only:
        wanted = {i.upper() for i in only}
        unknown = sorted(wanted - {e.id for e in emails})
        if unknown:
            raise SystemExit(f"No email {', '.join(unknown)}. The ids are in data/emails.jsonl.")
        emails = [e for e in emails if e.id in wanted]
    return Lab(ForwardPass(mode), LLMSteps(record=mode == "record"), emails, runs)


def parse_args(doc: str | None) -> argparse.Namespace:
    """Read the command line: --offline, --only, --runs (and --record, for maintainers)."""
    parser = argparse.ArgumentParser(
        description=doc, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--offline", action="store_true", help="replay recordings, no key needed")
    group.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--only", nargs="+", metavar="ID", help="run only these emails (FX-40817 ...)"
    )
    parser.add_argument("--runs", type=int, default=RUNS, help=f"runs per email (default {RUNS})")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be 1 or more")
    if args.offline and args.runs > RUNS:
        parser.error(f"--offline has {RUNS} recorded runs per email: use --runs {RUNS} or fewer")
    return args


def mode_of(args: argparse.Namespace) -> Mode:
    """Which mode the command line asked for: offline, record, or live."""
    return "offline" if args.offline else "record" if args.record else "live"


def not_written(part: str, error: NotImplementedError | None = None) -> None:
    print(
        f"{paint('Not written yet', 'todo')}: {part}"
        + (f" ({error})" if error and str(error) else "")
    )


# --- Running the pipelines --------------------------------------------------------------------


class Replies:
    """The reply step for each email, written once and shared by every pipeline."""

    def __init__(self, llm: LLMSteps) -> None:
        self.llm, self.lock, self.done = llm, threading.Lock(), {}

    def __call__(self, email: Email) -> Call:
        with self.lock:
            if email.id not in self.done:
                self.done[email.id] = self.llm.write_reply(email)
            return self.done[email.id]


def llm_outcome(lab: Lab, email: Email, run: int, thinking: str, rules: bool = False) -> Outcome:
    """One email through the LLM-only pipeline's step: one Haiku call for facts and decision."""
    call = lab.llm.facts_and_decision(email, run, thinking, rules)
    facts = {f: call.answers.get(f) for f in FACTS}
    return Outcome(
        email.id,
        run,
        facts,
        call.answers.get("action"),
        call.answers.get("severity"),
        round(call.latency_s, 3),
        call.cost,
    )


def mixed_outcome(out: dict[str, Any]) -> Outcome:
    """Turn the mixed pipeline's output into an outcome. Extract and decide ran side by side, so
    the waiting time counts the slower of the two; a hand-on to the LLM comes after both."""
    facts, decision, final = out["facts"], out["decision"], out["final"]
    handed_on = final.model != decision.model  # the LLM answered instead
    wait = max(facts.latency_s, decision.latency_s) + (final.latency_s if handed_on else 0.0)
    cost = facts.cost + decision.cost + (final.cost if handed_on else 0.0)
    return Outcome(
        out["email"].id,
        out["run"],
        {f: facts.answers.get(f) for f in FACTS},
        final.answers.get("action"),
        final.answers.get("severity"),
        round(wait, 3),
        cost,
        handed_on,
        decision.top_probability("action"),
    )


def run_cli(m: Any, doc: str | None) -> int:
    """Run every pipeline that starter.py has written so far and print one table.
    `m` is the starter module (or a checkpoint): its constants and functions are read here."""
    args = parse_args(doc)
    mode = mode_of(args)
    lab = make_lab(mode, args.only, args.runs)
    replies = Replies(lab.llm)
    rows: list[tuple[str, dict[str, Any]]] = []
    found: dict[str, dict[str, list[str]]] = {}
    later: list[str] = []
    record: dict[str, tuple[list[str], list[Outcome]]] = {}

    def add(label: str, slug: str, models: list[str], outcomes: list[Outcome]) -> None:
        rows.append((label, summarize(outcomes, lab.emails)))
        found[label] = invented(outcomes, lab.emails)
        record[slug] = (models, outcomes)

    try:
        for thinking in ("on", "off"):
            outs = run_pipeline(
                lambda e, r, t=thinking: llm_outcome(lab, e, r, t), lab.emails, lab.runs
            )
            add(f"LLM-only, thinking {thinking}", f"llm_{thinking}", [LLM_ID], outs)
        # Part 4 is written once the option text differs from the plain policy options.
        rules = m.ACTION_CRITERIA != ACTION_OPTIONS
        lab.llm.rules = rules
        tag, suffix = (", company rules", "-rules") if rules else ("", "")
        if rules:
            outs = run_pipeline(
                lambda e, r: llm_outcome(lab, e, r, "off", rules=True), lab.emails, lab.runs
            )
            add("LLM-only, thinking off, company rules", "llm_off-rules", [LLM_ID], outs)
        missing = [f for f in FACTS if f not in m.EXTRACT_FIELDS]
        if missing:
            later.append(f"Step 1: EXTRACT_FIELDS has no {', '.join(missing)}")
        else:
            add(
                f"Mixed: {_short(m.EXTRACT_MODEL)} + {_short(m.DECIDE_MODEL)}{tag}",
                "mixed" + suffix,
                [m.EXTRACT_MODEL, m.DECIDE_MODEL],
                _mixed(lab, m, m.DECIDE_MODEL),
            )
            if "severity" not in m.DECIDE_QUESTIONS:
                later.append("Step 2: DECIDE_QUESTIONS has no severity question")
            if m.CASCADE_AT is None:
                later.append("Part 3: CASCADE_AT is None")
            else:
                try:
                    outs = _mixed(lab, m, m.DECIDE_MODEL, cascade=True)
                    add(
                        f"Mixed, cascade at {m.CASCADE_AT}{tag}",
                        "cascade" + suffix,
                        [m.EXTRACT_MODEL, m.DECIDE_MODEL, LLM_ID],
                        outs,
                    )
                except NotImplementedError as error:
                    later.append(f"Part 3 ({error})")
            if not rules:
                later.append("Part 4: ACTION_CRITERIA is still the plain policy options")
            for model in m.DECIDE_MODELS:
                add(
                    f"Mixed: {_short(m.EXTRACT_MODEL)} + {_short(model)}{tag}",
                    "maker-" + model.replace("/", "-").replace(".", "-") + suffix,
                    [m.EXTRACT_MODEL, model],
                    _mixed(lab, m, model),
                )
        reply_calls = [replies(e) for e in lab.emails]
    except (NoRecording, ForwardError) as error:
        print(paint(str(error), "fail"))
        return 1
    print(f"{len(lab.emails)} emails x {lab.runs} runs. Mode: {mode}.")
    print(
        paint(
            "Each row is the facts-and-decision steps. Cost and waiting-time bands compare each row",
            "dim",
        )
    )
    print(paint("with LLM-only, thinking off.", "dim") + "\n")
    print_table(rows, rows[1][1] if len(rows) > 1 else None)
    reply_cost = 1000 * statistics.fmean(c.cost for c in reply_calls)
    reply_wait = statistics.median(c.latency_s for c in reply_calls)
    print(
        f"\nThe reply step, the same in every pipeline (Haiku writes it): ${reply_cost:.4f} per "
        f"1,000 emails, median {reply_wait:.2f} s. Add it to any row for the whole pipeline."
    )
    print(paint("\nFacts filled in that the email does not give (answer key: empty):", "head"))
    for label, facts in found.items():
        text = "; ".join(f"{name}: {', '.join(ids)}" for name, ids in facts.items()) or "none"
        print(f"  {label}: {paint(text, 'fail' if facts else 'ok')}")
    print(
        paint(
            "\nActions that break the policy (email: answer, runs; the decision model's probability):",
            "head",
        )
    )
    for (label, _), (_, outs) in zip(rows, record.values(), strict=True):
        text = wrong_actions(outs, lab.emails) or "none"
        print(f"  {label}: {paint(text, 'fail' if text != 'none' else 'ok')}")
    for part in later:
        not_written(part)
    if mode == "record":
        lab.forward.save()
        lab.llm.save()
        for slug, (models, outs) in record.items():
            write_results(slug, models, outs, lab.emails)
    return 0


def _mixed(lab: Lab, m: Any, model: str, cascade: bool = False) -> list[Outcome]:
    pipeline = m.mixed_pipeline(lab, model, cascade)
    return run_pipeline(
        lambda e, r: mixed_outcome(pipeline.invoke({"email": e, "run": r})), lab.emails, lab.runs
    )


def _short(model: str) -> str:
    return model.split("/")[-1]
