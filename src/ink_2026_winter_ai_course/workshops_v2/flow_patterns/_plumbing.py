"""Plumbing for starter.py: the two models (live, or replayed from a recording), the back-office
store and tools, the requests and their checks, the 25-call ceiling, the measurement, the
replies the code paths send, and the command line. You don't need to edit this file. The
prompts and schemas the models read are in prompts.py.

A recording holds the models' replies from live runs, keyed on the exact request. Offline, the
same request gets the same reply back, so your own code runs for real and makes no network
call. A request that was never recorded (you changed a prompt, a schema, or what a call sends)
stops with a message: run it live to try your own change.
"""

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, NoReturn

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import BaseTool
from pydantic import Field

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.flow_patterns.insurer import (
    COMPANY,
    HERE,
    Store,
    dollars,
)
from ink_2026_winter_ai_course.workshops_v2.flow_patterns.lab_tools import (
    SEARCH_SECONDS,
    make_tools,
)
from ink_2026_winter_ai_course.workshops_v2.shared.console import band_tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    CeilingReached,
    LabModel,
    NoRecording,
    Recording,
    RunResult,
    Tracer,
    load_cases,
    run_case,
    summarize,
)

MODEL_ID = "anthropic/claude-sonnet-5.5"  # the large model: the agent loop
SMALL_MODEL_ID = "anthropic/claude-haiku-5.5"  # the small model: extraction, router, ranking
REASONING = {MODEL_ID: "low", SMALL_MODEL_ID: "none"}
MAX_TOKENS = 2000  # the most tokens one reply may use, reasoning included
RUNS = 3  # each request runs 3 times: live replies vary, so one run proves little
REQUESTS = HERE / "data" / "requests.jsonl"
RECORDING = HERE / "recordings" / "backoffice.json"
RESULTS = HERE / "results"
TRACES = HERE / "traces"  # one JSON Lines file per run, written as it goes (git-ignored)
Mode = Literal["live", "record", "offline"]

PARTS = ("fallback", "router", "fan_out")  # the core parts, in the order of the steps
REQUESTS_OF = {"loop": None, "fallback": "fallback", "router": "router", "fan_out": "fan_out",
               "cascade": None}  # fmt: skip
WHO_PICKS = {
    "fallback": "code",
    "router": "code, after one LLM call",
    "fan_out": "code",
    "cascade": "code, after a check",
    "loop": "the model, step by step",
}


# --- The models ---------------------------------------------------------------------------


@dataclass
class Budget:
    """Model calls one run has asked for, across both models."""

    calls: int = 0


class PatternModel(LabModel):
    """The lab's model: replays offline, calls OpenRouter live, and shares one 25-call ceiling
    with the run's other model."""

    budget: Budget = Field(default_factory=Budget)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any):
        self.budget.calls += 1
        if self.budget.calls > self.ceiling:
            raise CeilingReached(
                f"model call {self.budget.calls} is over the ceiling of {self.ceiling}"
            )
        self.calls = 0  # the shared budget is the ceiling; LabModel's own count never trips
        return super()._generate(messages, stop, run_manager, **kwargs)


def live_model(model_id: str) -> BaseChatModel:
    """Return ChatOpenRouter for one of the two model ids."""
    return get_chat_model(
        model_id, reasoning={"effort": REASONING[model_id]}, max_tokens=MAX_TOKENS
    )


def make_models(
    mode: Mode, recording: Recording, run: int, budget: Budget, reuse_recorded: bool = False
) -> tuple[PatternModel, PatternModel]:
    """Return (small, large) for one run: both replay offline and call OpenRouter otherwise."""
    models = []
    for model_id in (SMALL_MODEL_ID, MODEL_ID):
        models.append(
            PatternModel(
                recording=recording,
                live=None if mode == "offline" else live_model(model_id),
                run=run,
                settings={
                    "model": model_id,
                    "max_tokens": MAX_TOKENS,
                    "reasoning": REASONING[model_id],
                },
                stream_live=True,
                budget=budget,
                reuse_recorded=reuse_recorded,
            )
        )
    return models[0], models[1]


