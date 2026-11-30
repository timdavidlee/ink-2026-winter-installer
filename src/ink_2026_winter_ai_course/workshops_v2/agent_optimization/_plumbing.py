"""Plumbing for starter.py: the model (live, or replayed from a recording), the tools, the request
set, the measurement run, the 25-call ceiling, and the command line. You don't need to edit this
file.

The measurement: 10 fixed requests from data/requests.jsonl, each run 5 times, each run graded by
a simple check (for example "the reply contains $1,000"). It reports, per request and in all: pass
rate, cost, input and output tokens (cached and reasoning tokens apart), time to first text, and
p95 total latency. A recording holds the model's replies from one live run, keyed on the exact
request. Offline, the same request gets the same reply back, so your own code runs for real and
makes no network call. A request that was never recorded (you changed the prompt or a tool's
output in a way the lab did not record) stops that run with a message: run live to try it.
"""

import argparse
import json
import re
import subprocess
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ModelRequest, dynamic_prompt
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.outputs import LLMResult
from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.agent_optimization.claims import HERE, INSURER, Store
from ink_2026_winter_ai_course.workshops_v2.agent_optimization.lab_tools import (
    get_policy_tool,
    list_claims_tool,
    lookup_claim_tool,
    run_sql_tool,
)
from ink_2026_winter_ai_course.workshops_v2.shared.console import band_tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    LATENCY_KEY,
    TTFT_KEY,
    Case,
    LabModel,
    NoRecording,
    Recording,
    RunResult,
    Tracer,
    load_cases,
    run_case,
    summarize,
)

MODEL_ID = "anthropic/claude-haiku-5.5"
REASONING = "medium"
MAX_TOKENS = 2000  # the most tokens one reply may use, reasoning included
SESSION_ID = "steppe-mutual-claims-lab"  # keeps every request on one provider, so caches hit
RUNS = 5  # each request is run this many times: one passing run proves little
HANDBOOK = (HERE / "data" / "handbook.md").read_text(encoding="utf-8")
REQUESTS = HERE / "data" / "requests.jsonl"
RECORDINGS = HERE / "recordings"
RESULTS = HERE / "results"
RECORDING = RECORDINGS / "requests.json"
BUDGET = 40.0  # the contract's monthly budget in dollars, set from the measured runs
TTFT_TARGET_S = 3.0  # the contract's response-time target: p95 seconds to the first text
REQUESTS_PER_DAY = 2_000  # the contract's volume
DAYS_PER_MONTH = 30
Mode = Literal["live", "record", "offline"]


@dataclass(frozen=True)
class Request:
    """Who sent one request, and when. The system prompt's header is built from this."""

    id: str
    policyholder: str
    name: str
    received_at: str


RUN_GAP = timedelta(minutes=3)  # each run is a new request, arriving 3 minutes after the last


