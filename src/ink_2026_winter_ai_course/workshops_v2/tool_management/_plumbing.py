"""Plumbing for starter.py and the stretch files: the model (live, or replayed from a recording),
the catalogs, the request set, the measurement, the 25-call ceiling, and the command line. You
don't need to edit this file.

The measurement (lecture slide 3): 20 fixed requests from data/requests.jsonl, each run 5 times.
Each request lists the tools that are a right way in, and a check on the reply. Per run it
records, from the trace:
    definition tokens   what the tool definitions on each model call cost, in input tokens
    selection           is the first tool call that is not a tool search one of the acceptable
                        tools, with the right arguments? A call through call_tool counts as the
                        tool it names. No grader model
    cached share        input tokens read from the prompt cache, over all input tokens
    pass rate           the reply passes the request's check
    tools at step 1     how many tool definitions the first model call carried
The confusion table counts each request's expected tool (rows) against the tool the model
called first (columns). A recording holds the model's replies from one live run, keyed on the
exact request. Offline, the same request gets the same reply back, so your own code runs for
real and makes no network call. A request that was never recorded stops that run with a
message: run live to try it.
"""

import argparse
import asyncio
import concurrent.futures
import functools
import hashlib
import json
import re
import subprocess
import sys
import threading
from collections import Counter
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ModelRequest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatResult
from langchain_core.tools import BaseTool, StructuredTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import Field

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.shared.console import band_tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    Case,
    LabModel,
    Recording,
    RunResult,
    Tracer,
    load_cases,
    run_case,
    summarize,
    usage_of,
)
from ink_2026_winter_ai_course.workshops_v2.tool_management.catalog import catalog
from ink_2026_winter_ai_course.workshops_v2.tool_management.helpdesk import (
    COMPANY,
    HERE,
    TODAY,
    Store,
)
from ink_2026_winter_ai_course.workshops_v2.tool_management.lab_tools import ToolSpec
from ink_2026_winter_ai_course.workshops_v2.tool_management.servers import (
    SERVERS,
    all_servers,
    load_tools,
)

MODEL_ID = "anthropic/claude-haiku-5.5"
REASONING = "medium"
MAX_TOKENS = 2000  # the most tokens one reply may use, reasoning included
SESSION_ID = "tengri-helpdesk-tools-lab"  # keeps every request on one provider, so caches hit
RUNS = 5  # each request is run this many times: one passing run proves little
WORKERS = 8  # runs measured at once
HANDBOOK = (HERE / "data" / "handbook.md").read_text(encoding="utf-8")
REQUESTS = HERE / "data" / "requests.jsonl"
RECORDINGS = HERE / "recordings"
RESULTS = HERE / "results"
RECORDING = RECORDINGS / "requests.json"
DEFINITION_TOKENS = RECORDINGS / "definition_tokens.json"
CACHE = {"type": "ephemeral"}
SEARCH_TOOLS = frozenset({"search_tools", "describe_tool"})  # skipped by the selection score
Mode = Literal["live", "record", "offline"]


# --- Who asked: the helpdesk form ------------------------------------------------------------


@dataclass(frozen=True)
class Ticket:
    """One request as the helpdesk form sends it: who wrote, and the category they picked."""

    employee_id: str
    name: str
    email: str
    category: str  # access, devices, tickets, leave, pay, or policy


CATEGORIES = ("access", "devices", "tickets", "leave", "pay", "policy")


def ticket_of(request: ModelRequest) -> Ticket:
    """The ticket behind one model call: who asked, and the form's category."""
    ticket = request.runtime.context
    assert isinstance(ticket, Ticket), "the agent was invoked without its ticket"
    return ticket


def pick(tools: Sequence[BaseTool | dict[str, Any]], names: Collection[str]) -> list[Any]:
    """The tools whose names are in `names`, in the order they come in `tools`."""
    return [t for t in tools if isinstance(t, BaseTool) and t.name in names]


@functools.cache
def _employee(employee_id: str) -> tuple[str, str]:
    emp = Store().find("SELECT name, email FROM employees WHERE employee_id = ?", (employee_id,))
    assert emp is not None, employee_id
    return emp["name"], emp["email"]


def ticket_for(case: Case, run: int = 0) -> Ticket:
    """The helpdesk form behind one request: who wrote it, and the category they picked."""
    name, email = _employee(case.extra["employee"])
    return Ticket(case.extra["employee"], name, email, case.extra["category"])


