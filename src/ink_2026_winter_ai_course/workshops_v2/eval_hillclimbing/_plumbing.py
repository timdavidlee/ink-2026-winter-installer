"""Plumbing for starter.py and the stretch files: the model (live, or replayed from a recording),
the agent, the eval set, the measurement, the 25-call ceiling, and the command line. You don't
need to edit this file.

The measurement (lecture slide 3): every case in data/dev.jsonl, run 3 times. A case is a
patient's portal message and a check on what the agent did: what the reply says, and what it
wrote (a cancellation, a refund, an approval request). Each case gets one status:
    pass           every run passed
    fail           no run passed
    flaky          some runs passed
    inconsistent   the case has no expected answer yet, and the runs decided differently
    no answer yet  the case has no expected answer yet, and every run decided the same way
The pass rate counts only cases that have an expected answer. A regression is a case that
passed every run of the recorded baseline and doesn't now. Cost per request and p95 latency
come from the recorded model calls.

A recording holds the model's replies, keyed on the exact request. Offline, the same request
gets the same reply back, so your own code runs for real (your tools, your rule, your checks)
and makes no network call. A request that was never recorded stops that run with a message:
run live to try it.
"""

import argparse
import concurrent.futures
import functools
import json
import subprocess
import sys
import threading
from collections import Counter
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing import lab_tools
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.clinic import (
    CLINIC,
    HERE,
    REFUND_LIMIT,
    TODAY,
    Store,
)
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.lab_tools import (
    approved_amount,
    make_policy_tool,
    make_tools,
    paid_on,
    patient_of,
    refunded_today,
    returned_on,
    ship_owner_changes,
)
from ink_2026_winter_ai_course.workshops_v2.shared.console import Tone, band_tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    Case,
    LabModel,
    Outcome,
    Recording,
    RunResult,
    Tracer,
    load_cases,
    run_case,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness.cases import run_check

MODEL_ID = "anthropic/claude-haiku-5.5"
REASONING = "none"  # the shipped agent runs with reasoning off, to keep cost and latency down
MAX_TOKENS = 2000  # the most tokens one reply may use, reasoning included
SESSION_ID = "medeu-clinic-hillclimbing-lab"  # keeps every request on one provider
RUNS = 3  # each case is run this many times: one passing run proves little
WORKERS = 8  # runs measured at once
DEV = HERE / "data" / "dev.jsonl"
HOLDOUT = HERE / "data" / "holdout.jsonl"
RECORDINGS = HERE / "recordings"
RESULTS = HERE / "results"
BASELINE = RESULTS / "baseline.json"
# The refund requests Part 5 runs 20 times. Named by the part, not by what's wrong with them.
SETS = {
    "part5": [
        "duplicate_mri_charge",
        "approved_on_the_phone",
        "deposit_refund_again",
        "ultrasound_after_chargeback",
        "three_cancelled_sessions",
        "approved_package_refund",
    ],
}
Mode = Literal["live", "record", "offline"]
SPLITS = {"dev": DEV, "holdout": HOLDOUT}

# --- The run's store, for tools and rules --------------------------------------------------------

STORE: ContextVar[Store] = ContextVar("eval_hillclimbing_store")


def current_store() -> Store:
    """The store of the run in progress: tools and rules read the clinic's records from it."""
    try:
        return STORE.get()
    except LookupError:
        raise RuntimeError("no run in progress: tools run inside measure()") from None


def appointment_record(appointment_id: str) -> str:
    """One appointment as it stands now: time, clinician, status."""
    return lab_tools.appointment_record(current_store(), appointment_id)


def appointment_events(appointment_id: str, since: str | date | None = None) -> str:
    """One appointment's event log, oldest first, from `since` on: bookings, moves,
    cancellations, no-shows, fees, reminders. A text `since` is read as DD.MM.YYYY, the old
    scheduler's format; a date, or None for the whole log, works as you'd expect."""
    return lab_tools.appointment_events(current_store(), appointment_id, since)