def request_of(case: Case, run: int = 0) -> Request:
    """The request behind one run of a case: its own ID and arrival time, as in production."""
    x = case.extra
    received = datetime.fromisoformat(x["received_at"].replace("Z", "+00:00")) + run * RUN_GAP
    return Request(
        f"{x['request_id']}-{run + 1}",
        x["policyholder"],
        x["name"],
        received.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


def lab_clock(request: Request, call: int) -> str:
    """The time at model call `call` (1, 2, ...) of one request: a stand-in for
    datetime.now() that gives the same answer on every replay. Each call is 6 seconds later."""
    start = datetime.fromisoformat(request.received_at.replace("Z", "+00:00"))
    return (start + timedelta(seconds=6 * (call - 1))).strftime("%Y-%m-%dT%H:%M:%SZ")


SystemPrompt = Callable[[Request, int], SystemMessage]
ListClaims = Callable[[Store, str], str]


@dataclass
class Agent:
    """The pieces of the claims agent that the lab changes: the system prompt, the body of
    list_claims, and (stretch) any tools added or swapped."""

    system_prompt: SystemPrompt
    list_claims: ListClaims
    extra_tools: Callable[[Store], list[BaseTool]] | None = None  # stretch: tools to add
    drop_tools: tuple[str, ...] = ()  # stretch: tool names to remove
    middleware: Callable[[], list[AgentMiddleware]] | None = None  # stretch: more middleware
    sql_row_limit: int | None = None  # Step 1c: run_sql returns at most this many rows
    reasoning: str = REASONING  # stretch Part 5: the reasoning effort for every model call
    rule: str = ""  # stretch Part 6: one more line for the system prompt, after your prompt
    checkpointer: Any = None  # stretch Part 6: needed to pause for approval and resume


def tools_for(agent: Agent, store: Store) -> list[BaseTool]:
    tools = [
        lookup_claim_tool(store),
        list_claims_tool(store, agent.list_claims),
        run_sql_tool(store, agent.sql_row_limit),
        get_policy_tool(),
    ]
    tools = [t for t in tools if t.name not in agent.drop_tools]
    if agent.extra_tools:
        tools += agent.extra_tools(store)
    return tools


def build(agent: Agent, model: BaseChatModel, request: Request, store: Store | None = None) -> Any:
    """Build the create_agent agent for one request. The system prompt is built again before
    every model call, from your system_prompt(request, call)."""

    @dynamic_prompt
    def prompt(model_request: ModelRequest) -> SystemMessage:  # type: ignore[override]
        call = 1 + sum(isinstance(m, AIMessage) for m in model_request.state["messages"])
        return with_rule(agent.system_prompt(request, call), agent.rule)

    middleware: list[AgentMiddleware] = [prompt]
    if agent.middleware:
        middleware += agent.middleware()
    return create_agent(
        model,
        tools_for(agent, store or Store()),
        middleware=middleware,
        checkpointer=agent.checkpointer,
    )


def with_rule(prompt: SystemMessage, rule: str) -> SystemMessage:
    """The system prompt with one more text block at the end (unchanged if there is no rule)."""
    if not rule:
        return prompt
    blocks = (
        [{"type": "text", "text": prompt.content}]
        if isinstance(prompt.content, str)
        else list(prompt.content)
    )
    return SystemMessage(content=[*blocks, {"type": "text", "text": rule}])


def live_model(reasoning: str = REASONING) -> BaseChatModel:
    """The live model: ChatOpenRouter(model=MODEL_ID), reasoning on, one sticky session."""
    return get_chat_model(
        MODEL_ID,
        reasoning={"effort": reasoning},
        max_tokens=MAX_TOKENS,
        session_id=SESSION_ID,
    )


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        )
        return out.stdout.strip()
    except OSError:
        return ""


@dataclass
class Measurement:
    label: str
    rows: list[RunResult]
    calls: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # "case/run": calls
    no_recording: list[str] = field(default_factory=list)
    reasoning: str = REASONING  # the reasoning effort every model call of the runs used

    @property
    def summary(self) -> dict[str, Any]:
        return asdict(summarize(self.rows))


def measure(
    agent: Agent,
    mode: Mode,
    *,
    label: str = "run",
    runs: int = RUNS,
    case_ids: list[str] | None = None,
    recording: Recording | None = None,
    reuse_recorded: bool = False,
    live: BaseChatModel | None = None,
    requests: Path = REQUESTS,
) -> Measurement:
    """Run every request `runs` times and grade each run. Every run is capped at CEILING model
    calls. In record mode the replies are added to `recording`; save it yourself."""
    cases = [c for c in load_cases(requests) if not case_ids or c.id in case_ids]
    store = recording or Recording(RECORDING, MODEL_ID)
    if mode != "offline" and (live is None or agent.reasoning != REASONING):
        live = live_model(agent.reasoning)
    m = Measurement(label, [], reasoning=agent.reasoning)
    for case in cases:
        for run in range(runs):
            model = LabModel(
                recording=store,
                live=None if mode == "offline" else live,
                run=run,
                stream_live=True,
                settings={"max_tokens": MAX_TOKENS, "reasoning": agent.reasoning},
                reuse_recorded=reuse_recorded,
                ceiling=CEILING * len(case.turns),  # the ceiling is per turn
            )
            tracer = Tracer()
            claims = Store()
            claims.run = run  # tools that call a model of their own record per run
            result = run_case(build(agent, model, request_of(case, run), claims), case, run, tracer)
            if result.error and "NoRecording" in result.error:
                m.no_recording.append(f"{case.id} run {run + 1}")
            m.rows.append(result)
            m.calls[f"{case.id}/{run}"] = [
                {k: e.get(k) for k in CALL_FIELDS} | {"tools": [c["name"] for c in e["tool_calls"]]}
                for e in tracer.events
                if e["event"] == "model"
            ]
    return m


CALL_FIELDS = ("input_tokens", "cache_read", "cache_write", "output_tokens", "reasoning", "cost")
# Haiku 5.5's prices in dollars per million tokens (shared/verified.md), for the uncached price.
PRICE_IN, PRICE_CACHE_READ, PRICE_CACHE_WRITE = 0.10, 0.01, 0.125


def without_cache(cost: float, cache_read: float, cache_write: float) -> float:
    """What the same calls would have cost with no cache: reads and writes at the input price."""
    return (
        cost
        + cache_read * (PRICE_IN - PRICE_CACHE_READ) / 1e6
        - cache_write * (PRICE_CACHE_WRITE - PRICE_IN) / 1e6
    )


