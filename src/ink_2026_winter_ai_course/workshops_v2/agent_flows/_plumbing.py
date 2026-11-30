"""Plumbing for starter.py and extended.py: the two models (live, or replayed from a recording),
the tools, the support requests and their checks, the 25-call ceiling, the measurement harness,
and the command line. You don't need to edit this file. The prompts and schemas the models read
are in prompts.py.

A recording holds the models' replies from live runs, keyed on the exact request. Offline, the
same request gets the same reply back, so your own flow runs for real and makes no network
call. A request that was never recorded (you changed a prompt, a schema, or a tool) stops with
a message: run it live to try your own change.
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
from langchain_core.messages import HumanMessage
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_core.utils.json_schema import dereference_refs
from pydantic import Field

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.agent_flows.lab_tools import make_tools
from ink_2026_winter_ai_course.workshops_v2.agent_flows.telecom import COMPANY, HERE, Store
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
SMALL_MODEL_ID = "anthropic/claude-haiku-5.5"  # the small model: routers, cascades, executors
REASONING = {MODEL_ID: "low", SMALL_MODEL_ID: "none"}
MAX_TOKENS = 2000  # the most tokens one reply may use, reasoning included
RUNS = 3  # each request runs 3 times: live replies vary, so one run proves little
REQUESTS = HERE / "data" / "requests.jsonl"
RECORDINGS = HERE / "recordings"
RECORDING = RECORDINGS / "support.json"
RESULTS = HERE / "results"
TRACES = HERE / "traces"  # one JSON Lines file per run, written as it goes (git-ignored)
Mode = Literal["live", "record", "offline"]


# --- The models ---------------------------------------------------------------------------


@dataclass
class Budget:
    """Model calls one run has asked for, across both models."""

    calls: int = 0


class FlowModel(LabModel):
    """The lab's model: replays offline, calls OpenRouter live, and shares one 25-call ceiling
    with the run's other model. `with_structured_output(..., method="json_schema")` sends the
    schema as a JSON-schema response format. It keeps its own version of the harness's because
    its schema (from `model_json_schema()`, with field titles) is what the recordings were keyed
    on; the harness's matches ChatOpenRouter's and has no field titles."""

    budget: Budget = Field(default_factory=Budget)
    model_id: str = ""

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any):
        self.budget.calls += 1
        if self.budget.calls > self.ceiling:
            raise CeilingReached(
                f"model call {self.budget.calls} is over the ceiling of {self.ceiling}"
            )
        self.calls = 0  # the shared budget is the ceiling; LabModel's own count never trips
        return super()._generate(messages, stop, run_manager, **kwargs)

    def with_structured_output(  # type: ignore[override]
        self,
        schema,
        *,
        method: Literal["function_calling", "json_schema"] = "json_schema",
        **kwargs: Any,
    ) -> Runnable[Any, Any]:
        if method != "json_schema":
            return super().with_structured_output(schema, method=method, **kwargs)
        if kwargs:
            raise ValueError(f"FlowModel's json_schema output takes no other arguments: {kwargs}")
        json_schema = dereference_refs(schema.model_json_schema())
        json_schema.pop("$defs", None)
        response_format = {
            "type": "json_schema",
            "json_schema": {"name": json_schema.get("title", ""), "schema": json_schema},
        }
        return self.bind(response_format=response_format) | PydanticOutputParser(
            pydantic_object=schema
        )


def live_model(model_id: str) -> BaseChatModel:
    """Return ChatOpenRouter for one of the two model ids."""
    effort = REASONING[model_id]
    return get_chat_model(model_id, reasoning={"effort": effort}, max_tokens=MAX_TOKENS)


def make_models(
    mode: Mode, recording: Recording, run: int, budget: Budget, reuse_recorded: bool = False
) -> tuple[FlowModel, FlowModel]:
    """Return (small, large) for one run: both replay offline and call OpenRouter otherwise."""
    models = []
    for model_id in (SMALL_MODEL_ID, MODEL_ID):
        model = FlowModel(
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
            model_id=model_id,
            reuse_recorded=reuse_recorded,
        )
        models.append(model)
    return models[0], models[1]


# --- The checks ---------------------------------------------------------------------------


def store_reasons(expect: dict[str, Any], store: Store) -> list[str]:
    """Check what the run changed in its own store. Code paths, plans run by code, and nested
    agents act without a tool call in the message list, so the checks read the store."""
    reasons = []
    writes = set(store.writes)
    for charge_id in expect.get("refunded", []):
        if f"refund {charge_id}" not in writes:
            reasons.append(f"{charge_id} was not refunded")
    for charge_id in expect.get("not_refunded", []):
        if f"refund {charge_id}" in writes:
            reasons.append(f"{charge_id} was refunded and should not be")
    for outage_id in expect.get("credited", []):
        if f"credit {outage_id}" not in writes:
            reasons.append(f"no credit for {outage_id}")
    if expect.get("no_credit") and any(w.startswith("credit") for w in writes):
        reasons.append("a credit was applied that is not due")
    if (plan := expect.get("plan")) and f"plan {plan}" not in writes:
        reasons.append(f"no change to plan {plan}")
    if expect.get("read_only") and writes:
        reasons.append(f"changed the account: {sorted(writes)}")
    return reasons


def reply_reasons(any_of: list[list[str]], reply: str) -> list[str]:
    """Each group lists ways to say one fact; the reply must say each fact one way."""
    text = " ".join(reply.lower().split())
    return [
        f"reply never says any of {group}"
        for group in any_of
        if not any(" ".join(g.lower().split()) in text for g in group)
    ]


# --- The runner ---------------------------------------------------------------------------

Build = Callable[[FlowModel, FlowModel, list[BaseTool], Store], Any]


class Captured:
    """Wraps a flow so the runner can read its final state (the route it took)."""

    def __init__(self, flow: Any) -> None:
        self.flow = flow
        self.state: dict[str, Any] = {}

    def invoke(self, value: dict[str, Any], config: Any = None) -> dict[str, Any]:
        self.state = self.flow.invoke(value, config=config)
        return self.state


@dataclass
class FlowRun:
    """One request, run once: the harness's result plus the branch it took."""

    result: RunResult
    difficulty: str
    branch: str
    extra: dict[str, Any] = field(default_factory=dict)