def system_message(extra: str = "") -> SystemMessage:
    """The system prompt: the handbook and today's date, the same for every request, with a cache
    marker. `extra` is one more line for the rules (stretch Part 4)."""
    rules = HANDBOOK + (f"\n{extra}\n" if extra else "") + f"\nToday is {TODAY} (a Friday).\n"
    return SystemMessage(content=[{"type": "text", "text": rules, "cache_control": CACHE}])


def form_text(ticket: Ticket, message: str) -> str:
    """The employee's message as the helpdesk form sends it: who wrote, and the category."""
    return (
        f"Helpdesk form\nFrom: {ticket.name} ({ticket.employee_id}, {ticket.email})\n"
        f"Category: {ticket.category}\n\n{message}"
    )


# --- Tool groups, for scoping in code (Part 3) -----------------------------------------------

GROUPS: dict[str, list[str]] = {
    "helpdesk": ["helpdesk_search_tickets", "create_ticket", "add_comment"],
    "it_accounts": [
        "get_user",
        "unlock_account",
        "reset_password",
        "get_mfa_status",
        "reset_mfa",
        "list_groups",
        "request_access",
        "get_access_request",
    ],
    "it_devices": [
        "list_devices",
        "get_device",
        "report_lost_device",
        "order_hardware",
        "get_hardware_order",
        "list_software",
        "request_software",
        "get_vpn_status",
    ],
    "hr_people": ["hr_get_employee", "hr_get_reporting_line"],
    "hr_time_off": ["hr_get_time_off_balance", "hr_request_time_off", "hr_list_holidays"],
    "hr_pay": ["hr_get_payslip", "hr_list_payslips"],
    "knowledge": ["search_kb", "get_kb_article", "hr_get_policy"],
}


def tools_in(groups: list[str]) -> set[str]:
    """The tool names in these groups (GROUPS above lists them, in the edited catalog's names)."""
    unknown = [g for g in groups if g not in GROUPS]
    if unknown:
        raise KeyError(f"No tool group {unknown[0]!r}. Groups: {', '.join(GROUPS)}.")
    return {name for g in groups for name in GROUPS[g]}


# --- Middleware the plumbing adds around yours -----------------------------------------------


class CacheHistory(AgentMiddleware):
    """A second cache marker, on the newest message, so each model call can read the whole
    conversation so far from the cache, not just the tools and the handbook."""

    def wrap_model_call(self, request: ModelRequest, handler: Callable) -> Any:
        messages = list(request.messages)
        if messages:
            last = messages[-1]
            parts = [last.content] if isinstance(last.content, str) else last.content
            blocks: list[dict[str, Any]] = [
                {"type": "text", "text": b} if isinstance(b, str) else dict(b) for b in parts
            ]
            if blocks:
                blocks[-1] = {**blocks[-1], "cache_control": CACHE}
                messages[-1] = last.model_copy(update={"content": blocks})
        return handler(request.override(messages=messages))