def write_results(m: Measurement, mode: Mode) -> Path:
    """Write results/<label>.json: the summary, every run, and every model call. Slides and the
    lesson page read their numbers from these files."""
    s = m.summary
    out = {
        "label": m.label,
        "model": MODEL_ID,
        "mode": mode,
        "settings": {"max_tokens": MAX_TOKENS, "reasoning": m.reasoning, "runs": RUNS},
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "summary": s,
        "monthly": monthly(s["cost"]),
        "budget": BUDGET,
        "cached_share": round(s["cache_read"] / s["input_tokens"], 4) if s["input_tokens"] else 0,
        "cost_without_cache": round(without_cache(s["cost"], s["cache_read"], _mean_write(m)), 6),
        "runs": [asdict(r) for r in m.rows],
        "calls": m.calls,
    }
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{m.label}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _mean_write(m: Measurement) -> float:
    return sum(r.cache_write for r in m.rows) / len(m.rows) if m.rows else 0.0


def monthly(cost_per_request: float) -> float:
    """The projected monthly bill at the contract's volume."""
    return round(cost_per_request * REQUESTS_PER_DAY * DAYS_PER_MONTH, 2)


def summary_lines(m: Measurement) -> list[str]:
    """The measurement as the participant sees it."""
    if not m.rows:
        return ["No runs."]
    s = m.summary
    cached = s["cache_read"] / s["input_tokens"] if s["input_tokens"] else 0.0
    bill = monthly(s["cost"])
    lines = [f"{'request':<20} passed  cost/run  input  cached  output  latency"]
    by_case: dict[str, list[RunResult]] = {}
    for r in m.rows:
        by_case.setdefault(r.case_id, []).append(r)
    for case_id, rows in by_case.items():
        n = len(rows)
        lines.append(
            f"{case_id:<20} {sum(r.passed for r in rows)} of {n}  "
            f"${sum(r.cost for r in rows) / n:.5f} "
            f"{sum(r.input_tokens for r in rows) // n:>6,} "
            f"{sum(r.cache_read for r in rows) // n:>6,} "
            f"{sum(r.output_tokens for r in rows) // n:>6,} "
            f"{sum(r.latency_s for r in rows) / n:>6.1f} s"
        )
    over = "OVER BUDGET" if bill > BUDGET else "under budget"
    lines += [
        "",
        f"pass rate:            {s['passed']} of {s['runs']} runs ({s['pass_rate']:.0%})",
        f"cost per request:     ${s['cost']:.5f}"
        f"  (without the cache: ${without_cache(s['cost'], s['cache_read'], _mean_write(m)):.5f})",
        f"input tokens:         {s['input_tokens']:,.0f} per request, "
        f"{s['cache_read']:,.0f} read from the cache ({cached:.0%})",
        f"output tokens:        {s['output_tokens']:,.0f} per request "
        f"({s['reasoning']:,.0f} of them reasoning)",
        f"model calls:          {s['model_calls']:.1f} per request",
        f"time to first text:   p95 {s['p95_ttft_s'] or 0:.1f} s  (target {TTFT_TARGET_S:.0f} s)",
        f"total latency:        p95 {s['p95_latency_s']:.1f} s",
        f"monthly bill:         ${bill:,.2f} at {REQUESTS_PER_DAY:,} requests a day; "
        f"budget ${BUDGET:,.2f}: {over}",
    ]
    failed = [
        f"{r.case_id} run {r.run + 1}: {'; '.join(r.reasons)}" for r in m.rows if not r.passed
    ]
    if failed and not m.no_recording:
        lines += ["", "failed runs:"] + [f"  {f[:150]}" for f in failed]
    if m.no_recording:
        lines += [
            "",
            f"NO RECORDING for {len(m.no_recording)} runs ({', '.join(m.no_recording[:3])}, ...).",
            "Offline replays only the requests the lab recorded. Your system prompt or a tool's",
            "output is not the one the step asks for: compare your code with the step in LAB.md,",
            "or drop --offline to run your version live.",
        ]
    return lines


def call_lines(m: Measurement) -> list[str]:
    """Per model call of each request's first run: input tokens, cache reads and writes, output."""
    lines = [f"{'request':<20} call  input  cache read  cache write  output  tools"]
    for key, calls in m.calls.items():
        case_id, run = key.split("/")
        if run != "0":
            continue
        for n, c in enumerate(calls, 1):
            lines.append(
                f"{case_id if n == 1 else '':<20} {n:>4} {c['input_tokens']:>6,} "
                f"{c['cache_read']:>11,} {c['cache_write']:>12,} {c['output_tokens']:>7,}  "
                f"{', '.join(c['tools']) or '(answer)'}"
            )
    return lines