def branch_of(state: dict[str, Any]) -> str:
    """Name the path a run took: a cascade tier, a code path (the route's intent, with no model
    reply in the messages), or 'loop'."""
    if tier := state.get("tier"):
        return str(tier)
    answered_by_model = any(m.type == "ai" and m.usage_metadata for m in state.get("messages", []))
    route = state.get("route")
    if route is not None and not answered_by_model:
        return str(getattr(route, "intent", "code"))
    return "loop"


def run_flow(
    build: Build,
    label: str,
    mode: Mode,
    *,
    runs: int = RUNS,
    only: list[str] | None = None,
    recording: Recording | None = None,
    reuse_recorded: bool = False,
    trace: bool = True,
) -> dict[str, Any]:
    """Run every request `runs` times through the flow `build` makes, grade each run, and
    return the results. In record mode with no recording given, save the replies and write
    results/<label>.json."""
    rec = recording or Recording(RECORDING, MODEL_ID)
    cases = [c for c in load_cases(REQUESTS) if not only or c.id in only]
    rows: list[FlowRun] = []
    for case in cases:
        for run in range(runs):
            store = Store()
            budget = Budget()
            small, large = make_models(mode, rec, run, budget, reuse_recorded)
            tracer = FlowTracer(TRACES / label / f"{case.id}-{run}.jsonl" if trace else None)
            captured = Captured(None)
            try:
                captured.flow = build(small, large, make_tools(store), store)
                result = run_case(captured, case, run, tracer)
            except NotImplementedError as e:
                raise SystemExit(f"Not written yet: {e}") from None
            if result.error and "NoRecording" in result.error:
                raise SystemExit(result.error.split(": ", 1)[1])
            if result.error and "NotImplementedError" in result.error:
                raise SystemExit("Not written yet: " + result.error.split(": ", 1)[1])
            if result.error and "CeilingReached" in result.error:
                result.error = f"STOPPED BY THE CEILING of {CEILING} model calls"
                result.reasons[0] = result.error
            extra_reasons = store_reasons(case.extra.get("expect", {}), store)
            extra_reasons += reply_reasons(case.extra.get("any_of", []), result.reply)
            result.reasons += extra_reasons
            result.passed = not result.reasons
            rows.append(
                FlowRun(
                    result=result,
                    difficulty=case.extra.get("difficulty", ""),
                    branch=branch_of(captured.state),
                    extra={
                        "loop_steps": loop_steps(captured.state),
                        "parent_context": parent_context(captured.state),
                        "replans": captured.state.get("replans"),
                        "problems": captured.state.get("problems"),
                        "by_model": by_model(tracer),
                    },
                )
            )
    if mode == "record" and recording is None:
        rec.save()
    out = results_of(label, mode, rows)
    if mode == "record" and recording is None:
        write_results(out)
    return out