# --- What a pattern gets and returns -------------------------------------------------------


@dataclass
class Office:
    """What every pattern gets for one run: the two models, the store, and the eight tools."""

    small: PatternModel
    large: PatternModel
    store: Store
    tools: list[BaseTool]
    search_seconds: float = 0.0  # Part 3: how long the fan out's searches took


@dataclass
class Reply:
    """What a pattern answers, and the path it took (shown in the table)."""

    text: str
    path: str


@dataclass
class Lookup:
    """Part 1: what `find_claim` found. `step` is the fallback step that stopped the chain:
    "regex", "extract", "search", or "ask". `claim` is the claim it found (a dict), or None;
    `candidates` are the claims to list when it has to ask."""

    step: str
    claim: dict | None = None
    candidates: list[dict] = field(default_factory=list)


# --- The replies the code paths send (no model call) ---------------------------------------


def claim_status_reply(claim: dict) -> str:
    """A claim's status, written by code."""
    return (
        f"Claim {claim['claim_id']} ({claim['description']}, {claim['holder']}, policy "
        f"{claim['policy_id']}) is {claim['status']}. Filed {claim['filed_at']}, amount "
        f"{dollars(claim['amount_cents'])}."
    )


def ask_which(candidates: list[dict]) -> str:
    """The fallback's last step: a question, not a guess."""
    if not candidates:
        return (
            "I can't find that claim. Which claim do you mean? Please give the claim ID "
            "(like C-1042) or the policyholder's full name."
        )
    listed = "; ".join(f"{c['claim_id']} ({c['description']}, {c['status']})" for c in candidates)
    return f"Which claim do you mean? I found {len(candidates)}: {listed}. Please reply with the claim ID."


def provider_total_reply(store: Store, route: Any) -> Reply | None:
    """Part 2's second code path: the total paid to one provider in a period, reversed payments
    left out. None if the route has no single known provider or no dates."""
    provider = store.provider(route.provider)
    if provider is None or not route.start or not route.end:
        return None
    t = store.total_paid(provider["provider_id"], route.start, route.end)
    text = (
        f"We paid {provider['name']} {dollars(t['total_cents'])} from {route.start} to "
        f"{route.end}: {t['payments']} payments, with {t['reversed']} reversed payment(s) "
        "left out."
    )
    return Reply(text, "provider_total")


# --- The checks ---------------------------------------------------------------------------


def reply_reasons(any_of: list[list[str]], reply: str) -> list[str]:
    """Each group lists ways to say one fact; the reply must say each fact one way."""
    text = " ".join(reply.lower().split())
    return [
        f"reply never says any of {group}"
        for group in any_of
        if not any(" ".join(g.lower().split()) in text for g in group)
    ]


# --- The runner ---------------------------------------------------------------------------

Pattern = Callable[[Office, str], Reply]


class PatternTracer(Tracer):
    """The harness's tracer, with the model's name on each model call."""

    def on_llm_end(self, response, *, run_id, **kwargs: Any) -> None:
        super().on_llm_end(response, run_id=run_id, **kwargs)
        message = getattr(response.generations[0][0], "message", None)
        meta = message.response_metadata if message is not None else {}
        self.events[-1]["model"] = meta.get("model_name", "")


def by_model(tracer: Tracer) -> dict[str, dict[str, float]]:
    """Model calls and cost of one run, split into the small and the large model."""
    out = {name: {"calls": 0, "cost": 0.0} for name in ("small", "large")}
    for e in tracer.events:
        if e["event"] == "model":
            name = "large" if e.get("model", "").startswith(MODEL_ID) else "small"
            out[name]["calls"] += 1
            out[name]["cost"] = round(out[name]["cost"] + e["cost"], 6)
    return out


def cases_for(label: str, only: list[str] | None = None):
    """The requests a pattern runs on: its own part's, or (the loop) all of them."""
    part = REQUESTS_OF.get(label, label)
    return [
        c
        for c in load_cases(REQUESTS)
        if (part is None or c.extra.get("part") == part) and (not only or c.id in only)
    ]