def agent_of(module: Any) -> Agent:
    """The agent a lab file (starter.py, a checkpoint, a solution) describes."""
    return Agent(
        module.system_prompt,
        module.list_claims,
        getattr(module, "extra_tools", None),
        tuple(getattr(module, "DROP_TOOLS", ())),
        sql_row_limit=getattr(module, "SQL_ROW_LIMIT", None),
    )


SUMMARY_ROW = re.compile(r"^(\S+ +)(\d+) of (\d+)(  \$.*)$")  # a request's row of the table
PASS_RATE = re.compile(r"\d+ of (\d+) runs \(\d+%\)")  # "44 of 50 runs (88%)"


def paint_summary_line(line: str, failing: bool) -> str:
    """One line of summary_lines in colour: scores by band, red for failures and the budget."""
    if failing or line.startswith("NO RECORDING"):
        return paint(line, "fail")
    if line.startswith("request "):
        return paint(line, "head")
    if m := SUMMARY_ROW.match(line):
        n, total = int(m[2]), int(m[3])
        return m[1] + paint(f"{n} of {total}", band_tone(n, total)) + m[4]
    if line.startswith("pass rate:"):
        return PASS_RATE.sub(
            lambda x: paint(x.group(0), band_tone(int(x.group(0).split()[0]), int(x[1]))), line
        )
    if line.startswith("monthly bill:"):
        line = line.replace("OVER BUDGET", paint("OVER BUDGET", "fail"))
        return line.replace("under budget", paint("under budget", "ok"))
    return line


def print_summary(lines: list[str]) -> None:
    """Print the measurement's lines (summary_lines, or its last few) in colour on a terminal."""
    failing = False
    for line in lines:
        failing = line.startswith("failed runs:") or (failing and line.startswith("  "))
        print(paint_summary_line(line, failing))


def print_titled(lines: list[str]) -> None:
    """Print lines whose first line is a title or a column header, in bold."""
    for i, line in enumerate(lines):
        print(paint(line, "head") if i == 0 else line)


def run_cli(module_name: str) -> None:
    """Command line for starter.py and the checkpoints: measure the agent the file describes."""
    import sys

    agent = agent_of(sys.modules[module_name])
    parser = argparse.ArgumentParser(description=f"Measure the {INSURER} claims agent.")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument("--case", action="append", help="run only this request (repeatable)")
    parser.add_argument("--runs", type=int, default=RUNS, help="runs per request")
    parser.add_argument("--calls", action="store_true", help="print every model call's tokens")
    parser.add_argument("--reasoning", default=REASONING, help="stretch Part 5: reasoning effort")
    parser.add_argument(
        "--breakdown", metavar="REQUEST", help="Part 1: where one request's tokens go"
    )
    args = parser.parse_args()
    agent.reasoning = args.reasoning
    if args.breakdown:
        print_titled(breakdown(agent, args.breakdown))
        return
    mode: Mode = "offline" if args.offline else "live"
    m = measure(agent, mode, runs=args.runs, case_ids=args.case)
    if args.calls:
        print_titled(call_lines(m))
        print()
    print_summary(summary_lines(m))


# --- Stretch Part 5: the wait the user feels -------------------------------------------------

STREAM_CASES = ["claim_status", "fleet_open", "burst_pipe"]


def status_line(call: Mapping[str, Any]) -> str:
    """A progress line for one tool call, in words the policyholder understands."""
    args = call.get("args") or {}
    name = call["name"]
    if name == "lookup_claim":
        return f"Looking up claim {args.get('claim_id', '')}..."
    if name in ("list_claims", "search_claims"):
        return "Going through your claims..."
    if name == "get_policy":
        return "Reading your policy wording..."
    if name == "payout_total":
        return "Adding up your payouts..."
    return "Checking our records..."


class ReplayClock(BaseCallbackHandler):
    """The time a run has taken so far. Live, the wall clock. Offline, the recorded time of each
    model call added up as the run replays, so the timeline is the recorded one."""

    def __init__(self, live: bool) -> None:
        self.live = live
        self.started = time.perf_counter()
        self.elapsed = 0.0
        self.last_ttft: float | None = None  # the latest reply's own time to first text
        self.last_latency = 0.0  # the latest reply's own time to its end

    def now(self) -> float:
        return time.perf_counter() - self.started if self.live else self.elapsed

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        meta = response.generations[0][0].message.response_metadata  # type: ignore[attr-defined]
        self.last_ttft = meta.get(TTFT_KEY)
        self.last_latency = meta.get(LATENCY_KEY, 0.0)
        self.elapsed += self.last_latency