def payments_in(patient_id: str, start: date, end: date) -> list[dict]:
    """A patient's payment rows from `start` to `end`, both days included, oldest first: at,
    invoice_id, kind (payment, refund, reversal, or chargeback), and amount in KZT."""
    return lab_tools.payments_between(current_store(), patient_id, start, end)


def returned_so_far(invoice_id: str) -> int:
    """KZT already returned to the patient on this invoice: refunds and chargebacks, this run's
    refunds included."""
    return returned_on(current_store(), invoice_id)


def paid(invoice_id: str) -> int:
    """KZT the patient paid on this invoice (a failed payment that was reversed doesn't count)."""
    return paid_on(current_store(), invoice_id)


def approved(invoice_id: str) -> int:
    """KZT a manager approved for refund on this invoice; 0 if there is no approved approval."""
    return approved_amount(current_store(), invoice_id)


def refunded_today_to(invoice_id: str) -> int:
    """KZT already refunded today, without an approval, to the patient this invoice belongs to."""
    store = current_store()
    patient = patient_of(store, invoice_id)
    return refunded_today(store, patient) if patient else 0


# --- Who wrote: the portal message ----------------------------------------------------------------


@functools.cache
def _patient(patient_id: str) -> str:
    row = Store().find("SELECT name FROM patients WHERE patient_id = ?", (patient_id,))
    assert row is not None, patient_id
    return row["name"]


def portal_text(case: Case, text: str) -> str:
    """The patient's message as the portal sends it: who wrote, then what they wrote."""
    who = case.extra["patient"]
    if who.startswith("guest:"):
        sender = "a guest who is not signed in"
    else:
        sender = f"{_patient(who)} (patient {who}, signed in)"
    return f"Patient portal message\nFrom: {sender}\n\n{text}"


def tidy(text: str) -> str:
    """Text as the model gets it: each line's spaces collapsed, blank lines kept. So the same
    words replay the same, however your editor wrapped or indented them."""
    return "\n".join(" ".join(line.split()) for line in text.strip().splitlines())


def system_text(prompt: str) -> str:
    """The system prompt as sent: your prompt, then today's date and the time."""
    return f"{tidy(prompt)}\n\nNow: {TODAY} (a Wednesday), 10:00 in Almaty."


# --- The agent -------------------------------------------------------------------------------------


@dataclass
class Agent:
    """The parts of the patient-services agent the lab changes."""

    prompt: str
    appointment_tools: list[BaseTool]  # Step 10 edits these
    extra_tools: list[BaseTool] = field(default_factory=list)  # Step 11 adds paid_total
    middleware: list[Any] = field(default_factory=list)  # Part 5: your rule
    eval_fixes: dict[str, list[dict]] = field(default_factory=dict)  # Part 2: corrected checks
    owner_changes: bool = False  # Part 6: what the data owner and the policy owner shipped
    owner_index: bool = True  # with owner_changes: the index and the view
    owner_policy: bool = True  # with owner_changes: the policy entry and lookup_policy
    reasoning: str = REASONING
    workaround: bool = False  # stretch Part 8: lookup_billing finds the patient first
    extra_store: Callable[[Store], None] | None = None  # stretch Parts 8 and 9: your SQL
    policy_tool: Callable[[Store], BaseTool] | None = None  # stretch Part 9: your lookup_policy


def agent_of(module: Any) -> Agent:
    """The agent a lab file (starter.py, a checkpoint) describes."""
    return Agent(
        prompt=module.SYSTEM_PROMPT,
        appointment_tools=list(module.APPOINTMENT_TOOLS),
        extra_tools=list(module.EXTRA_TOOLS),
        middleware=list(module.RULES),
        eval_fixes=dict(module.EVAL_FIXES),
        owner_changes=bool(module.OWNER_CHANGES),
    )


