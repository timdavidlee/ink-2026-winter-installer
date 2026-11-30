"""Plumbing for the stretch files (search.py, subagent.py, selector.py, first_step.py,
usage_log.py). You don't need to edit this file. Each file's command line measures its agent
over the same 20 requests as starter.py, with the same numbers."""

import json
import operator
import re
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any, NotRequired

from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import AgentMiddleware, ModelRequest
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables.config import var_child_runnable_config
from langchain_core.tools import BaseTool, InjectedToolCallId, StructuredTool, tool
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.types import Command
from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.workshops_v2.shared.console import paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import LabModel
from ink_2026_winter_ai_course.workshops_v2.tool_management import _plumbing as p
from ink_2026_winter_ai_course.workshops_v2.tool_management.catalog import EDITED, catalog
from ink_2026_winter_ai_course.workshops_v2.tool_management.helpdesk import Store
from ink_2026_winter_ai_course.workshops_v2.tool_management.lab_tools import CATALOG, bind

SEARCH_RESULTS = 5  # matches search_tools returns


# --- Part 4: search over the catalog ----------------------------------------------------------


def _words(text: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", text.lower()) if len(w) > 2}


def one_liner(description: str) -> str:
    """A tool's description cut to its first sentence."""
    return description.split(". ")[0].rstrip(".") + "."


def search_catalog(query: str, tools: list[BaseTool], exclude: set[str]) -> list[str]:
    """Keyword search over tool names and descriptions: the tools that share the most words with
    the query, best first, as "name: one-line description". No model."""
    q = _words(query)
    scored = []
    for i, t in enumerate(tools):
        if t.name in exclude:
            continue
        score = len(q & (_words(t.name.replace("_", " ")) | _words(t.description)))
        if score:
            scored.append((-score, i, f"{t.name}: {one_liner(t.description)}"))
    return [line for *_, line in sorted(scored)[:SEARCH_RESULTS]]


class Discovered(AgentState):
    """The agent's state with the tools search_tools has found so far (grows mode)."""

    discovered: NotRequired[Annotated[list[str], operator.add]]


SEARCH_DESCRIPTION = (
    "Search the catalog for more tools by keywords. Returns the names and one-line "
    "descriptions of matching tools."
)


class SearchArgs(BaseModel):
    query: str = Field(description="Keywords for what you need to do, e.g. 'reset mfa'")


def search_tool_grows(tools: list[BaseTool], core: set[str]) -> BaseTool:
    """search_tools for the growing list: matches are also added to the state's `discovered`."""

    def run(query: str, tool_call_id: Annotated[str, InjectedToolCallId]) -> Command:
        found = search_catalog(query, tools, core)
        text = "\n".join(found) or "No tools match. Try other words."
        names = [line.split(":")[0] for line in found]
        return Command(
            update={
                "discovered": names,
                "messages": [ToolMessage(text, tool_call_id=tool_call_id, name="search_tools")],
            }
        )

    return StructuredTool.from_function(
        func=run, name="search_tools", description=SEARCH_DESCRIPTION + " They become callable."
    )


def fixed_tools(
    tools: list[BaseTool],
    core: set[str],
    call_tool: Callable[[dict[str, BaseTool], str, dict], str],
) -> list[BaseTool]:
    """search_tools, describe_tool, and call_tool: three tools that never change."""
    by_name = {t.name: t for t in tools}

    @tool("search_tools", description=SEARCH_DESCRIPTION + " Read one with describe_tool.")
    def search_tools(query: str) -> str:
        return "\n".join(search_catalog(query, tools, core)) or "No tools match. Try other words."

    @tool("describe_tool")
    def describe_tool(name: str) -> str:
        """Return one catalog tool's full definition: its description and argument schema."""
        if name not in by_name:
            return f"No tool {name}. Use search_tools to find one."
        return json.dumps(convert_to_openai_tool(by_name[name])["function"])

    @tool("call_tool")
    def call_tool_(name: str, arguments: dict[str, Any]) -> str:
        """Run one catalog tool by name with its arguments, as a JSON object. Read its schema
        with describe_tool first."""
        return str(call_tool(by_name, name, arguments))

    return [search_tools, describe_tool, call_tool_]


def run_search_cli(
    core: list[str],
    visible_tools: AgentMiddleware,
    call_tool: Callable[[dict[str, BaseTool], str, dict], str],
    hint: str,
) -> None:
    """Command line for search.py: the 60 tools behind a search, with a growing or a fixed list."""
    args = p.parse(
        "Part 4: tool search without losing the cache.",
        lambda ap: ap.add_argument(  # type: ignore[arg-type, return-value]
            "--list",
            choices=("grows", "fixed"),
            default="grows",
            help="grows: step 5; fixed: step 6",
        ),
    )
    agent = search_agent(args.list, core, visible_tools, call_tool, hint)
    m = p.measure(agent, "offline" if args.offline else "live", runs=args.runs, case_ids=args.case)
    p.show(m, args)
    x = m.numbers()
    changed = zero = 0
    for r in m.runs:
        for before, call in zip(r.calls, r.calls[1:], strict=False):
            if call["tools"] != before["tools"]:
                changed += 1
                zero += call["cache_read"] == 0
    if changed:
        print(
            f"list changes:             {changed} model calls had a different tool list from the call "
            f"before; {zero} of them read 0 from the cache"
        )
    print(
        f"searched:                 {x['searched_share']:.0%} of runs called search_tools; in "
        f"{x['found_share']:.0%} of those, a search listed a tool the request needs"
    )


def search_agent(
    kind: str,
    core: list[str],
    visible_tools: AgentMiddleware,
    call_tool: Callable[[dict[str, BaseTool], str, dict], str],
    hint: str = "",
) -> p.Agent:
    """The Part 4 agent. grows: all 60 tools registered plus search_tools, and your
    visible_tools picks what the model sees. fixed: the core tools plus three that never
    change; your call_tool runs the rest."""
    core_set = set(core)

    if kind == "grows":

        def extra(store: Store, tools: list[BaseTool]) -> list[BaseTool]:
            return [*tools, search_tool_grows(tools, core_set)]

        return p.Agent(
            CATALOG, [visible_tools], extra, hint, label="search_grows", state_schema=Discovered
        )

    def extra_fixed(store: Store, tools: list[BaseTool]) -> list[BaseTool]:
        return [t for t in tools if t.name in core_set] + fixed_tools(tools, core_set, call_tool)

    return p.Agent(CATALOG, [], extra_fixed, hint, label="search_fixed")


# --- Part 5: a sub-agent for the HR tools -------------------------------------------------------

HR_TOOLS = [s.name for s in EDITED if s.name.startswith("hr_")]
HR_PROMPT = (
    "You answer questions from the company helpdesk assistant about one employee's HR records: "
    "their record and manager, time off, holidays, payslips, and HR policy. Use the tools; "
    "never answer from memory. Today is 2026-11-20. Reply in at most three sentences, with the "
    "facts and IDs the assistant needs."
)


@contextmanager
def _own_run():
    """Run the inner agent as its own run, so the outer run's tracer does not count its calls
    as the main agent's. Its tokens are counted by its own model instead."""
    token = var_child_runnable_config.set(None)
    try:
        yield
    finally:
        var_child_runnable_config.reset(token)


class HrAgent:
    """The inner HR agent: Haiku with the 8 HR tools and its own short prompt. It knows only
    the question it is given. `.invoke({"messages": [...]})` runs it."""

    def __init__(self, model: LabModel, store: Store) -> None:
        self.model = model
        self.agent = create_agent(
            model,
            p.bind_tools(store, [s for s in EDITED if s.name in HR_TOOLS]),
            system_prompt=HR_PROMPT,
        )

    def invoke(self, inputs: dict) -> dict:
        with _own_run():
            return self.agent.invoke(inputs)  # type: ignore[arg-type]


def subagent_agent(ask_hr: Callable[[Any, str], str], routes: dict[str, list[str]]) -> p.Agent:
    """The Part 5 agent: the edited catalog without its 8 HR tools, plus ask_hr. Your Part 3
    routes still apply: a route that showed any HR tool now shows ask_hr instead."""
    specs = [s for s in EDITED if s.name not in HR_TOOLS]

    def extra(store: Store, tools: list[BaseTool]) -> list[BaseTool]:
        hr = HrAgent(p.inner_model("hr"), store)

        @tool("ask_hr")
        def ask_hr_tool(question: str) -> str:
            """Ask the HR assistant about one employee's HR records: their record and manager,
            time off and holidays, payslips, and HR policy. It knows only what the question
            says, so name the employee and their ID."""
            return str(ask_hr(hr, question))

        return [*tools, ask_hr_tool]

    class RouteWithHr(AgentMiddleware):
        def wrap_model_call(self, request: ModelRequest, handler: Callable) -> Any:
            ticket = p.ticket_of(request)
            allowed = p.tools_in(routes[ticket.category])
            if any(name in HR_TOOLS for name in allowed):
                allowed.add("ask_hr")
            return handler(request.override(tools=p.pick(request.tools, allowed)))

    hr = {s.canonical for s in EDITED if s.name in HR_TOOLS}
    return p.Agent(specs, [RouteWithHr()], extra, label="subagent", stand_ins={"ask_hr": hr})


# --- The command lines for Parts 5 to 8 ---------------------------------------------------------


def run_subagent_cli(
    ask_hr: Callable[[Any, str], str], routes: dict[str, list[str]] | None = None
) -> None:
    """Command line for subagent.py. The routes are starter.py's unless `routes` is given."""
    from ink_2026_winter_ai_course.workshops_v2.tool_management import starter

    args = p.parse("Part 5: the HR tools behind one ask_hr tool.")
    routes = routes if routes is not None else starter.ROUTES
    missing = [c for c in p.CATEGORIES if c not in routes]
    if missing:
        raise SystemExit(
            f"starter.py's ROUTES has no route for {', '.join(missing)}. Finish Part 3 first, "
            "or run /lab-forward until you reach this step."
        )
    agent = subagent_agent(ask_hr, routes)
    m = p.measure(agent, "offline" if args.offline else "live", runs=args.runs, case_ids=args.case)
    p.show(m, args)
    asked = next(
        (
            c["args"].get("question")
            for r in m.runs
            for c in r.result.tool_calls
            if c["name"] == "ask_hr"
        ),
        None,
    )
    if asked:
        print(f"\none question the main agent sent to ask_hr:\n  {asked}")


def small_model() -> LabModel:
    """The selector's model: Haiku with no reasoning, recorded and replayed like the agent's.
    Its calls run inside the agent's model step, so the run's tracer counts them."""
    return p.inner_model("selector", "none", separate=False)


def run_selector_cli(selector: Callable[[LabModel], list[AgentMiddleware]]) -> None:
    args = p.parse("Part 6: the built-in tool selector, on the edited catalog.")
    agent = p.Agent(
        EDITED, [], label="selector", middleware_factory=lambda: selector(small_model())
    )
    m = p.measure(agent, "offline" if args.offline else "live", runs=args.runs, case_ids=args.case)
    p.show(m, args)


def run_first_step_cli(first_step: AgentMiddleware) -> None:
    args = p.parse("Part 7: force the first step with tool_choice, on the edited catalog.")
    agent = p.Agent(EDITED, [first_step], label="first_step", forced_first="hr_get_employee")
    m = p.measure(agent, "offline" if args.offline else "live", runs=args.runs, case_ids=args.case)
    p.show(m, args)


# --- Part 8: the usage log ------------------------------------------------------------------


def run_usage_cli(calls_per_tool: Callable[[list[dict]], Counter]) -> None:
    """Command line for usage_log.py: count calls per tool over every recorded run, then list the
    as-shipped tools nobody called and what dropping them saves on every model call."""
    files = sorted(p.RESULTS.glob("*.json"))
    results = [json.loads(f.read_text(encoding="utf-8")) for f in files if f.stem != "deck"]
    counts = calls_per_tool(results)
    # The edited catalog renamed some tools (hr_get_payslip is get_payslip); count them as one.
    renamed = {s.name: s.canonical for s in EDITED}
    as_shipped = Counter()
    for name, n in counts.items():
        as_shipped[renamed.get(name, name)] += n
    runs = sum(len(r.get("runs", [])) for r in results)
    print(f"{len(results)} results files, {runs} runs\n")
    if not counts:
        print(paint("calls_per_tool returned nothing: write it first.", "todo"))
        return
    print(f"{'tool':<26} calls")
    for name, n in counts.most_common():
        print(f"{name:<26} {n:>5}")
    marginal = tool_marginal_tokens()
    never = [s.name for s in catalog("as_shipped") if as_shipped.get(s.name, 0) == 0]
    saved = sum(marginal.get(n, 0) for n in never)
    print(f"\nnever called, of the 60 as shipped: {len(never)}")
    for n in never:
        print(f"  {n:<26} {marginal.get(n, 0):>4} definition tokens on every model call")
    print(f"\ndropping them saves {saved:,} definition tokens on every model call "
          f"of the 60-tool agent ({saved / full_definition_tokens():.0%} of its definitions)")  # fmt: skip


def tool_marginal_tokens(path: Path = p.RECORDINGS / "tool_marginal_tokens.json") -> dict[str, int]:
    """What each as-shipped tool adds to a model call, in input tokens: the 60-tool list with and
    without it, measured once by _record.py."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def full_definition_tokens() -> int:
    """The definition tokens of the 60 as-shipped tools, as recorded."""
    return p.DefinitionTokens().tokens.get(p.tool_key(bind(Store(), CATALOG)), 0) or 1


__all__ = [
    "HR_TOOLS",
    "HumanMessage",
    "SystemMessage",
    "run_first_step_cli",
    "run_search_cli",
    "run_selector_cli",
    "run_subagent_cli",
    "run_usage_cli",
]