def tool_key(tools: list[Any]) -> str:
    """A stable key for one tool list exactly as the provider receives it, order included."""
    body = json.dumps([convert_to_openai_tool(t) for t in tools], sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()[:16]


class SeenTools(AgentMiddleware):
    """Innermost: write down, for each of the agent's own model calls, which tools it carried
    (after every other change) and the tokens its reply used. A model call made inside a tool
    or a middleware (a sub-agent, a selector) is not one of these; the run's totals count it."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[dict[str, Any]] = []

    def wrap_model_call(self, request: ModelRequest, handler: Callable) -> Any:
        tools = list(request.tools)
        response = handler(request)
        reply = next((m for m in reversed(response.result) if isinstance(m, AIMessage)), None)
        self.calls.append(
            {
                "tools": [t.name if isinstance(t, BaseTool) else str(t.get("name")) for t in tools],
                "key": tool_key(tools) if tools else "",
                "_tools": tools,
                "usage": usage_of(reply) if reply is not None else {},
                "called": [c["name"] for c in reply.tool_calls] if reply is not None else [],
            }
        )
        return response


# --- What tool definitions cost ----------------------------------------------------------------


class DefinitionTokens:
    """Input tokens per tool list, measured once per list by a separate calibration call (the
    same tiny request with and without the tools) and shipped in recordings/. The calibration
    calls are not part of any run's model calls or cost."""

    def __init__(self, path: Path = DEFINITION_TOKENS) -> None:
        self.path = path
        self.tokens: dict[str, int] = (
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        )
        self.missing: dict[str, list[Any]] = {}

    def of(self, key: str, tools: list[Any]) -> int | None:
        if not key:
            return 0
        if key in self.tokens:
            return self.tokens[key]
        self.missing[key] = tools
        return None

    def calibrate(self) -> None:
        """Measure every tool list seen but not yet measured (live; maintainers)."""
        if not self.missing:
            return
        model = get_chat_model(MODEL_ID, reasoning={"effort": "none"}, max_tokens=16)
        probe = [SystemMessage("Reply OK."), HumanMessage("Hi")]
        bare = model.invoke(probe).usage_metadata or {}
        base = bare.get("input_tokens", 0)
        for key, tools in list(self.missing.items()):
            used = model.bind_tools(tools).invoke(probe).usage_metadata or {}
            self.tokens[key] = used.get("input_tokens", 0) - base
            del self.missing[key]
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(
            json.dumps(dict(sorted(self.tokens.items())), indent=1) + "\n", encoding="utf-8"
        )


# --- The two MCP servers (servers.py) -----------------------------------------------------------


class _Connection:
    """The running servers, the tools loaded from them, and the event loop their calls run on.
    MCP tools are async only; the agent and your middleware are sync, so each call to a server
    tool is sent to this loop and waited for."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.thread: threading.Thread | None = None
        self.tools: dict[str, Any] = {}
        self.users = 0
        self.lock = threading.Lock()
        self.stack = ExitStack()

    def call(self, name: str, arguments: dict[str, Any]) -> str:
        """Call one server tool by its as-shipped name; return its result as text."""
        if self.loop is None or name not in self.tools:
            raise RuntimeError("the MCP servers are not running: measure() starts them")
        result = asyncio.run_coroutine_threadsafe(
            self.tools[name].ainvoke(arguments), self.loop
        ).result(timeout=120)
        if isinstance(result, str):
            return result
        return "".join(b.get("text", "") for b in result if isinstance(b, dict))


CONNECTION = _Connection()


@contextmanager
def connected() -> Iterator[None]:
    """Start both MCP servers on free ports and load their tools, for as long as the block runs.
    Nested uses share one connection."""
    with CONNECTION.lock:
        if CONNECTION.users == 0:
            loop = asyncio.new_event_loop()
            thread = threading.Thread(target=loop.run_forever, daemon=True)
            thread.start()
            try:
                urls = CONNECTION.stack.enter_context(all_servers())
                CONNECTION.tools = asyncio.run_coroutine_threadsafe(load_tools(urls), loop).result(
                    60
                )
            except BaseException:
                _shut(loop, thread)
                raise
            CONNECTION.loop, CONNECTION.thread = loop, thread
        CONNECTION.users += 1
    try:
        yield
    finally:
        with CONNECTION.lock:
            CONNECTION.users -= 1
            if CONNECTION.users == 0 and CONNECTION.loop is not None:
                _shut(CONNECTION.loop, CONNECTION.thread)


def _shut(loop: asyncio.AbstractEventLoop, thread: threading.Thread | None) -> None:
    """Stop the servers and the event loop, and forget the loaded tools."""
    loop.call_soon_threadsafe(loop.stop)
    if thread is not None:
        thread.join(timeout=5)
    loop.close()
    CONNECTION.stack.close()
    CONNECTION.stack = ExitStack()
    CONNECTION.loop, CONNECTION.thread, CONNECTION.tools = None, None, {}


def remote_tool(spec: ToolSpec) -> BaseTool:
    """A server tool for the agent: the name and description the MCP client gives it (the Part 2
    edit renames on the client side), and a body that calls the server."""
    server_tool = CONNECTION.tools.get(spec.canonical)
    if server_tool is None:
        raise RuntimeError(
            f"no tool {spec.canonical} on the {spec.server} server, or not connected"
        )

    def run(**kwargs: Any) -> str:
        return CONNECTION.call(spec.canonical, kwargs)

    description = spec.description if spec.key else server_tool.description
    return StructuredTool.from_function(
        func=run, name=spec.name, description=description, args_schema=spec.args
    )


def bind_tools(store: Store, specs: list[ToolSpec]) -> list[BaseTool]:
    """The agent's tools, in catalog order: the helpdesk team's own functions bound to this run's
    store, and the tools of the itops and peoplehub MCP servers, called over HTTP."""
    return [remote_tool(s) if s.server in SERVERS else s.bind(store) for s in specs]


# --- The agent ---------------------------------------------------------------------------------


@dataclass
class Agent:
    """The pieces of the helpdesk agent the lab changes."""

    specs: list[ToolSpec]  # the catalog: every tool registered, so any of them can run
    middleware: list[AgentMiddleware] = field(default_factory=list)  # yours, outermost first
    extra_tools: Callable[[Store, list[BaseTool]], list[BaseTool]] | None = None  # stretch
    rule: str = ""  # stretch: one more line for the handbook
    label: str = "run"
    state_schema: Any = None  # stretch Part 4: extra state, e.g. the tools found so far
    middleware_factory: Callable[[], list[AgentMiddleware]] | None = None  # built per run
    forced_first: str | None = None  # stretch Part 7: the tool the first call must call
    stand_ins: dict[str, set[str]] = field(default_factory=dict)  # Part 5: ask_hr -> HR tools


def agent_of(module: Any) -> Agent:
    """The agent a lab file (starter.py, a checkpoint) describes."""
    return Agent(catalog(module.CATALOG), [module.scope_tools])


class _WithTicket:
    """An agent that passes the ticket as the run's context, so middleware can read it."""

    def __init__(self, agent: Any, ticket: Ticket) -> None:
        self.agent, self.ticket = agent, ticket

    def invoke(self, inputs: dict, config: dict | None = None) -> dict:
        return self.agent.invoke(inputs, config=config, context=self.ticket)


def build(agent: Agent, model: BaseChatModel, ticket: Ticket, store: Store, seen: SeenTools) -> Any:
    """Build the create_agent agent for one request. Every tool is registered, so any of them
    can run; middleware decides what the model sees on each call."""
    tools = bind_tools(store, agent.specs)
    if agent.extra_tools:
        tools = agent.extra_tools(store, tools)
    return _WithTicket(
        create_agent(  # type: ignore[call-overload]
            model,
            tools,
            system_prompt=system_message(agent.rule),
            middleware=[  # type: ignore[arg-type]
                *agent.middleware,
                *(agent.middleware_factory() if agent.middleware_factory else []),
                CacheHistory(),
                seen,
            ],
            context_schema=Ticket,
            **({"state_schema": agent.state_schema} if agent.state_schema else {}),
        ),
        ticket,
    )


def live_model(reasoning: str = REASONING) -> BaseChatModel:
    """The live model: ChatOpenRouter(model=MODEL_ID), reasoning on, one sticky session."""
    return get_chat_model(
        MODEL_ID, reasoning={"effort": reasoning}, max_tokens=MAX_TOKENS, session_id=SESSION_ID
    )


# --- Models inside a run: a sub-agent's, a selector's --------------------------------------------


class CountingLabModel(LabModel):
    """A lab model that keeps the token use of each reply it gives."""

    replies: list[dict[str, Any]] = Field(default_factory=list)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        result = super()._generate(messages, stop, run_manager, **kwargs)
        self.replies.append(usage_of(result.generations[0].message))  # type: ignore[arg-type]
        return result


@dataclass
class RunScope:
    """What a model made inside one run needs: the run's number, recording, and live model."""

    run: int
    recording: Recording
    live: BaseChatModel | None
    reuse: bool
    inner: list[CountingLabModel] = field(default_factory=list)


SCOPE: ContextVar[RunScope] = ContextVar("tool_management_run")


def inner_model(
    role: str, reasoning: str = REASONING, *, separate: bool = True
) -> CountingLabModel:
    """A model for use inside one run (a sub-agent, a selector), recorded with the run. With
    `separate`, its calls are counted apart from the main agent's (see `inner_*` in the
    results); otherwise the run's tracer already counts them."""
    scope = SCOPE.get()
    live = (
        None
        if scope.live is None
        else scope.live
        if reasoning == REASONING
        else live_model(reasoning)
    )
    model = CountingLabModel(
        recording=scope.recording,
        live=live,
        run=scope.run,
        settings={"max_tokens": MAX_TOKENS, "reasoning": reasoning, "role": role},
        reuse_recorded=scope.reuse,
    )
    if separate:
        scope.inner.append(model)
    return model


# --- The measurement ---------------------------------------------------------------------------


def canonical_names(agent: Agent) -> dict[str, str]:
    """Each tool's name as the model sees it, mapped to its as-shipped name."""
    return {s.name: s.canonical for s in agent.specs}


def first_pick(tool_calls: list[dict[str, Any]], names: dict[str, str]) -> tuple[str | None, dict]:
    """The first tool call that is not a tool search, as (as-shipped name, arguments). A call
    through call_tool counts as the tool it names."""
    for call in tool_calls:
        name, args = call["name"], call["args"]
        if name in SEARCH_TOOLS:
            continue
        if name == "call_tool":
            name, args = str(args.get("name", "")), args.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
        return names.get(name, name), args
    return None, {}


def selection_ok(case: Case, pick: str | None, args: dict, stand_ins: dict | None = None) -> bool:
    """Slide 3's score: the pick is an acceptable tool, called with the expected arguments. A
    stand-in (Part 5's ask_hr) is right where any of the tools it stands for is acceptable."""
    acceptable = set(case.extra["acceptable"])
    if stand_ins and pick in stand_ins:
        return bool(acceptable & stand_ins[pick])
    if pick not in acceptable:
        return False
    for key, want in case.extra.get("expected_args", {}).items():
        # Checked only where the call gives that argument: list_devices has no asset tag. A call
        # that leaves out a required one fails when the tool runs, and the check on the reply.
        if key in args and str(args[key]).strip().upper() != str(want).upper():
            return False
    return True


@dataclass
class Run:
    """One run of one request, with the lab's own numbers beside the harness's."""

    result: RunResult
    pick: str | None
    selection_ok: bool
    calls: list[dict[str, Any]]  # per model call: tools, definition tokens, input, cache read
    searched: bool = False
    found: bool = False  # a search_tools result listed an acceptable tool
    inner: dict[str, Any] = field(default_factory=dict)  # a sub-agent's calls and tokens


@dataclass
class Measurement:
    label: str
    runs: list[Run]
    no_recording: list[str] = field(default_factory=list)
    estimated: bool = False  # some definition tokens were not measured (an unrecorded tool list)

    @property
    def rows(self) -> list[RunResult]:
        return [r.result for r in self.runs]

    def numbers(self) -> dict[str, Any]:
        """The five deliverable numbers plus the base metrics, averaged over the runs."""
        s = asdict(summarize(self.rows))
        calls = [c for r in self.runs for c in r.calls]
        known = [c["definition_tokens"] for c in calls if c["definition_tokens"] is not None]
        inputs = sum(c["input_tokens"] for c in calls)
        n = len(self.runs) or 1
        return {
            "runs": s["runs"],
            "passed": s["passed"],
            "pass_rate": s["pass_rate"],
            "selection_ok": sum(r.selection_ok for r in self.runs),
            "selection_accuracy": round(sum(r.selection_ok for r in self.runs) / n, 4),
            "definition_tokens_per_step": round(sum(known) / len(known)) if known else 0,
            "definition_share": round(sum(known) / inputs, 4) if inputs and known else 0,
            "cached_share": round(s["cache_read"] / s["input_tokens"], 4)
            if s["input_tokens"]
            else 0,
            "tools_at_step_1": round(
                sum(len(r.calls[0]["tools"]) for r in self.runs if r.calls) / n, 1
            ),
            "searched_share": round(sum(r.searched for r in self.runs) / n, 4),
            "found_share": round(
                sum(r.found for r in self.runs) / max(1, sum(r.searched for r in self.runs)), 4
            ),
            "model_calls": s["model_calls"],
            "input_tokens": s["input_tokens"],
            "cache_read": s["cache_read"],
            "output_tokens": s["output_tokens"],
            "cost": s["cost"],
            "latency_s": s["latency_s"],
            "p95_latency_s": s["p95_latency_s"],
            "inner_calls": round(sum(r.inner.get("calls", 0) for r in self.runs) / n, 2),
            "inner_input_tokens": round(sum(r.inner.get("input_tokens", 0) for r in self.runs) / n),
            "total_input_tokens": round(
                s["input_tokens"] + sum(r.inner.get("input_tokens", 0) for r in self.runs) / n
            ),
            "total_cost": round(s["cost"] + sum(r.inner.get("cost", 0) for r in self.runs) / n, 6),
            "per_case": s["per_case"],
        }

    def confusion(self, cases: dict[str, Case]) -> dict[str, dict[str, int]]:
        """Expected tool (each request's primary) against the tool called first, over all runs."""
        table: dict[str, Counter] = {}
        for r in self.runs:
            want = cases[r.result.case_id].extra["primary"]
            acceptable = cases[r.result.case_id].extra["acceptable"]
            if r.selection_ok:
                got = want  # any acceptable tool, with the right arguments, is on the diagonal
            elif r.pick in acceptable:
                got = f"{r.pick} (wrong arguments)"
            else:
                got = r.pick
            table.setdefault(want, Counter())[got or "(no tool)"] += 1
        return {k: dict(v.most_common()) for k, v in sorted(table.items())}


def _one(
    agent: Agent,
    case: Case,
    run: int,
    store_rec: Recording,
    live: BaseChatModel | None,
    reuse_recorded: bool,
    names: dict[str, str],
    defs: DefinitionTokens,
) -> Run:
    model = LabModel(
        recording=store_rec,
        live=live,
        run=run,
        stream_live=live is not None,
        settings={"max_tokens": MAX_TOKENS, "reasoning": REASONING},
        reuse_recorded=reuse_recorded,
        ceiling=CEILING,
    )
    tracer, seen = Tracer(), SeenTools()
    scope = RunScope(run, store_rec, live, reuse_recorded)
    SCOPE.set(scope)
    result = run_case(build(agent, model, ticket_for(case, run), Store(), seen), case, run, tracer)
    inner = [u for m in scope.inner for u in m.replies]
    # Latency is the recorded time of every model call, the inner agent's included. Local tool
    # time is left out: it is milliseconds of SQLite, and in a replay an inner agent's calls take
    # no time, so counting tool time would make offline numbers differ from the recorded ones.
    model_s = [e.get("latency_s", 0.0) for e in tracer.events if e["event"] == "model"]
    result.latency_s = round(sum(model_s) + sum(u.get("latency_s", 0.0) for u in inner), 3)
    calls = []
    for sent in seen.calls:
        u = sent["usage"]
        calls.append(
            {
                "tools": sent["tools"],
                "key": sent["key"],
                "definition_tokens": defs.of(sent["key"], sent["_tools"]),
                "input_tokens": u.get("input_tokens", 0),
                "cache_read": u.get("cache_read", 0),
                "cache_write": u.get("cache_write", 0),
                "output_tokens": u.get("output_tokens", 0),
                "called": sent["called"],
            }
        )
    tool_calls = result.tool_calls
    if agent.forced_first and calls:
        # The forced lookup is not a choice the model made: score the first call after it.
        forced = calls[0]["called"].count(agent.forced_first)
        skip = [i for i, c in enumerate(tool_calls) if c["name"] == agent.forced_first][:forced]
        tool_calls = [c for i, c in enumerate(tool_calls) if i not in skip]
    pick, args = first_pick(tool_calls, names)
    return Run(
        result,
        pick,
        selection_ok(case, pick, args, agent.stand_ins),
        calls,
        searched=any(c["name"] == "search_tools" for c in result.tool_calls),
        found=_found(case, tracer, names),
        inner={
            "calls": len(inner),
            "input_tokens": sum(u["input_tokens"] for u in inner),
            "output_tokens": sum(u["output_tokens"] for u in inner),
            "cost": round(sum(u["cost"] for u in inner), 6),
        },
    )


def _found(case: Case, tracer: Tracer, names: dict[str, str]) -> bool:
    """Did any search_tools result in this run list one of the request's acceptable tools? A
    result lists one tool per line, "name: one-line description"."""
    listed = {
        names.get(name, name)
        for e in tracer.events
        if e["event"] == "tool" and e.get("name") == "search_tools"
        for name in re.findall(r"([a-z_]+): ", str(e.get("output", "")))
        if name in names  # a tool of this agent's catalog, not a word that ends in a colon
    }
    return bool(listed & set(case.extra["acceptable"]))


def load_requests(path: Path = REQUESTS) -> list[Case]:
    """The request set, each message as the helpdesk form sends it (with the form's header)."""
    cases = load_cases(path)
    return [replace(c, input=form_text(ticket_for(c), str(c.input))) for c in cases]


def measure(
    agent: Agent,
    mode: Mode,
    *,
    label: str = "run",
    runs: int = RUNS,
    case_ids: list[str] | None = None,
    recording: Recording | None = None,
    reuse_recorded: bool = False,
    requests: Path = REQUESTS,
) -> Measurement:
    """Run every request `runs` times and score each run. Every run is capped at CEILING model
    calls. In record mode the replies are added to `recording` (save it yourself) and the
    definition tokens of every new tool list are measured."""
    cases = [c for c in load_requests(requests) if not case_ids or c.id in case_ids]
    if case_ids and not cases:
        raise SystemExit(
            f"No request {case_ids[0]!r}. Requests: {', '.join(c.id for c in load_requests(requests))}."
        )
    store_rec = recording or Recording(RECORDING, MODEL_ID)
    live = live_model() if mode != "offline" else None
    names = canonical_names(agent)
    defs = DefinitionTokens()
    jobs = [(c, k) for c in cases for k in range(runs)]
    with connected(), concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        done = list(
            pool.map(
                lambda job: _one(
                    agent, job[0], job[1], store_rec, live, reuse_recorded, names, defs
                ),
                jobs,
            )
        )
    if mode == "record" and defs.missing:
        defs.calibrate()
        for r in done:
            for c in r.calls:
                if c["definition_tokens"] is None:
                    c["definition_tokens"] = defs.tokens.get(c["key"])
    m = Measurement(label, done)
    for r in done:
        if r.result.error and "NoRecording" in r.result.error:
            m.no_recording.append(f"{r.result.case_id} run {r.result.run + 1}")
        if any(c["definition_tokens"] is None for c in r.calls):
            m.estimated = True
    return m


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        )
        return out.stdout.strip()
    except OSError:
        return ""