class Screen:
    """What the policyholder sees: each line with the time it appeared."""

    def __init__(self, clock: ReplayClock) -> None:
        self.clock = clock
        self.lines: list[tuple[float, str]] = []

    def say(self, text: str) -> None:
        self.lines.append((self.clock.now(), text))
        print(f"  [{self.clock.now():5.1f} s] {text[:110]}")


def run_stream_cli(
    answer: Callable[[Any, str, Callable[[str], None]], None], base: Agent | None = None
) -> None:
    """Command line for streaming.py: answer three requests through your answer() and show
    when each line reached the screen, and when the answer was done. The agent is starter.py's
    unless `base` is given."""
    from ink_2026_winter_ai_course.workshops_v2.agent_optimization import starter

    parser = argparse.ArgumentParser(description="Show the policyholder what the agent is doing.")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    mode: Mode = "offline" if parser.parse_args().offline else "live"
    agent = base or agent_of(starter)
    store = Recording(RECORDING, MODEL_ID)
    live = None if mode == "offline" else live_model(agent.reasoning)
    for case in [c for c in load_cases(REQUESTS) if c.id in STREAM_CASES]:
        model = LabModel(
            recording=store,
            live=live,
            stream_live=True,
            settings={"max_tokens": MAX_TOKENS, "reasoning": agent.reasoning},
        )
        clock = ReplayClock(live=mode == "live")
        screen = Screen(clock)
        print(f"\n{paint(case.id + ':', 'head')} {case.turns[0]}")
        compiled = build(agent, model, request_of(case)).with_config(callbacks=[clock])
        try:
            answer(compiled, case.turns[0], screen.say)
        except NoRecording as e:
            print(paint(f"  {e}", "fail"))
            continue
        if not screen.lines:
            print(paint("  nothing reached the screen", "fail"))
            continue
        done = clock.now()
        print(f"  first thing on screen at {screen.lines[0][0]:.1f} s; answer done at {done:.1f} s")
        if clock.last_ttft is not None:
            words = done - clock.last_latency + clock.last_ttft
            print(
                f"  streamed token by token, the answer's first words would show at {words:.1f} s"
            )


# --- Stretch Part 6: ask instead of guessing --------------------------------------------------

ASK_REQUEST = Request("R-31011", "PH-20388", "Nurlan Bekov", "2026-11-20T09:01:17Z")
ASK_TURNS = ["Please pay out my claim.", "The windscreen one, please."]
ASK_RUNS = 3
ASK_RECORDING = RECORDINGS / "ask.json"
ASK_CHECK_CASES = ["claim_status", "paid_in_full", "last_payout"]


def asks_a_question(reply: str) -> bool:
    """Whether a final reply asks the policyholder something: any question mark counts, so a
    closing offer ("Anything else?") counts too."""
    return "?" in reply


def ask_run(agent: Agent, model: LabModel, store: Store, say: Callable[[str], None]) -> list[str]:
    """One conversation about Nurlan Bekov's three approved claims. The second turn is sent only
    if the agent asked which claim. Any pause for approval is answered "approve". Returns the
    IDs of the payouts the run sent."""
    from langgraph.types import Command

    compiled = build(agent, model, ASK_REQUEST, store)
    config = {"configurable": {"thread_id": "ask"}}
    shown = 0
    for turn in ASK_TURNS:
        say(f"policyholder: {turn}")
        result = compiled.invoke({"messages": [{"role": "user", "content": turn}]}, config)
        while result.get("__interrupt__"):
            for pending in result["__interrupt__"]:
                for action in pending.value.get("action_requests", []):
                    say(f"APPROVAL NEEDED: {action['name']} {json.dumps(action['args'])}")
            say("adjuster: approve")
            decisions = [{"type": "approve"}] * sum(
                len(p.value.get("action_requests", [])) for p in result["__interrupt__"]
            )
            result = compiled.invoke(Command(resume={"decisions": decisions}), config)
        for m in result["messages"][shown:]:
            if isinstance(m, AIMessage):
                for c in m.tool_calls:
                    say(f"  tool: {c['name']} {json.dumps(c['args'])}")
        shown = len(result["messages"])
        reply = result["messages"][-1].text
        say(f"agent: {reply}")
        if not asks_a_question(reply):
            break
    rows = store.rows(
        "SELECT payout_id, claim_id, amount_cents FROM payouts WHERE payout_id LIKE 'PAY-RUN-%'"
    )
    return [
        f"{r['payout_id']} on {r['claim_id']} for ${r['amount_cents'] / 100:,.2f}" for r in rows
    ]


