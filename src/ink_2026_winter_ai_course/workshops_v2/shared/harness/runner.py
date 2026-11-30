"""Run a case set N times, grade every run, and write the results file.

    results = run_set(build_agent, cases, label="baseline", runs=3, mode="offline",
                      recording=lab / "recordings" / "baseline.json",
                      results=lab / "results" / "baseline.json")

`build_agent(model)` returns an agent (anything with `.invoke({"messages": [...]})`) built on
the model it is given; the runner gives it a recording model, so the agent works live,
recorded, or offline unchanged. Modes:
    live     call the model; nothing is saved
    record   call the model and save every reply (maintainers)
    offline  replay the saved replies: no key, no network
The results file, written in record mode, is what slides and lesson pages read numbers from.
Live and record modes stream each reply, so every run also has its time to first text.
"""

import json
import math
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage

from ink_2026_winter_ai_course.workshops_v2.shared.harness.cases import (
    Case,
    Outcome,
    decision,
    grade,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness.recorder import Recording, RecordingModel
from ink_2026_winter_ai_course.workshops_v2.shared.harness.trace import Tracer

Mode = Literal["live", "record", "offline"]
CEILING = 25  # the most model calls one run may make; a lab can pass a lower one


@dataclass
class RunResult:
    case_id: str
    run: int
    passed: bool
    reasons: list[str]
    reply: str
    tool_calls: list[dict[str, Any]]
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read: int = 0
    cache_write: int = 0
    reasoning: int = 0
    cost: float = 0.0
    latency_s: float = 0.0
    ttft_s: float | None = None  # seconds from the run's first request to its first text
    decision: str | None = None  # the reply's class, for a no_expected_answer case
    error: str | None = None
    trace: str | None = None


@dataclass
class Summary:
    runs: int
    passed: int
    pass_rate: float
    model_calls: float  # mean per run
    input_tokens: float
    output_tokens: float
    cache_read: float
    reasoning: float
    cost: float
    latency_s: float
    p95_latency_s: float
    ttft_s: float | None = None  # mean over the runs that have one; None if none do
    p95_ttft_s: float | None = None
    per_case: dict[str, str] = field(default_factory=dict)  # "2 of 3" per case
    decisions: dict[str, dict[str, int]] = field(default_factory=dict)  # case: {class: runs}
    inconsistent: list[str] = field(default_factory=list)  # cases whose runs disagree


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1)]


def time_to_first_text(events: list[dict[str, Any]]) -> float | None:
    """Seconds from the run's first request to its first text: the time of every model call and
    tool call before the first reply with text, plus that reply's own time to first text."""
    elapsed = 0.0
    for e in events:
        if e["event"] == "model":
            if e.get("ttft_s") is not None:
                return round(elapsed + e["ttft_s"], 3)
            elapsed += e.get("latency_s", 0.0)
        elif e["event"] == "tool":
            elapsed += e.get("seconds", 0.0)
    return None


def summarize(results: list[RunResult]) -> Summary:
    n = len(results) or 1

    def mean(name: str) -> float:
        return round(sum(getattr(r, name) for r in results) / n, 6)

    per_case: dict[str, list[bool]] = {}
    decisions: dict[str, dict[str, int]] = {}
    for r in results:
        per_case.setdefault(r.case_id, []).append(r.passed)
        if r.decision is not None:
            counts = decisions.setdefault(r.case_id, {})
            counts[r.decision] = counts.get(r.decision, 0) + 1
    ttfts = [r.ttft_s for r in results if r.ttft_s is not None]
    return Summary(
        runs=len(results),
        passed=sum(r.passed for r in results),
        pass_rate=round(sum(r.passed for r in results) / n, 4),
        model_calls=mean("model_calls"),
        input_tokens=mean("input_tokens"),
        output_tokens=mean("output_tokens"),
        cache_read=mean("cache_read"),
        reasoning=mean("reasoning"),
        cost=mean("cost"),
        latency_s=mean("latency_s"),
        p95_latency_s=_p95([r.latency_s for r in results]),
        ttft_s=round(sum(ttfts) / len(ttfts), 3) if ttfts else None,
        p95_ttft_s=_p95(ttfts) if ttfts else None,
        per_case={k: f"{sum(v)} of {len(v)}" for k, v in per_case.items()},
        decisions=decisions,
        inconsistent=[k for k, v in decisions.items() if len(v) > 1],
    )