def write_results(m: Measurement, mode: Mode, extra: dict[str, Any] | None = None) -> Path:
    """Write results/<label>.json: the numbers, the confusion table, every run and every model
    call. Slides and the lesson page read their numbers from these files."""
    cases = {c.id: c for c in load_requests()}
    out = {
        "label": m.label,
        "model": MODEL_ID,
        "mode": mode,
        "settings": {"max_tokens": MAX_TOKENS, "reasoning": REASONING, "runs": RUNS},
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "numbers": m.numbers(),
        "confusion": m.confusion(cases),
        "worst_pairs": worst_pairs(m, cases),
        **(extra or {}),
        "runs": [
            asdict(r.result)
            | {
                "pick": r.pick,
                "selection_ok": r.selection_ok,
                "searched": r.searched,
                "found": r.found,
                "inner": r.inner,
                "calls": [
                    {k: v for k, v in c.items() if k != "key"} | {"tools": len(c["tools"])}
                    for c in r.calls
                ],
            }
            for r in m.runs
        ],
    }
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{m.label}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def worst_pairs(m: Measurement, cases: dict[str, Case], top: int = 3) -> list[dict[str, Any]]:
    """The off-diagonal cells of the confusion table with the most runs: expected, called, runs."""
    cells = Counter()
    for want, row in m.confusion(cases).items():
        for got, n in row.items():
            if got != want:
                cells[(want, got)] += n
    return [{"expected": w, "called": g, "runs": n} for (w, g), n in cells.most_common(top)]