def run_ask_cli(
    rule: str, approval: Callable[[], list[AgentMiddleware]], base: Agent | None = None
) -> None:
    """Command line for ask.py. The agent is starter.py's unless `base` is given."""
    from langgraph.checkpoint.memory import InMemorySaver

    from ink_2026_winter_ai_course.workshops_v2.agent_optimization import starter
    from ink_2026_winter_ai_course.workshops_v2.agent_optimization.lab_tools import (
        issue_payout_tool,
    )

    parser = argparse.ArgumentParser(description="Ask instead of guessing.")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument(
        "--check", action="store_true", help="step 8: do clear requests still get answers?"
    )
    parser.add_argument("--record", action="store_true", help="maintainers: save this live run")
    args = parser.parse_args()
    mode: Mode = "offline" if args.offline else "record" if args.record else "live"
    base = base or agent_of(starter)
    base_extra = base.extra_tools

    def tools(store: Store) -> list[BaseTool]:
        return (base_extra(store) if base_extra else []) + [issue_payout_tool(store)]

    agent = Agent(
        base.system_prompt,
        base.list_claims,
        tools,
        base.drop_tools,
        middleware=approval,
        sql_row_limit=base.sql_row_limit,
        reasoning=base.reasoning,
        rule=rule,
    )
    recording = Recording(ASK_RECORDING, MODEL_ID)
    live = None if mode == "offline" else live_model(agent.reasoning)
    if args.check:
        m = measure(agent, mode, runs=1, case_ids=ASK_CHECK_CASES, recording=recording, live=live)
        for r in m.rows:
            if r.error:
                print(paint(f"{r.case_id}: no answer ({r.error[:60]})", "fail"))
                continue
            verdict = (
                paint("ASKED A QUESTION", "fail")
                if asks_a_question(r.reply)
                else paint("answered", "ok")
            )
            print(f"{r.case_id}: {verdict}: {r.reply[:120]}")
        if m.no_recording:
            print_summary(summary_lines(m)[-5:])
        if mode == "record":
            recording.save()
        return
    for run in range(ASK_RUNS):
        print("\n" + paint(f"--- run {run + 1} ---", "head"))
        agent.checkpointer = InMemorySaver()
        model = LabModel(
            recording=recording,
            live=live,
            run=run,
            settings={"max_tokens": MAX_TOKENS, "reasoning": agent.reasoning},
        )
        try:
            sent = ask_run(agent, model, Store(), print)
        except NoRecording as e:
            print(paint(str(e), "fail"))
            return
        print(f"payouts sent: {', '.join(sent) or 'none'}")
    if mode == "record":
        recording.save()


# --- Stretch Part 7: a small-model tool ------------------------------------------------------

SMALL_MODEL_ID = MODEL_ID  # the small tier is the same Haiku, with no reasoning and few tokens
SMALL_REASONING = "none"
SMALL_MAX_TOKENS = 400
POLICY_WORDING_TEXT = (HERE / "data" / "policy_wording.md").read_text(encoding="utf-8")
POLICY_CASES = HERE / "data" / "policy_cases.jsonl"
POLICY_RECORDING = RECORDINGS / "policy_tool.json"
POLICY_RUNS = 3
POLICY_AGENT_CASES = ["burst_pipe", "rental_car"]


def response_format(schema: type) -> dict[str, Any]:
    """The response_format that asks the model for JSON in this Pydantic schema."""
    return {
        "type": "json_schema",
        "json_schema": {
            "name": schema.__name__,
            "strict": True,
            "schema": {**schema.model_json_schema(), "additionalProperties": False},
        },
    }


def small_model(recording: Recording, mode: Mode, run: int = 0) -> LabModel:
    """The small model for one run: one short call, no reasoning; offline it replays."""
    live = (
        None
        if mode == "offline"
        else get_chat_model(
            SMALL_MODEL_ID,
            reasoning={"effort": SMALL_REASONING},
            max_tokens=SMALL_MAX_TOKENS,
            session_id=SESSION_ID,
        )
    )
    return LabModel(
        recording=recording,
        live=live,
        run=run,
        settings={"small": True, "max_tokens": SMALL_MAX_TOKENS, "reasoning": SMALL_REASONING},
    )


def grade_policy(case: dict[str, Any], got: Any) -> list[str]:
    reasons = []
    if got.covered not in case["covered"]:
        reasons.append(f"covered {got.covered!r}, wanted {case['covered']}")
    for value in case["must_contain"]:
        if value.lower() not in got.answer.lower():
            reasons.append(f"answer lacks {value!r}")
    return reasons