def run_pattern(
    pattern: Pattern,
    label: str,
    mode: Mode,
    *,
    runs: int = RUNS,
    only: list[str] | None = None,
    recording: Recording | None = None,
    reuse_recorded: bool = False,
    trace: bool = True,
) -> dict[str, Any]:
    """Run each of the pattern's requests `runs` times, grade each run, and return the results.
    In record mode with no recording given, save the replies and write results/<label>.json."""
    rec = recording or Recording(RECORDING, MODEL_ID)
    rows: list[dict[str, Any]] = []
    for case in cases_for(label, only):
        for run in range(runs):
            store = Store()
            small, large = make_models(mode, rec, run, Budget(), reuse_recorded)
            office = Office(small, large, store, make_tools(store))
            tracer = PatternTracer(TRACES / label / f"{case.id}-{run}.jsonl" if trace else None)
            taken: dict[str, str] = {}

            def answer(inputs: dict, office: Office = office, taken: dict = taken) -> dict:
                reply = pattern(office, inputs["messages"][-1].text)
                taken["path"] = reply.path
                return {"messages": [*inputs["messages"], AIMessage(reply.text)]}

            result = run_case(RunnableLambda(answer), case, run, tracer)
            stop_on(result)
            result.reasons += reply_reasons(case.extra.get("any_of", []), result.reply)
            result.passed = not result.reasons
            result.latency_s = round(result.latency_s + office.search_seconds, 3)
            rows.append(
                {
                    **asdict(result),
                    "path": taken.get("path", "error"),
                    "search_seconds": round(office.search_seconds, 3),
                    "by_model": by_model(tracer),
                }
            )
    if mode == "record" and recording is None:
        rec.save()
    out = results_of(label, mode, rows)
    if mode == "record" and recording is None:
        write_results(out)
    return out


def stop_on(result: RunResult) -> None:
    """Stop the whole run on a stub that is not written yet or a request with no recording;
    mark a run the ceiling stopped."""
    error = result.error or ""
    if "NotImplementedError" in error:
        raise SystemExit("Not written yet: " + error.split(": ", 1)[1])
    if "NoRecording" in error:
        raise SystemExit(error.split(": ", 1)[1])
    if "CeilingReached" in error:
        result.error = f"STOPPED BY THE CEILING of {CEILING} model calls"
        result.reasons[0] = result.error


def results_of(label: str, mode: Mode, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The results file's content: settings, the summary, and every run."""
    results = [
        RunResult(**{k: v for k, v in r.items() if k in RunResult.__dataclass_fields__})
        for r in rows
    ]
    return {
        "label": label,
        "models": {"large": MODEL_ID, "small": SMALL_MODEL_ID},
        "reasoning": REASONING,
        "mode": mode,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "summary": asdict(summarize(results)),
        "runs": rows,
    }


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        )
        return out.stdout.strip()
    except OSError:
        return ""


def write_results(out: dict[str, Any]) -> Path:
    """Write results/<label>.json."""
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{out['label']}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def recorded(label: str) -> dict[str, Any] | None:
    """The recorded results file results/<label>.json, or None if there is none."""
    path = RESULTS / f"{label}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# --- What the command line prints ---------------------------------------------------------


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def stats(runs: list[dict[str, Any]]) -> dict[str, float]:
    """Pass rate and the mean LLM calls, tokens, cost, and seconds per run."""
    return {
        "runs": len(runs),
        "passed": sum(r["passed"] for r in runs),
        "calls": mean([r["model_calls"] for r in runs]),
        "tokens": mean([r["input_tokens"] + r["output_tokens"] for r in runs]),
        "cost": mean([r["cost"] for r in runs]),
        "seconds": mean([r["latency_s"] for r in runs]),
    }