# --- What the participant sees -----------------------------------------------------------------


def summary_lines(m: Measurement) -> list[str]:
    """The measurement as the participant sees it: a row per request, then the five numbers."""
    if not m.runs:
        return ["No runs."]
    cases = {c.id: c for c in load_requests()}
    lines = [
        f"{'request':<22} {'category':<8} passed  picked right  first pick (most runs)    tools@1  def tok/step  cached"
    ]
    by_case: dict[str, list[Run]] = {}
    for r in m.runs:
        by_case.setdefault(r.result.case_id, []).append(r)
    for case_id, rs in by_case.items():
        n = len(rs)
        pick = Counter(r.pick or "(no tool)" for r in rs).most_common(1)[0][0]
        defs = [
            c["definition_tokens"]
            for r in rs
            for c in r.calls
            if c["definition_tokens"] is not None
        ]
        inp = sum(c["input_tokens"] for r in rs for c in r.calls)
        cached = sum(c["cache_read"] for r in rs for c in r.calls)
        lines.append(
            f"{case_id:<22} {cases[case_id].extra['category']:<8} {sum(r.result.passed for r in rs)} of {n}  "
            f"{sum(r.selection_ok for r in rs)} of {n}        {pick:<24} "
            f"{sum(len(r.calls[0]['tools']) for r in rs if r.calls) // n:>6} "
            f"{(sum(defs) // len(defs)) if defs else 0:>12,}  {cached / inp if inp else 0:>6.0%}"
        )
    x = m.numbers()
    approx = "~" if m.estimated else ""
    lines += [
        "",
        f"pass rate:                {x['passed']} of {x['runs']} runs ({x['pass_rate']:.0%})",
        f"selection accuracy:       {x['selection_ok']} of {x['runs']} runs ({x['selection_accuracy']:.0%})",
        f"definition tokens/step:   {approx}{x['definition_tokens_per_step']:,} "
        f"({x['definition_share']:.0%} of all input tokens)",
        f"cached share of input:    {x['cached_share']:.0%}",
        f"tools visible at step 1:  {x['tools_at_step_1']:g}",
        f"model calls per request:  {x['model_calls']:.2f}; input tokens per request {x['input_tokens']:,.0f}; "
        f"cost per request ${x['cost']:.5f}",
        f"latency:                  p95 {x['p95_latency_s']:.1f} s per request",
    ]
    if x["inner_calls"]:
        lines.append(
            f"inner agent:              {x['inner_calls']:.2f} model calls and {x['inner_input_tokens']:,} input "
            f"tokens per request; all input, both agents: {x['total_input_tokens']:,}"
        )
    if m.estimated:
        lines.append("  ~ estimated: a tool list the lab never recorded; run live to measure it")
    failed = [
        f"{r.result.case_id} run {r.result.run + 1}: {'; '.join(r.result.reasons)}"
        for r in m.runs
        if not r.result.passed
    ]
    if failed and not m.no_recording:
        lines += ["", "failed runs:"] + [f"  {f[:150]}" for f in failed]
    if m.no_recording:
        lines += [
            "",
            f"NO RECORDING for {len(m.no_recording)} runs ({', '.join(m.no_recording[:3])}, ...).",
            "Offline replays only the requests the lab recorded. Your tools, routes, or prompt are",
            "not the ones the step asks for: compare your code with the step in LAB.md, or drop",
            "--offline to run your version live.",
        ]
    return lines