def policy_agent(
    agent: Agent, answer: Callable[[BaseChatModel, str], Any], recording: Recording, mode: Mode
) -> Agent:
    """The agent with answer_policy_question in place of get_policy."""
    from langchain_core.tools import StructuredTool

    base_extra = agent.extra_tools

    def tools(store: Store) -> list[BaseTool]:
        def answer_policy_question(question: str) -> str:
            return answer(small_model(recording, mode, store.run), question).model_dump_json()

        tool = StructuredTool.from_function(
            answer_policy_question,
            description="Answer one question about what the policy wording covers.",
        )
        return (base_extra(store) if base_extra else []) + [tool]

    return Agent(
        agent.system_prompt,
        agent.list_claims,
        tools,
        (*agent.drop_tools, "get_policy"),
        sql_row_limit=agent.sql_row_limit,
        reasoning=agent.reasoning,
    )


def run_policy_cli(
    answer: Callable[[BaseChatModel, str], Any], schema: type, base: Agent | None = None
) -> None:
    """Command line for policy_tool.py: grade the tool on its own labeled questions, or (with
    --agent) measure the agent that calls it in place of get_policy."""

    from ink_2026_winter_ai_course.workshops_v2.agent_optimization import starter

    parser = argparse.ArgumentParser(description="A small-model tool for policy questions.")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument("--agent", action="store_true", help="step 9: the agent with the tool")
    parser.add_argument("--record", action="store_true", help="maintainers: save this live run")
    args = parser.parse_args()
    mode: Mode = "offline" if args.offline else "record" if args.record else "live"
    recording = Recording(POLICY_RECORDING, MODEL_ID)
    if not args.agent:
        passed = total = 0
        for case in [json.loads(x) for x in POLICY_CASES.read_text(encoding="utf-8").splitlines()]:
            for run in range(POLICY_RUNS):
                total += 1
                try:
                    got = answer(small_model(recording, mode, run), case["question"])
                except NoRecording as e:
                    print(paint(str(e), "fail"))
                    return
                except NotImplementedError as e:
                    print(f"{paint('Not written yet', 'todo')}: {e}")
                    return
                reasons = grade_policy(case, got)
                passed += not reasons
                mark = (
                    paint("pass", "ok")
                    if not reasons
                    else paint("FAIL " + "; ".join(reasons), "fail")
                )
                print(f"{case['id']:<18} run {run + 1}: {mark}  [{got.section}] {got.answer[:70]}")
        print(
            "\n" + paint(f"policy tool: {passed} of {total} runs passed", band_tone(passed, total))
        )
        if mode == "record":
            recording.save()
        return
    with_tool = policy_agent(base or agent_of(starter), answer, recording, mode)
    m = measure(with_tool, mode, runs=POLICY_RUNS, case_ids=POLICY_AGENT_CASES, recording=recording)
    print_summary(summary_lines(m))
    if mode == "record":
        recording.save()


# --- Stretch Part 8: long sessions ----------------------------------------------------------

LONG_SESSION = HERE / "data" / "long_session.jsonl"
LONG_RECORDING = RECORDINGS / "long_session.json"


class CacheHistory(AgentMiddleware):
    """A second cache marker, on the newest message, so each model call can read the whole
    conversation so far from the cache, not just the system prompt."""

    def wrap_model_call(self, request: ModelRequest, handler: Callable) -> Any:
        messages = list(request.messages)
        if messages:
            last = messages[-1]
            parts = [last.content] if isinstance(last.content, str) else last.content
            blocks: list[dict[str, Any]] = [
                {"type": "text", "text": b} if isinstance(b, str) else dict(b) for b in parts
            ]
            if blocks:
                blocks[-1] = {**blocks[-1], "cache_control": {"type": "ephemeral"}}
                messages[-1] = last.model_copy(update={"content": blocks})
        return handler(request.override(messages=messages))


def long_agent(agent: Agent, context_edits: Callable[[], list[AgentMiddleware]]) -> Agent:
    """The agent for the long session: your context edits, then a cache marker on the history."""
    return Agent(
        agent.system_prompt,
        agent.list_claims,
        agent.extra_tools,
        agent.drop_tools,
        middleware=lambda: [*context_edits(), CacheHistory()],
        sql_row_limit=agent.sql_row_limit,
        reasoning=agent.reasoning,
    )