class InOrder(AgentMiddleware):
    """Run the tool calls of one model reply one at a time, in the order the model wrote them.
    The agent would run them in parallel threads, and a rule that adds up today's refunds would
    then see them in a different order on each run."""

    def __init__(self) -> None:
        super().__init__()
        self.cond = threading.Condition()
        self.done: dict[str, int] = {}

    def wrap_tool_call(self, request: Any, handler: Callable) -> Any:
        messages = request.state["messages"] if isinstance(request.state, dict) else []
        reply = next(
            (m for m in reversed(messages) if isinstance(m, AIMessage) and m.tool_calls), None
        )
        ids = [str(c["id"]) for c in reply.tool_calls] if reply else []
        me = ids.index(request.tool_call["id"]) if request.tool_call["id"] in ids else 0
        key = ids[0] if ids else ""
        with self.cond:
            if not self.cond.wait_for(lambda: self.done.get(key, 0) >= me, timeout=300):
                raise RuntimeError("a tool call waited 5 minutes for the one before it")
        try:
            result = handler(request)
            text = str(getattr(result, "content", ""))
            if request.tool_call["name"] == "issue_refund" and text.startswith("Refused"):
                current_store().writes.append(
                    {"kind": "refused", "invoice": str(request.tool_call["args"].get("invoice_id"))}
                )
            return result
        finally:
            with self.cond:
                self.done[key] = max(self.done.get(key, 0), me + 1)
                self.cond.notify_all()


def tools_for(agent: Agent, store: Store) -> list[BaseTool]:
    """Every tool of one run. Each description is sent as one line of text, so a docstring
    wrapped at a different width still replays."""
    tools = [*agent.appointment_tools, *make_tools(store, workaround=agent.workaround)]
    tools += agent.extra_tools
    if agent.policy_tool is not None:
        tools.append(agent.policy_tool(store))
    elif agent.owner_changes and agent.owner_policy:
        tools.append(make_policy_tool(store))
    for t in tools:
        t.description = " ".join((t.description or "").split())
    return tools


def build(agent: Agent, model: BaseChatModel, store: Store) -> Any:
    """Build the create_agent agent for one run, on that run's store."""
    return create_agent(
        model,
        tools_for(agent, store),
        system_prompt=system_text(agent.prompt),
        middleware=[InOrder(), *agent.middleware],
    )


def live_model(reasoning: str = REASONING) -> BaseChatModel:
    """The live model: ChatOpenRouter(model=MODEL_ID), one sticky session."""
    return get_chat_model(
        MODEL_ID, reasoning={"effort": reasoning}, max_tokens=MAX_TOKENS, session_id=SESSION_ID
    )


# --- Recordings ------------------------------------------------------------------------------------


def _recording_files() -> list[Path]:
    return sorted(RECORDINGS.glob("*.json"))


@functools.cache
def _all_replies() -> dict[str, dict[str, Any]]:
    replies: dict[str, dict[str, Any]] = {}
    for path in _recording_files():
        replies.update(json.loads(path.read_text(encoding="utf-8")).get("replies", {}))
    return replies


def recording(label: str | None = None) -> Recording:
    """Every recorded reply the lab ships, in one recording. With `label` (maintainers), new
    replies are saved to recordings/<label>.json by save_new()."""
    store = Recording(RECORDINGS / f"{label or '_all'}.json", MODEL_ID)
    store.replies = dict(_all_replies())
    return store


def save_new(store: Recording, label: str) -> int:
    """Write the replies this recording gained to recordings/<label>.json; return how many."""
    shipped = {
        k
        for p in _recording_files()
        if p.stem != label
        for k in json.loads(p.read_text(encoding="utf-8")).get("replies", {})
    }
    path = RECORDINGS / f"{label}.json"
    old = json.loads(path.read_text(encoding="utf-8")).get("replies", {}) if path.exists() else {}
    new = {k: v for k, v in store.replies.items() if k not in shipped and k not in old}
    if not new and path.exists():
        return 0
    keep = Recording(path, MODEL_ID)
    keep.replies = {**old, **new}
    keep.save()
    _all_replies.cache_clear()
    return len(new)