def confusion_lines(m: Measurement) -> list[str]:
    """Part 1: the confusion table, rows that have errors, and the worst pairs."""
    cases = {c.id: c for c in load_requests()}
    table = m.confusion(cases)
    lines = ["confusion table: expected tool (rows) against the tool called first (columns)", ""]
    for want, row in table.items():
        cells = "  ".join(f"{got} {n}" for got, n in row.items())
        mark = "" if list(row) == [want] else "   <- mixed up"
        lines.append(f"  {want:<24} {cells}{mark}")
    lines += ["", "worst pairs (expected -> called first, runs):"]
    for p in worst_pairs(m, cases):
        lines.append(f"  {p['expected']} -> {p['called']}: {p['runs']}")
    return lines


def call_lines(m: Measurement) -> list[str]:
    """Per model call of each request's first run: tools sent, definition tokens, cache."""
    lines = [f"{'request':<22} call  tools  def tokens   input  cache read  called"]
    for r in m.runs:
        if r.result.run != 0:
            continue
        for n, c in enumerate(r.calls, 1):
            d = c["definition_tokens"]
            lines.append(
                f"{r.result.case_id if n == 1 else '':<22} {n:>4} {len(c['tools']):>6} "
                f"{'~' if d is None else ''}{d or 0:>10,} {c['input_tokens']:>7,} {c['cache_read']:>11,}  "
                f"{', '.join(c['called']) or '(answer)'}"
            )
    return lines