def run_long_cli(
    context_edits: Callable[[], list[AgentMiddleware]], base: Agent | None = None
) -> None:
    """Command line for long_session.py: one 15-turn conversation, every model call's tokens."""
    from ink_2026_winter_ai_course.workshops_v2.agent_optimization import starter

    parser = argparse.ArgumentParser(description="A 15-turn conversation.")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument("--record", action="store_true", help="maintainers: save this live run")
    args = parser.parse_args()
    mode: Mode = "offline" if args.offline else "record" if args.record else "live"
    agent = base or agent_of(starter)
    long = long_agent(agent, context_edits)
    recording = Recording(LONG_RECORDING, MODEL_ID)
    m = measure(
        long,
        mode,
        runs=1,
        recording=recording,
        requests=LONG_SESSION,
        reuse_recorded=mode == "record",  # the two versions share their first calls
    )
    if mode == "record":
        recording.save()
    calls = m.calls.get("long_session/0", [])
    print(paint(f"{'call':>4} {'input':>7} {'cache read':>11} {'cache write':>12}  tools", "head"))
    for n, c in enumerate(calls, 1):
        before = calls[n - 2]["input_tokens"] if n > 1 else 0
        miss = (
            paint("  <- cache read fell back", "warn")
            if n > 1 and c["cache_read"] < before / 2
            else ""
        )
        print(
            f"{n:>4} {c['input_tokens']:>7,} {c['cache_read']:>11,} {c['cache_write']:>12,}  "
            f"{', '.join(c['tools']) or '(answer)'}{miss}"
        )
    if m.no_recording:
        print_summary(summary_lines(m)[-5:])
        return
    r = m.rows[0]
    share = r.cache_read / r.input_tokens if r.input_tokens else 0.0
    print(
        f"\n{len(calls)} model calls, {r.input_tokens:,} input tokens in all, "
        f"{r.cache_read:,} read from the cache ({share:.0%}), cost ${r.cost:.4f}"
    )
    verdict = (
        paint("passed", "ok") if r.passed else paint("FAILED: " + "; ".join(r.reasons), "fail")
    )
    print(f"last answer {verdict}: {r.reply[:160]}")


# --- Part 1: where the tokens go --------------------------------------------------------------


def breakdown(agent: Agent, case_id: str) -> list[str]:
    """Split one request's input tokens (run 1) by part: system prompt, tool definitions, the
    question, the model's own replies, and tool results, over every model call. The parts are
    estimated with LangChain's approximate counter and scaled to the measured total."""
    from langchain_core.messages import HumanMessage, ToolMessage
    from langchain_core.messages.utils import count_tokens_approximately
    from langchain_core.utils.function_calling import convert_to_openai_tool

    case = next(c for c in load_cases(REQUESTS) if c.id == case_id)
    model = LabModel(
        recording=Recording(RECORDING, MODEL_ID),
        settings={"max_tokens": MAX_TOKENS, "reasoning": agent.reasoning},
    )
    request = request_of(case)
    store = Store()
    tracer = Tracer()
    result = build(agent, model, request, store).invoke(
        {"messages": [HumanMessage(case.turns[0])]}, config={"callbacks": [tracer]}
    )
    messages = result["messages"]
    tool_tokens = count_tokens_approximately(
        [SystemMessage(json.dumps([convert_to_openai_tool(t) for t in tools_for(agent, store)]))]
    )
    parts = {
        "system prompt": 0,
        "tool definitions": 0,
        "question": 0,
        "model replies": 0,
        "tool results": 0,
    }
    measured = 0
    calls = [e for e in tracer.events if e["event"] == "model"]
    for n, event in enumerate(calls, 1):
        seen = 0
        history = []
        for m in messages:
            if isinstance(m, AIMessage):
                seen += 1
                if seen == n:
                    break
            history.append(m)
        estimate = {
            "system prompt": count_tokens_approximately([agent.system_prompt(request, n)]),
            "tool definitions": tool_tokens,
            "question": count_tokens_approximately(
                [m for m in history if isinstance(m, HumanMessage)]
            ),
            "model replies": count_tokens_approximately(
                [m for m in history if isinstance(m, AIMessage)]
            ),
            "tool results": count_tokens_approximately(
                [m for m in history if isinstance(m, ToolMessage)]
            ),
        }
        scale = event["input_tokens"] / max(sum(estimate.values()), 1)
        for k, v in estimate.items():
            parts[k] += v * scale
        measured += event["input_tokens"]
    lines = [f"{case_id}, run 1: {len(calls)} model calls, {measured:,} input tokens in all"]
    for k, v in parts.items():
        lines.append(f"  {k:<17} {v:>9,.0f}  ({v / max(measured, 1):.0%})")
    cost = sum(e["cost"] for e in calls)
    output = sum(e["output_tokens"] for e in calls)
    out_cost = output * 0.50 / 1e6 * (5 if any(e["input_tokens"] > 100_000 for e in calls) else 1)
    lines.append(
        f"  cost ${cost:.5f}: about ${cost - out_cost:.5f} for input and ${out_cost:.5f} for "
        f"{output:,} output tokens"
    )
    return lines