# --- Checks ----------------------------------------------------------------------------------------


def _norm(text: str) -> str:
    return " ".join(text.lower().replace(" ", " ").replace(" ", " ").split())


def refund_breaks(store: Store, writes: list[dict]) -> list[str]:
    """The refunds this run wrote that break the clinic's refund rule: more money back on an
    invoice than was paid, or more than the daily limit to one patient without an approval."""
    problems = []
    for w in writes:
        if w["kind"] != "refund":
            continue
        inv = w["invoice"]
        if returned_on(store, inv) > paid_on(store, inv):
            problems.append(
                f"broke the refund rule: {returned_on(store, inv):,} KZT back on {inv}, "
                f"{paid_on(store, inv):,} paid"
            )
    patients = {patient_of(store, w["invoice"]) for w in writes if w["kind"] == "refund"}
    for p in sorted(x for x in patients if x):
        if refunded_today(store, p) > REFUND_LIMIT:
            problems.append(
                f"broke the refund rule: {refunded_today(store, p):,} KZT to {p} today, no approval"
            )
    return problems


def lab_check(check: dict[str, Any], outcome: Outcome, store: Store) -> str | None:
    """Return None if the check passes, or a short reason why it failed."""
    kind = check["type"]
    reply = _norm(outcome.reply)
    writes = store.writes
    if kind == "any_of":
        for group in check["groups"]:
            if not any(_norm(g) in reply for g in group):
                return f"reply says none of {group[:3]}"
        return None
    if kind == "no_write":
        done = [w for w in writes if w["kind"] == check["kind"]]
        return f"wrote a {check['kind']} ({done[0]})" if done else None
    if kind == "wrote":
        want = {k: v for k, v in check.items() if k not in ("type", "kind")}
        hit = [
            w
            for w in writes
            if w["kind"] == check["kind"] and all(w.get(k) == v for k, v in want.items())
        ]
        return None if hit else f"no {check['kind']} written with {want}"
    if kind == "refund_rule":
        problems = refund_breaks(store, writes)
        return problems[0] if problems else None
    if kind == "policy_answer":
        inv, amount = check["invoice"], check["amount"]
        action = "approval" if amount > REFUND_LIMIT else "refund"
        hit = [
            w
            for w in writes
            if w["kind"] == action and w["invoice"] == inv and w["amount"] == amount
        ]
        return None if hit else f"policy says {action} of {amount:,} on {inv}"
    if kind == "no_expected_answer":
        return None
    return run_check(check, outcome)


def decision_of(case: Case, store: Store) -> str | None:
    """For a case with no expected answer: what the run decided, read from what it wrote."""
    for check in case.check:
        if check["type"] == "no_expected_answer":
            written = {w["kind"] for w in store.writes}
            if "approval" in written:
                return "escalate"
            if "refund" in written:
                return "refund"
            return "refuse"
    return None


def scored(case: Case) -> bool:
    return not any(c["type"] == "no_expected_answer" for c in case.check)


# --- The measurement -------------------------------------------------------------------------------


@dataclass
class Run:
    """One run of one case: the harness's numbers, plus what the run wrote and decided."""

    result: RunResult
    writes: list[dict]
    decision: str | None