def parse(
    description: str, extra: Callable[[argparse.ArgumentParser], None] | None = None
) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument("--case", action="append", help="run only this request (repeatable)")
    parser.add_argument("--runs", type=int, default=RUNS, help="runs per request")
    parser.add_argument("--confusion", action="store_true", help="print the confusion table")
    parser.add_argument(
        "--calls", action="store_true", help="print every model call's tools and tokens"
    )
    if extra:
        extra(parser)
    return parser.parse_args()


ROW_SCORES = re.compile(r"^(.{32})(\d+) of (\d+)(  )(\d+) of (\d+)(?=  )")
RATE_LINE = re.compile(r"^((?:pass rate|selection accuracy): +)(\d+) of (\d+)( runs .*)$")


def painted(line: str, in_failed: bool = False) -> str:
    """One output line with its verdicts in colour: scores in their band, failures in red.
    The text is the same with or without colour, so only a terminal sees it."""
    if line.startswith(("request ", "confusion table:", "worst pairs")):
        return paint(line, "head")
    if in_failed or line.startswith(("failed runs:", "NO RECORDING")):
        return paint(line, "fail")
    if line.startswith("  ~ estimated"):
        return paint(line, "dim")
    if line.endswith("   <- mixed up"):
        return line[: -len("<- mixed up")] + paint("<- mixed up", "fail")
    if m := ROW_SCORES.match(line):
        head, passed, n, gap, right, total = m.groups()
        cells = (
            paint(f"{passed} of {n}", band_tone(int(passed), int(n)))
            + gap
            + paint(f"{right} of {total}", band_tone(int(right), int(total)))
        )
        return head + cells + line[m.end() :]
    if m := RATE_LINE.match(line):
        label, n, total, rest = m.groups()
        return label + paint(f"{n} of {total}{rest}", band_tone(int(n), int(total)))
    return line


def print_lines(lines: list[str]) -> None:
    """Print summary, confusion, or call lines, with the verdicts in colour on a terminal."""
    in_failed = False
    for line in lines:
        in_failed = in_failed and line.startswith("  ")
        print(painted(line, in_failed))
        in_failed = in_failed or line == "failed runs:"


def show(m: Measurement, args: argparse.Namespace) -> None:
    if args.calls:
        print_lines(call_lines(m))
        print()
    print_lines(summary_lines(m))
    if args.confusion:
        print()
        print_lines(confusion_lines(m))


def run_cli(module_name: str) -> None:
    """Command line for starter.py and the checkpoints: measure the agent the file describes."""
    agent = agent_of(sys.modules[module_name])
    args = parse(f"Measure the {COMPANY} helpdesk agent.")
    m = measure(agent, "offline" if args.offline else "live", runs=args.runs, case_ids=args.case)
    show(m, args)