def run_case(agent: Any, case: Case, run: int, tracer: Tracer) -> RunResult:
    """Run one case once and grade it. Every turn runs on the thread `<case id>/<run>`, so give
    each agent you build its own checkpointer: a shared one carries a thread into the next set."""
    messages: list[Any] = []
    result: dict[str, Any] = {}
    error = None
    # One thread per case and run, so an agent with a checkpointer runs; others ignore it.
    config = {"callbacks": [tracer], "configurable": {"thread_id": f"{case.id}/{run}"}}
    try:
        for turn in case.turns:
            messages.append(HumanMessage(turn))
            result = agent.invoke({"messages": messages}, config=config)
            messages = list(result["messages"])
    except Exception as e:  # a crash fails the run; the error is kept in the results
        error = f"{type(e).__name__}: {e}"
    replies = [m for m in messages if isinstance(m, AIMessage)]
    outcome = Outcome(
        reply=replies[-1].text if replies else "",
        tool_calls=[{"name": c["name"], "args": c["args"]} for m in replies for c in m.tool_calls],
        structured=result.get("structured_response"),
    )
    reasons = ([error] if error else []) + grade(case, outcome)
    calls = [e for e in tracer.events if e["event"] == "model"]
    totals = {
        k: sum(e[k] for e in calls)
        for k in (
            "input_tokens",
            "output_tokens",
            "cache_read",
            "cache_write",
            "reasoning",
            "cost",
            "latency_s",
        )
    }
    tool_seconds = sum(e.get("seconds", 0) for e in tracer.events if e["event"] == "tool")
    totals["latency_s"] = round(totals["latency_s"] + tool_seconds, 3)
    totals["cost"] = round(totals["cost"], 6)
    return RunResult(
        case_id=case.id,
        run=run,
        passed=not reasons,
        reasons=reasons,
        reply=outcome.reply,
        tool_calls=outcome.tool_calls,
        model_calls=len(calls),
        ttft_s=time_to_first_text(tracer.events),
        decision=None if error else decision(case, outcome),  # a crash is not a class
        error=error,
        trace=str(tracer.path) if tracer.path else None,
        **totals,
    )


def _git_sha() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def run_set(
    build_agent: Callable[[BaseChatModel], Any],
    cases: list[Case],
    *,
    label: str,
    recording: Path,
    mode: Mode = "offline",
    runs: int = 1,
    live_model: Callable[[], BaseChatModel] | None = None,
    model_name: str = "",
    results: Path | None = None,
    traces: Path | None = None,
) -> dict[str, Any]:
    """Run every case `runs` times and return the results.

    In record mode the results are also written to `results`: the shipped numbers always come
    from a recorded run, never from a replay or a live try.
    """
    if mode != "offline" and live_model is None:
        raise ValueError("live and record modes need live_model")
    store = Recording(recording, model=model_name)
    live = live_model() if mode != "offline" and live_model is not None else None
    rows: list[RunResult] = []
    for case in cases:
        for run in range(runs):
            model = RecordingModel(recording=store, live=live, run=run, stream_live=True)
            tracer = Tracer(traces / label / f"{case.id}-{run}.jsonl" if traces else None)
            rows.append(run_case(build_agent(model), case, run, tracer))
    if mode == "record":
        store.save()
    out = {
        "label": label,
        "model": store.model or model_name,
        "mode": mode,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "summary": asdict(summarize(rows)),
        "runs": [asdict(r) for r in rows],
    }
    if results and mode == "record":
        results.parent.mkdir(parents=True, exist_ok=True)
        results.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out