def request_table(out: dict[str, Any]) -> list[str]:
    """One line per request: its path on each run, passes, and the mean of a run."""
    lines = [
        f"{'request':<8} {'path on each run':<46} {'passed':<7} {'LLM calls':>9} "
        f"{'tokens':>7} {'cost $':>9} {'seconds':>7}"
    ]
    per: dict[str, list[dict]] = {}
    for r in out["runs"]:
        per.setdefault(r["case_id"], []).append(r)
    for case_id, rs in per.items():
        s = stats(rs)
        paths = ", ".join(r["path"] for r in rs)
        lines.append(
            f"{case_id:<8} {paths:<46} {s['passed']} of {s['runs']:<2} {s['calls']:>9.1f} "
            f"{s['tokens']:>7.0f} {s['cost']:>9.5f} {s['seconds']:>7.2f}"
        )
    return lines


def same_requests(baseline: dict[str, Any], out: dict[str, Any]) -> list[dict[str, Any]]:
    """The baseline's runs on the requests `out` ran."""
    ids = {r["case_id"] for r in out["runs"]}
    return [r for r in baseline["runs"] if r["case_id"] in ids]


def summary_row(name: str, who: str, runs: list[dict[str, Any]]) -> str:
    s = stats(runs)
    rate = f"{s['passed']} of {s['runs']}"
    return (
        f"{name:<22} {who:<26} {rate:>9} {s['calls']:>9.1f} {s['tokens']:>7.0f} "
        f"{s['cost']:>9.5f} {s['seconds']:>7.2f}"
    )


SUMMARY_HEAD = (
    f"{'':<22} {'who picks the path':<26} {'pass rate':>9} {'LLM calls':>9} {'tokens':>7} "
    f"{'cost $':>9} {'seconds':>7}"
)


def comparison(out: dict[str, Any]) -> list[str]:
    """This run against the recorded agent loop on the same requests (mean per request)."""
    lines = [SUMMARY_HEAD]
    baseline = recorded("loop")
    if baseline and out["label"] != "loop":
        lines.append(
            summary_row("agent loop (recorded)", WHO_PICKS["loop"], same_requests(baseline, out))
        )
    lines.append(summary_row(f"this run: {out['label']}", WHO_PICKS[out["label"]], out["runs"]))
    return lines


def search_lines(out: dict[str, Any]) -> list[str]:
    """Part 3: how long the searches took, against running them one after another."""
    one_by_one = sum(SEARCH_SECONDS.values())
    took = mean([r["search_seconds"] for r in out["runs"]])
    return [
        f"Searches: {took:.2f} s a request. One after another they take {one_by_one:.2f} s; "
        f"in parallel, about {max(SEARCH_SECONDS.values()):.2f} s (the slowest search)."
    ]