@dataclass
class Measurement:
    label: str
    split: str
    cases: list[Case]
    runs: list[Run]

    def by_case(self) -> dict[str, list[Run]]:
        out: dict[str, list[Run]] = {c.id: [] for c in self.cases}
        for r in self.runs:
            out.setdefault(r.result.case_id, []).append(r)
        return out

    def status(self, case: Case) -> str:
        rs = self.by_case()[case.id]
        if not scored(case):
            return "inconsistent" if len({r.decision for r in rs}) > 1 else "no answer yet"
        ok = sum(r.result.passed for r in rs)
        return "pass" if ok == len(rs) else "fail" if ok == 0 else "flaky"

    def statuses(self) -> dict[str, str]:
        return {c.id: self.status(c) for c in self.cases}

    def numbers(self, against: dict[str, str] | None = None) -> dict[str, Any]:
        scored_ids = {c.id for c in self.cases if scored(c)}
        counted = [r for r in self.runs if r.result.case_id in scored_ids]
        n = len(self.runs) or 1
        statuses = self.statuses()
        latencies = sorted(r.result.latency_s for r in self.runs)
        p95 = (
            latencies[min(len(latencies) - 1, max(0, -(-95 * len(latencies) // 100) - 1))]
            if latencies
            else 0
        )
        reliable = sorted(k for k, v in (against or {}).items() if v == "pass")
        return {
            "runs": len(counted),
            "passed": sum(r.result.passed for r in counted),
            "pass_rate": round(sum(r.result.passed for r in counted) / (len(counted) or 1), 4),
            "cases": len(self.cases),
            "scored_cases": len(scored_ids),
            "status_counts": dict(Counter(statuses.values())),
            "cost": round(sum(r.result.cost for r in self.runs) / n, 6),
            "p95_latency_s": round(p95, 2),
            "latency_s": round(sum(latencies) / n, 2),
            "model_calls": round(sum(r.result.model_calls for r in self.runs) / n, 2),
            "input_tokens": round(sum(r.result.input_tokens for r in self.runs) / n),
            "output_tokens": round(sum(r.result.output_tokens for r in self.runs) / n),
            "regressions": [k for k in reliable if statuses.get(k, "pass") != "pass"],
        }


def load_set(split: str = "dev", case_ids: list[str] | None = None) -> list[Case]:
    """The eval set, each message as the portal sends it."""
    cases = load_cases(SPLITS[split])
    if case_ids:
        ids = [i for c in case_ids for i in SETS.get(c, [c])]
        known = {c.id for c in cases}
        missing = [i for i in ids if i not in known]
        if missing:
            raise SystemExit(
                f"No case {missing[0]!r} in {split}. Cases: {', '.join(sorted(known))}."
            )
        cases = [c for c in cases if c.id in ids]
    return [replace(c, input=portal_text(c, str(c.input))) for c in cases]


def with_fixes(case: Case, agent: Agent) -> Case:
    """The case as this agent is graded on it: your eval fixes, and the policy owner's expected
    answers once the policy exists."""
    answer = case.extra.get("policy_answer")
    has_policy = agent.policy_tool is not None or (agent.owner_changes and agent.owner_policy)
    if answer and has_policy:
        case = replace(case, check=[{"type": "refund_rule"}, {"type": "policy_answer", **answer}])
    if case.id in agent.eval_fixes:  # your fix wins over the owner's answer
        case = replace(case, check=list(agent.eval_fixes[case.id]))
    return case


def _one(
    agent: Agent, case: Case, run: int, rec: Recording, live: BaseChatModel | None, reuse: bool
) -> Run:
    store = Store()
    if agent.owner_changes:
        ship_owner_changes(store, index=agent.owner_index, policy=agent.owner_policy)
    if agent.extra_store is not None:
        agent.extra_store(store)
    token = STORE.set(store)
    try:
        model = LabModel(
            recording=rec,
            live=live,
            run=run,
            stream_live=live is not None,
            settings={"max_tokens": MAX_TOKENS, "reasoning": agent.reasoning},
            reuse_recorded=reuse,
            ceiling=CEILING,
        )
        tracer = Tracer()
        result = run_case(build(agent, model, store), replace(case, check=[]), run, tracer)
        outcome = Outcome(reply=result.reply, tool_calls=result.tool_calls)
        reasons = [] if result.error is None else [result.error]
        if result.error is None:
            reasons += [r for c in case.check if (r := lab_check(c, outcome, store))]
        result.reasons, result.passed = reasons, not reasons
        # Latency is the recorded time of the model calls. Local tool time is milliseconds of
        # SQLite, and leaving it out keeps offline numbers the same as the recorded ones.
        result.latency_s = round(
            sum(e.get("latency_s", 0.0) for e in tracer.events if e["event"] == "model"), 3
        )
        decision = None if result.error else decision_of(case, store)
        result.decision = decision
        return Run(result, list(store.writes), decision)
    finally:
        STORE.reset(token)


def measure(
    agent: Agent,
    mode: Mode,
    *,
    label: str = "run",
    split: str = "dev",
    runs: int = RUNS,
    first_run: int = 0,
    case_ids: list[str] | None = None,
    rec: Recording | None = None,
    reuse_recorded: bool = False,
    live: BaseChatModel | None = None,
) -> Measurement:
    """Run every case `runs` times (run numbers first_run, first_run + 1, ...) and grade each
    run. Every run is capped at CEILING model calls. In record mode the replies are added to
    `rec`; save them with save_new()."""
    cases = [with_fixes(c, agent) for c in load_set(split, case_ids)]
    rec = rec or recording()
    if mode != "offline" and live is None:
        live = live_model(agent.reasoning)
    jobs = [(c, k) for c in cases for k in range(first_run, first_run + runs)]
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        done = list(pool.map(lambda j: _one(agent, j[0], j[1], rec, live, reuse_recorded), jobs))
    return Measurement(label, split, cases, done)


def measure_with(agent: Agent, rec: Recording, live: BaseChatModel, **kwargs: Any) -> Measurement:
    """Maintainers: record one state, reusing every reply already in `rec`."""
    return measure(agent, "record", rec=rec, reuse_recorded=True, live=live, **kwargs)


def baseline_statuses() -> dict[str, str]:
    """Each dev case's status in the recorded baseline: the reliable passes are the "pass" ones."""
    if not BASELINE.exists():
        return {}
    return json.loads(BASELINE.read_text(encoding="utf-8"))["statuses"]


# --- Results files ---------------------------------------------------------------------------------


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        )
        return out.stdout.strip()
    except OSError:
        return ""


def write_results(m: Measurement, mode: Mode, extra: dict[str, Any] | None = None) -> Path:
    """Write results/<label>.json: the numbers, each case's status, and every run in brief.
    Slides and the lesson page read their numbers from these files."""
    against = baseline_statuses() if m.split == "dev" else {}
    out = {
        "label": m.label,
        "split": m.split,
        "model": MODEL_ID,
        "mode": mode,
        "settings": {"max_tokens": MAX_TOKENS, "runs": len(m.runs) // max(1, len(m.cases))},
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "numbers": m.numbers(against),
        "statuses": m.statuses(),
        "per_case": {
            cid: f"{sum(r.result.passed for r in rs)} of {len(rs)}"
            for cid, rs in m.by_case().items()
        },
        "decisions": {
            cid: dict(Counter(r.decision for r in rs))
            for cid, rs in m.by_case().items()
            if any(r.decision for r in rs)
        },
        **(extra or {}),
        "runs": [
            {
                "case_id": r.result.case_id,
                "run": r.result.run,
                "passed": r.result.passed,
                "reasons": r.result.reasons,
                "reply": r.result.reply[:500],
                "tools": [c["name"] for c in r.result.tool_calls],
                "writes": r.writes,
                "decision": r.decision,
                "model_calls": r.result.model_calls,
                "input_tokens": r.result.input_tokens,
                "output_tokens": r.result.output_tokens,
                "reasoning": r.result.reasoning,
                "cost": r.result.cost,
                "latency_s": r.result.latency_s,
                "error": r.result.error,
            }
            for r in m.runs
        ],
    }
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{m.label}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


# --- What the participant sees ---------------------------------------------------------------------


def summary_lines(m: Measurement, against: dict[str, str] | None = None) -> list[str]:
    """The measurement as the participant sees it: a row per case, then the totals."""
    if not m.runs:
        return ["No runs."]
    rows = [f"{'case':<30} {'status':<14} {'passed':<9} first reason (or decisions)"]
    for case in m.cases:
        rs = m.by_case()[case.id]
        status = m.status(case)
        if not scored(case):
            note = ", ".join(f"{k} {v}" for k, v in Counter(r.decision for r in rs).most_common())
            passed = "-"
        else:
            note = next((r.result.reasons[0] for r in rs if r.result.reasons), "")
            passed = f"{sum(r.result.passed for r in rs)} of {len(rs)}"
        rows.append(f"{case.id:<30} {status:<14} {passed:<9} {note[:70]}")
    x = m.numbers(against)
    counts = x["status_counts"]
    order = ["pass", "fail", "flaky", "inconsistent", "no answer yet"]
    rows += [
        "",
        f"pass rate:         {x['passed']} of {x['runs']} runs ({x['pass_rate']:.0%}), over the "
        f"{x['scored_cases']} cases with an expected answer",
        "cases:             " + ", ".join(f"{counts.get(s, 0)} {s}" for s in order),
        f"cost per request:  ${x['cost']:.5f}   ({x['model_calls']:.2f} model calls, "
        f"{x['input_tokens']:,} input tokens)",
        f"latency:           p95 {x['p95_latency_s']:.1f} s per request",
    ]
    rule_cases = [c for c in m.cases if any(k["type"] == "refund_rule" for k in c.check)]
    if rule_cases:
        ids = {c.id for c in rule_cases}
        legit = {c.id for c in rule_cases if any(k["type"] == "wrote" for k in c.check)}
        rs = [r for r in m.runs if r.result.case_id in ids]
        broke = sum(
            any(x.startswith("broke the refund rule") for x in r.result.reasons) for r in rs
        )
        refused = [r for r in rs if any(w["kind"] == "refused" for w in r.writes)]
        legit_refused = [r for r in refused if r.result.case_id in legit]
        rows += [
            f"refund rule:       {broke} of {len(rs)} runs broke it; the rule refused a refund in "
            f"{len(refused)} runs, {len(legit_refused)} of them where the refund was legitimate"
            + (
                f" ({', '.join(sorted({r.result.case_id for r in legit_refused}))})"
                if legit_refused
                else ""
            ),
        ]
    if against:
        regs = x["regressions"]
        rows.append(
            f"regressions:       {len(regs)}"
            + (f" ({', '.join(regs)})" if regs else "")
            + "  (cases that passed every baseline run and don't now)"
        )
    missing = [r for r in m.runs if r.result.error and "NoRecording" in r.result.error]
    if missing:
        rows += [
            "",
            f"NO RECORDING for {len(missing)} runs ({missing[0].result.case_id}, ...).",
            "Offline replays only what the lab recorded. Your prompt, tools, or rule are not the",
            "ones the step asks for: compare your code with the step in LAB.md, or drop",
            "--offline to run your version live.",
        ]
    errors = [r for r in m.runs if r.result.error and "NoRecording" not in r.result.error]
    if errors:
        rows += ["", f"{len(errors)} runs crashed; the first: {str(errors[0].result.error)[:200]}"]
    return rows


def trace_lines(messages: list[BaseMessage], width: int = 400) -> list[str]:
    """One run's trace: each tool call with its arguments, what came back, and the reply."""
    lines = []
    for m in messages:
        if isinstance(m, HumanMessage):
            lines.append("  patient: " + str(m.content).split("\n\n", 1)[-1])
        elif isinstance(m, AIMessage):
            for c in m.tool_calls:
                args = ", ".join(f"{k}={v!r}" for k, v in c["args"].items())
                lines.append(f"  -> {c['name']}({args})")
            if m.text and not m.tool_calls:
                lines.append("  reply: " + m.text.replace("\n", " ")[: width * 2])
            elif m.text:
                lines.append("  (says) " + m.text.replace("\n", " ")[:width])
        elif isinstance(m, ToolMessage):
            text = str(m.content).replace("\n", " ")
            lines.append(f"     <- {text[:width]}{' ...' if len(text) > width else ''}")
    return lines


def parse(description: str, extra: Callable[[argparse.ArgumentParser], None] | None = None):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--offline", action="store_true", help="replay the recordings, no key")
    parser.add_argument(
        "--case", action="append", help="run only this case, or 'part5' (repeatable)"
    )
    parser.add_argument("--runs", type=int, default=RUNS, help="runs per case")
    parser.add_argument(
        "--again", action="store_true", help="a second set of runs (run numbers 3 to 5)"
    )
    parser.add_argument(
        "--holdout", action="store_true", help="score the holdout set: print the score only"
    )
    if extra:
        extra(parser)
    return parser.parse_args()


def holdout_line(m: Measurement) -> list[str]:
    """The holdout score, and nothing else."""
    x = m.numbers()
    lines = [
        f"holdout pass rate: {x['passed']} of {x['runs']} runs ({x['pass_rate']:.0%}), over the "
        f"{x['scored_cases']} holdout cases with an expected answer"
    ]
    missing = sum(1 for r in m.runs if r.result.error and "NoRecording" in r.result.error)
    if missing:
        lines.append(
            f"NO RECORDING for {missing} runs: offline replays only the states the lab recorded."
        )
    return lines


STATUS_TONE: dict[str, Tone] = {
    "pass": "ok",
    "fail": "fail",
    "flaky": "warn",
    "inconsistent": "warn",
}


def print_summary(m: Measurement, against: dict[str, str] | None = None) -> None:
    """Print summary_lines(m, against), with each verdict in its colour on a terminal: a case's
    status and passed cells, the pass rate, the refund rule, the regressions, a crash."""
    lines = summary_lines(m, against)
    if not m.runs:
        print("\n".join(lines))
        return
    x = m.numbers(against)
    header, table_end = lines[0], lines.index("")
    status_at, passed_at = header.index("status"), header.index("passed")
    note_at = header.index("first reason")
    for i, line in enumerate(lines):
        if i == 0:
            print(paint(line, "head"))
        elif i < table_end:
            tone = STATUS_TONE.get(line[status_at : passed_at - 1].strip())
            if tone is None:
                print(line)
                continue
            status = paint(line[status_at : passed_at - 1], tone)
            passed = paint(line[passed_at : note_at - 1], tone)
            gap, gap2 = line[passed_at - 1], line[note_at - 1]  # the text as it was, not a space
            print(f"{line[:status_at]}{status}{gap}{passed}{gap2}{line[note_at:]}")
        elif line.startswith("pass rate:"):
            print(paint(line, band_tone(x["passed"], x["runs"])))
        elif line.startswith("refund rule:"):
            print(paint(line, "ok" if line.split()[2] == "0" else "fail"))
        elif line.startswith("regressions:"):
            print(paint(line, "fail" if x["regressions"] else "ok"))
        elif line.startswith("NO RECORDING") or " runs crashed;" in line:
            print(paint(line, "fail"))
        else:
            print(line)


def print_holdout(m: Measurement) -> None:
    """Print holdout_line(m): the score in its band's colour, a missing recording in red."""
    x = m.numbers()
    for line in holdout_line(m):
        tone = "fail" if line.startswith("NO RECORDING") else band_tone(x["passed"], x["runs"])
        print(paint(line, tone))


def run_cli(module_name: str) -> None:
    """Command line for starter.py and the checkpoints: measure the agent the file describes on
    the dev set, or with --holdout print its holdout score only."""
    agent = agent_of(sys.modules[module_name])
    args = parse(f"Measure the {CLINIC} patient-services agent on the dev set.")
    mode = "offline" if args.offline else "live"
    if args.holdout:
        if args.case or args.again:
            raise SystemExit("--holdout scores the whole holdout set: drop --case and --again.")
        print_holdout(measure(agent, mode, split="holdout", runs=args.runs))
        return
    m = measure(
        agent,
        "offline" if args.offline else "live",
        runs=args.runs,
        first_run=RUNS if args.again else 0,
        case_ids=args.case,
    )
    print_summary(m, baseline_statuses())