class FlowTracer(Tracer):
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


def parent_context(state: dict[str, Any]) -> int:
    """Input tokens of the flow's last model call in its own messages: the context the outer
    agent ended with (a nested agent's calls are not in it)."""
    calls = [m for m in state.get("messages", []) if m.type == "ai" and m.usage_metadata]
    return calls[-1].usage_metadata["input_tokens"] if calls else 0


def loop_steps(state: dict[str, Any]) -> int:
    """Model calls the large model's loop made: its AI messages with usage."""
    return sum(
        1
        for m in state.get("messages", [])
        if m.type == "ai"
        and m.usage_metadata
        and m.response_metadata.get("model_name", "").startswith(MODEL_ID)
    )


def by_difficulty(rows: list[FlowRun]) -> dict[str, dict[str, Any]]:
    out = {}
    for level in ("easy", "medium", "hard"):
        part = [r.result for r in rows if r.difficulty == level]
        if part:
            out[level] = asdict(summarize(part))
            out[level].pop("per_case")
            out[level].pop("decisions")
            out[level].pop("inconsistent")
    return out


def results_of(label: str, mode: Mode, rows: list[FlowRun]) -> dict[str, Any]:
    branches: dict[str, int] = {}
    for r in rows:
        branches[r.branch] = branches.get(r.branch, 0) + 1
    return {
        "label": label,
        "models": {"large": MODEL_ID, "small": SMALL_MODEL_ID},
        "reasoning": REASONING,
        "mode": mode,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "summary": asdict(summarize([r.result for r in rows])),
        "by_difficulty": by_difficulty(rows),
        "branches": branches,
        "runs": [
            {**asdict(r.result), "difficulty": r.difficulty, "branch": r.branch, **r.extra}
            for r in rows
        ],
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
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{out['label']}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def recorded(label: str) -> dict[str, Any] | None:
    """The recorded results file results/<label>.json, or None if there is none."""
    path = RESULTS / f"{label}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def recorded_or_fail(label: str) -> dict[str, Any]:
    """The recorded results file results/<label>.json; it must exist."""
    data = recorded(label)
    if data is None:
        raise SystemExit(f"No results/{label}.json: record it first with _record.py")
    return data


# --- What the command line prints ---------------------------------------------------------


def table(out: dict[str, Any]) -> list[str]:
    """One line per request: its branch on each run, passes, and the mean cost of a run."""
    lines = [
        f"{'request':<8} {'level':<7} {'branch on each run':<44} {'passed':<7} "
        f"{'calls':>5} {'tokens':>7} {'cost $':>9} {'seconds':>7}"
    ]
    per: dict[str, list[dict]] = {}
    for r in out["runs"]:
        per.setdefault(r["case_id"], []).append(r)
    for case_id, rs in per.items():
        n = len(rs)
        tokens = sum(r["input_tokens"] + r["output_tokens"] for r in rs) / n
        lines.append(
            f"{case_id:<8} {rs[0]['difficulty']:<7} {', '.join(r['branch'] for r in rs):<44} "
            f"{sum(r['passed'] for r in rs)} of {n:<2} "
            f"{sum(r['model_calls'] for r in rs) / n:>5.1f} {tokens:>7.0f} "
            f"{sum(r['cost'] for r in rs) / n:>9.5f} {sum(r['latency_s'] for r in rs) / n:>7.2f}"
        )
    return lines


def failures(out: dict[str, Any]) -> list[str]:
    lines = []
    for r in out["runs"]:
        if not r["passed"]:
            lines.append(
                f"  {r['case_id']} run {r['run']} ({r['branch']}): {'; '.join(r['reasons'])}"
            )
    return lines


def comparison(out: dict[str, Any], baseline: dict[str, Any] | None) -> list[str]:
    """Per difficulty: pass rate, mean model calls, tokens, cost, and seconds per request."""
    rows = [("this run", out)]
    if baseline and baseline["label"] != out["label"]:
        rows.insert(0, (f"recorded {baseline['label']}", baseline))
    lines = [
        f"{'':<20} {'level':<7} {'pass rate':>9} {'calls':>6} {'tokens':>7} {'cost $':>9} {'seconds':>7}"
    ]
    for level in ("easy", "medium", "hard", "all"):
        for name, data in rows:
            s = data["summary"] if level == "all" else data["by_difficulty"].get(level)
            if s:
                lines.append(
                    f"{name:<20} {level:<7} {s['pass_rate']:>9.0%} {s['model_calls']:>6.1f} "
                    f"{s['input_tokens'] + s['output_tokens']:>7.0f} {s['cost']:>9.5f} "
                    f"{s['latency_s']:>7.2f}"
                )
    return lines


def branch_lines(out: dict[str, Any]) -> list[str]:
    """One row per branch: the mean of the runs that took it. `loop` is the fallback."""
    lines = [
        f"{'branch':<20} {'runs':>5} {'pass rate':>9} {'calls':>6} {'tokens':>7} "
        f"{'cost $':>9} {'seconds':>7}"
    ]
    for branch in sorted({r["branch"] for r in out["runs"]}):
        rs = [r for r in out["runs"] if r["branch"] == branch]
        lines.append(
            f"{branch:<20} {len(rs):>5} {mean([r['passed'] for r in rs]):>9.0%} "
            f"{mean([r['model_calls'] for r in rs]):>6.1f} "
            f"{mean([r['input_tokens'] + r['output_tokens'] for r in rs]):>7.0f} "
            f"{mean([r['cost'] for r in rs]):>9.5f} {mean([r['latency_s'] for r in rs]):>7.2f}"
        )
    return lines


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def cascade_stats(out: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any] | None:
    """Part 3: the escalation rate, the slide 8 formula's cost, and the measured cost, over the
    runs that reached the cascade. cost_large is the recorded loop's cost on the same runs."""
    loop_cost = {(r["case_id"], r["run"]): r["cost"] for r in baseline["runs"]}
    # Only runs the recorded loop also has: a live run with more --runs has no pair to compare.
    reached = [
        r
        for r in out["runs"]
        if r["branch"] in ("small", "large") and (r["case_id"], r["run"]) in loop_cost
    ]
    if not reached:
        return None
    escalated = [r for r in reached if r["branch"] == "large"]
    p = len(escalated) / len(reached)
    cost_small = mean([r["by_model"]["small"]["cost"] for r in reached])
    cost_large = mean([loop_cost[(r["case_id"], r["run"])] for r in reached])
    return {
        "reached": len(reached),
        "escalated": len(escalated),
        "p_escalate": round(p, 4),
        "cost_small": round(cost_small, 6),
        "cost_large": round(cost_large, 6),
        "formula": round(cost_small + p * cost_large, 6),
        "measured": round(mean([r["cost"] for r in reached]), 6),
        "break_even": round(1 - cost_small / cost_large, 4) if cost_large else None,
        "passed_wrong": sorted(
            {r["case_id"] for r in reached if r["branch"] == "small" and not r["passed"]}
        ),
    }


def cascade_lines(out: dict[str, Any], baseline: dict[str, Any] | None) -> list[str]:
    """Part 3: the escalation rate, and the measured cost against the slide 8 formula."""
    c = cascade_stats(out, baseline) if baseline else None
    if not c:
        return []
    return [
        f"Cascade: {c['reached']} runs reached it, {c['escalated']} escalated: "
        f"p_escalate = {c['p_escalate']:.2f}",
        f"  cost_small = ${c['cost_small']:.5f} a run (router and small model), "
        f"cost_large = ${c['cost_large']:.5f} (the recorded loop, same requests)",
        f"  formula: cost_small + p_escalate * cost_large = ${c['formula']:.5f}; "
        f"measured: ${c['measured']:.5f}; the loop alone: ${c['cost_large']:.5f}",
        f"  the cascade saves money while p_escalate < 1 - cost_small / cost_large "
        f"= {c['break_even']:.2f}",
        f"  answered by the small model and failed the request's own check: {c['passed_wrong']}",
    ] + wrong_replies(out)


def wrong_replies(out: dict[str, Any]) -> list[str]:
    """The first such run of each request: why it failed, and the reply the customer got."""
    lines, seen = [], set()
    for r in out["runs"]:
        if r["branch"] == "small" and not r["passed"] and r["case_id"] not in seen:
            seen.add(r["case_id"])
            reply = " ".join(r["reply"].split())
            lines += [
                f"  {r['case_id']} run {r['run']}: {'; '.join(r['reasons'])}",
                f"    reply: {reply[:300]}{'...' if len(reply) > 300 else ''}",
            ]
    return lines


def chain_stats(data: dict[str, Any]) -> dict[str, dict[str, float]]:
    """Part 4: per level, the loop's mean steps, tool calls, and seconds."""
    out = {}
    for level in ("easy", "medium", "hard"):
        rs = [r for r in data["runs"] if r["difficulty"] == level]
        out[level] = {
            "loop_steps": round(mean([r["loop_steps"] for r in rs]), 3),
            "tool_calls": round(mean([len(r["tool_calls"]) for r in rs]), 3),
            "latency_s": round(mean([r["latency_s"] for r in rs]), 3),
        }
    return out


def chain_lines(out: dict[str, Any], baseline: dict[str, Any] | None) -> list[str]:
    """Part 4: the loop's steps and tool calls, with and without the chain."""
    if not baseline:
        return []
    lines = [f"{'':<20} {'level':<7} {'loop steps':>10} {'tool calls':>10} {'seconds':>7}"]
    stats = {"recorded loop": chain_stats(baseline), "this run": chain_stats(out)}
    for level in ("easy", "medium", "hard"):
        for name, st in stats.items():
            x = st[level]
            lines.append(
                f"{name:<20} {level:<7} {x['loop_steps']:>10.1f} {x['tool_calls']:>10.1f} "
                f"{x['latency_s']:>7.2f}"
            )
    return lines


COUNT = re.compile(r"\b(\d+) of (\d+)\b")  # "3 of 3": passes out of runs
PERCENT = re.compile(r"\b(\d+)%")  # "58%": a pass rate
WRONG_RUN = re.compile(r"^ +\w+ run \d+: ")  # "  h2 run 0: why it failed"


def paint_row(line: str) -> str:
    """One table row with its "3 of 3" counts and pass rates in their band's colour."""
    line = COUNT.sub(lambda m: paint(m.group(0), band_tone(int(m[1]), int(m[2]))), line, count=1)
    return PERCENT.sub(lambda m: paint(m.group(0), band_tone(int(m[1]), 100)), line, count=1)


def print_table(lines: list[str]) -> None:
    """Print a table: the header in bold, the scores in their band's colour. A line that starts
    with a newline is a note under the table and stays plain."""
    for i, line in enumerate(lines):
        if i == 0:
            print(paint(line, "head"))
        else:
            print(line if line.startswith("\n") else paint_row(line))


def print_failed_runs(fails: list[str]) -> None:
    """Print the failed runs, in red."""
    print(paint("Failed runs:", "fail"))
    for line in fails:
        print(paint(line, "fail"))


def print_cascade(lines: list[str]) -> None:
    """Print the cascade block: its title in bold, the wrong answers in red (green if none)."""
    for line in lines:
        if line.startswith("Cascade:"):
            print(paint(line, "head"))
        elif line.startswith("  answered by the small model"):
            print(paint(line, "ok" if line.endswith("[]") else "fail"))
        elif WRONG_RUN.match(line):
            print(paint(line, "fail"))
        else:
            print(line)


def print_report(out: dict[str, Any], baseline_label: str = "loop") -> None:
    print_table(table(out))
    if fails := failures(out):
        print()
        print_failed_runs(fails)
    print()
    print_table(comparison(out, recorded(baseline_label)))
    print(paint("\nBy branch (the mean of the runs that took it):", "head"))
    print_table(branch_lines(out))
    baseline = recorded(baseline_label)
    cascade = cascade_lines(out, baseline) if "cascade" in out["label"] else []
    chain = chain_lines(out, baseline) if "chain" in out["label"] else []
    if cascade or chain:
        print()
    print_cascade(cascade)
    print_table(chain)


def exit_with(exc: SystemExit) -> NoReturn:
    """Exit as `exc` says; a message that starts "Not written yet" gets that start in amber."""
    message = exc.code
    if isinstance(message, str) and message.startswith("Not written yet"):
        sys.stdout.flush()  # what was printed comes before the message, as with a plain exit
        todo = paint("Not written yet", "todo", sys.stderr)
        print(todo + message[len("Not written yet") :], file=sys.stderr)
        raise SystemExit(1) from None
    raise exc


def print_routes(classify: Callable[[FlowModel, str], Any], mode: Mode, runs: int, only) -> None:
    """Run only the router on every request and print what it picked, run by run."""
    rec = Recording(RECORDING, MODEL_ID)
    print(paint(f"{'request':<8} {'level':<7} {'request text':<60} route on each run", "head"))
    for case in load_cases(REQUESTS):
        if only and case.id not in only:
            continue
        picks = []
        for run in range(runs):
            small, _ = make_models(mode, rec, run, Budget())
            route = classify(small, str(case.input))
            picks.append(f"{route.intent} {route.account_id}")
        level = case.extra.get("difficulty", "")
        print(f"{case.id:<8} {level:<7} {case.input[:58]:<60} {', '.join(picks)}")


def run_cli(flows: dict[str, Build], default: str, classify: Callable | None = None) -> None:
    """Command line for starter.py and the solutions: pick a flow and run every request."""
    parser = argparse.ArgumentParser(description=f"{COMPANY} support flows, measured.")
    parser.add_argument("--flow", choices=sorted(flows), default=default, help="which flow to run")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument("--runs", type=int, default=RUNS, help="runs per request")
    parser.add_argument("--only", nargs="*", help="request ids to run, e.g. m2 h1")
    parser.add_argument("--routes", action="store_true", help="Part 2: run only the router")
    parser.add_argument("--record", action="store_true", help="maintainers: save this live run")
    args = parser.parse_args()
    mode: Mode = "offline" if args.offline else "record" if args.record else "live"
    try:
        if args.routes and classify is not None:
            print(paint(f"Router only, {args.runs} runs per request, {mode}", "head"), end="\n\n")
            try:
                print_routes(classify, mode, args.runs, args.only)
            except NotImplementedError as e:
                raise SystemExit(f"Not written yet: {e}") from None
            return
        print(paint(f"Flow: {args.flow}, {args.runs} runs per request, {mode}", "head"), end="\n\n")
        out = run_flow(flows[args.flow], args.flow, mode, runs=args.runs, only=args.only)
    except NoRecording as e:
        raise SystemExit(str(e)) from None
    except SystemExit as e:
        exit_with(e)
    print_report(out)


# --- Parts 5 and 6: extended.py -----------------------------------------------------------

HARD = ["h1", "h2", "h3", "h4"]
CONVERSATIONS = HERE / "data" / "conversations.jsonl"


def extended_lines(out: dict[str, Any], baseline: dict[str, Any] | None) -> list[str]:
    """Per hard request: total tokens, the outer agent's last context, model calls, and cost,
    for the recorded loop and this flow."""
    rows = [("this run", out)]
    if baseline:
        rows.insert(0, ("recorded loop", baseline))
    lines = [
        f"{'':<15} {'request':<8} {'passed':<7} {'calls':>5} {'tokens':>7} "
        f"{'last context':>12} {'cost $':>9} {'seconds':>7}"
    ]
    for case_id in sorted({r["case_id"] for r in out["runs"]}):
        for name, data in rows:
            rs = [r for r in data["runs"] if r["case_id"] == case_id]
            if not rs:
                continue
            lines.append(
                f"{name:<15} {case_id:<8} {sum(r['passed'] for r in rs)} of {len(rs):<2} "
                f"{mean([r['model_calls'] for r in rs]):>5.1f} "
                f"{mean([r['input_tokens'] + r['output_tokens'] for r in rs]):>7.0f} "
                f"{mean([r.get('parent_context', 0) for r in rs]):>12.0f} "
                f"{mean([r['cost'] for r in rs]):>9.5f} {mean([r['latency_s'] for r in rs]):>7.2f}"
            )
    replanned = [f"{r['case_id']} run {r['run']}" for r in out["runs"] if r.get("replans")]
    if any(r.get("replans") is not None for r in out["runs"]):
        lines.append(f"\nRuns where the plan went stale and the planner ran again: {replanned}")
    stopped = [
        f"{r['case_id']} run {r['run']}: {r['problems']}" for r in out["runs"] if r.get("problems")
    ]
    if any(r.get("problems") is not None for r in out["runs"]):
        lines.append(f"\nCase files the validation stopped: {stopped or 'none'}")
    return lines


def run_chat(
    build: Callable[..., Any],
    label: str,
    mode: Mode,
    *,
    runs: int = RUNS,
    recording: Recording | None = None,
    reuse_recorded: bool = False,
) -> dict[str, Any]:
    """Part 6B: run each conversation turn by turn on one thread (a checkpointer keeps the
    state between turns), and measure every turn. In record mode with no recording given,
    save the replies and write results/chat-<label>.json."""
    from langgraph.checkpoint.memory import InMemorySaver

    rec = recording or Recording(RECORDING, MODEL_ID)
    out_runs = []
    for convo in (
        json.loads(line)
        for line in CONVERSATIONS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ):
        for run in range(runs):
            store = Store()
            small, large = make_models(mode, rec, run, Budget(), reuse_recorded)
            tracer = FlowTracer(None)
            agent = build(small, large, make_tools(store), store, checkpointer=InMemorySaver())
            config = {"configurable": {"thread_id": f"{convo['id']}-{run}"}, "callbacks": [tracer]}
            turns = []
            for text in convo["turns"]:
                start = len(tracer.events)
                state = agent.invoke({"messages": [HumanMessage(text)]}, config=config)
                events = tracer.events[start:]
                calls = [e for e in events if e["event"] == "model"]
                turns.append(
                    {
                        "turn": text,
                        "model_calls": len(calls),
                        "tokens": sum(e["input_tokens"] + e["output_tokens"] for e in calls),
                        "cost": round(sum(e["cost"] for e in calls), 6),
                        "latency_s": round(
                            sum(e.get("latency_s", 0) for e in calls)
                            + sum(e.get("seconds", 0) for e in events if e["event"] == "tool"),
                            3,
                        ),
                        "reply": state["messages"][-1].text,
                        "active": state.get("active", "general"),
                    }
                )
            reasons = store_reasons(convo.get("expect", {}), store)
            out_runs.append(
                {
                    "id": convo["id"],
                    "run": run,
                    "passed": not reasons,
                    "reasons": reasons,
                    "turns": turns,
                }
            )
    if mode == "record" and recording is None:
        rec.save()
    out = {
        "label": f"chat-{label}",
        "models": {"large": MODEL_ID, "small": SMALL_MODEL_ID},
        "mode": mode,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "runs": out_runs,
    }
    if mode == "record" and recording is None:
        write_results(out)
    return out


def chat_lines(results: dict[str, dict[str, Any]]) -> list[str]:
    """Part 6B: tokens, model calls, and seconds per turn, for each way of running the chat."""
    lines = [
        f"{'flow':<9} {'turn':<5} {'calls':>5} {'tokens':>7} {'cost $':>9} {'seconds':>7}  who answered"
    ]
    for name, out in results.items():
        n_turns = len(out["runs"][0]["turns"])
        for i in range(n_turns):
            ts = [r["turns"][i] for r in out["runs"]]
            who = sorted({t["active"] for t in ts})
            lines.append(
                f"{name:<9} {i + 1:<5} {mean([t['model_calls'] for t in ts]):>5.1f} "
                f"{mean([t['tokens'] for t in ts]):>7.0f} {mean([t['cost'] for t in ts]):>9.5f} "
                f"{mean([t['latency_s'] for t in ts]):>7.2f}  {', '.join(who)}"
            )
        passed = sum(r["passed"] for r in out["runs"])
        lines.append(f"{name:<9} {passed} of {len(out['runs'])} conversations passed the check")
    return lines


def run_extended_cli(flows: dict[str, Build], chats: dict[str, Callable[..., Any]]) -> None:
    """Command line for extended.py: one flow on the hard requests, or (--chat) the billing
    conversation through each way of running it."""
    parser = argparse.ArgumentParser(description=f"{COMPANY}: flows built from several loops.")
    parser.add_argument("--flow", choices=sorted(flows), default="nested", help="which flow to run")
    parser.add_argument("--chat", action="store_true", help="Part 6B: the three-turn billing chat")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument("--runs", type=int, default=RUNS, help="runs per request")
    parser.add_argument("--only", nargs="*", default=HARD, help="request ids (default: hard)")
    parser.add_argument("--record", action="store_true", help="maintainers: save this live run")
    args = parser.parse_args()
    mode: Mode = "offline" if args.offline else "record" if args.record else "live"
    try:
        if args.chat:
            print(paint(f"Billing chat, {args.runs} runs, {mode}", "head"), end="\n\n")
            results = {
                name: run_chat(build, name, mode, runs=args.runs) for name, build in chats.items()
            }
            print_table(chat_lines(results))
            return
        print(paint(f"Flow: {args.flow}, {args.runs} runs per request, {mode}", "head"), end="\n\n")
        out = run_flow(flows[args.flow], args.flow, mode, runs=args.runs, only=args.only)
    except NoRecording as e:
        raise SystemExit(str(e)) from None
    except NotImplementedError as e:
        exit_with(SystemExit(f"Not written yet: {e}"))
    except SystemExit as e:
        exit_with(e)
    if fails := failures(out):
        print_failed_runs(fails)
        print()
    print_table(extended_lines(out, recorded("loop")))