def cascade_stats(out: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    """Stretch: the escalation rate, the cost formula, and the measured cost."""
    loop_cost = {(r["case_id"], r["run"]): r["cost"] for r in baseline["runs"]}
    runs = [r for r in out["runs"] if (r["case_id"], r["run"]) in loop_cost]
    escalated = [r for r in runs if r["path"] == "large"]
    p = len(escalated) / len(runs) if runs else 0.0
    cost_small = mean([r["by_model"]["small"]["cost"] for r in runs])
    cost_large = mean([loop_cost[(r["case_id"], r["run"])] for r in runs])
    return {
        "runs": len(runs),
        "escalated": len(escalated),
        "p_escalate": round(p, 4),
        "cost_small": round(cost_small, 6),
        "cost_large": round(cost_large, 6),
        "formula": round(cost_small + p * cost_large, 6),
        "measured": round(mean([r["cost"] for r in runs]), 6),
        "passed_wrong": sorted(
            {r["case_id"] for r in runs if r["path"] == "small" and not r["passed"]}
        ),
    }


def cascade_lines(out: dict[str, Any]) -> list[str]:
    baseline = recorded("loop")
    if not baseline:
        return []
    c = cascade_stats(out, baseline)
    return [
        f"Cascade: {c['escalated']} of {c['runs']} runs escalated: p_escalate = {c['p_escalate']:.2f}",
        f"  cost_small = ${c['cost_small']:.5f} a run, cost_large = ${c['cost_large']:.5f} "
        "(the recorded agent loop, same requests)",
        f"  formula: cost_small + p_escalate * cost_large = ${c['formula']:.5f}; measured "
        f"${c['measured']:.5f}",
        f"  answered by the small model and still wrong: {c['passed_wrong'] or 'none'}",
    ]


COUNT = re.compile(r"\b(\d+) of (\d+)\b")  # "3 of 3": passes out of runs


def paint_row(line: str) -> str:
    """One table row with its "3 of 3" count in its band's colour."""
    return COUNT.sub(lambda m: paint(m.group(0), band_tone(int(m[1]), int(m[2]))), line, count=1)


def print_table(lines: list[str]) -> None:
    """Print a table: the header in bold, the scores in their band's colour."""
    for i, line in enumerate(lines):
        print(paint(line, "head") if i == 0 else paint_row(line))


def print_report(out: dict[str, Any]) -> None:
    print_table(request_table(out))
    fails = [
        f"  {r['case_id']} run {r['run']} ({r['path']}): {'; '.join(r['reasons'])}"
        for r in out["runs"]
        if not r["passed"]
    ]
    if fails:
        print()
        print(paint("Failed runs:", "fail"))
        for line in fails:
            print(paint(line, "fail"))
    print()
    print(paint("Mean per request:", "head"))
    print_table(comparison(out))
    if out["label"] == "fan_out":
        print()
        for line in search_lines(out):
            print(line)
    if out["label"] == "cascade":
        print()
        for i, line in enumerate(cascade_lines(out)):
            if i == 0:
                print(paint(line, "head"))
            elif "still wrong" in line:
                print(paint(line, "ok" if line.endswith("none") else "fail"))
            else:
                print(line)


def print_compare(outs: dict[str, dict[str, Any]]) -> None:
    """Step 4: one row per pattern, each above the recorded agent loop on the same requests."""
    baseline = recorded("loop")
    lines = [SUMMARY_HEAD]
    for label, out in outs.items():
        lines.append(summary_row(label, WHO_PICKS[label], out["runs"]))
        if baseline:
            lines.append(
                summary_row("  agent loop, same", WHO_PICKS["loop"], same_requests(baseline, out))
            )
    print_table(lines)


def exit_with(exc: SystemExit) -> NoReturn:
    """Exit as `exc` says; a message that starts "Not written yet" gets that start in amber."""
    message = exc.code
    if isinstance(message, str) and message.startswith("Not written yet"):
        sys.stdout.flush()
        todo = paint("Not written yet", "todo", sys.stderr)
        print(todo + message[len("Not written yet") :], file=sys.stderr)
        raise SystemExit(1) from None
    raise exc


def run_cli(patterns: dict[str, Pattern]) -> None:
    """Command line for starter.py: run one pattern on its requests, or compare them all."""
    parser = argparse.ArgumentParser(description=f"{COMPANY}: flow patterns, measured.")
    parser.add_argument("--part", choices=list(patterns), default="loop", help="which pattern")
    parser.add_argument("--compare", action="store_true", help="step 4: every core pattern")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument("--runs", type=int, default=RUNS, help="runs per request")
    parser.add_argument("--only", nargs="*", help="request ids to run, e.g. f3 r4")
    parser.add_argument("--record", action="store_true", help="maintainers: save this live run")
    args = parser.parse_args()
    mode: Mode = "offline" if args.offline else "record" if args.record else "live"
    try:
        if args.compare:
            print(paint(f"Every core pattern, {args.runs} runs per request, {mode}", "head"))
            print()
            outs = {
                label: run_pattern(patterns[label], label, mode, runs=args.runs, only=args.only)
                for label in PARTS
            }
            print_compare(outs)
            return
        print(paint(f"Pattern: {args.part}, {args.runs} runs per request, {mode}", "head"))
        print()
        out = run_pattern(patterns[args.part], args.part, mode, runs=args.runs, only=args.only)
    except NoRecording as e:
        exit_with(SystemExit(str(e)))
    except SystemExit as e:
        exit_with(e)
    print_report(out)
