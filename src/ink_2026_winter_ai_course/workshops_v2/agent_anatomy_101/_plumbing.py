"""Plumbing for starter.py: the model (live, or replayed from a recording), the tools, the
question, the 25-call ceiling, the printing, the tests, and the command line. You don't need to
edit this file.

It prints every model call's channels as the reply comes back, and the message list at the end
of the turn. `--test` runs the five questions in data/build_cases.jsonl through your run_turn
and prints a score.

A recording holds the model's replies from one live run, keyed on the exact request. Offline,
the same request gets the same reply back, so your own loop runs for real and makes no network
call. A request that was never recorded (you changed the prompt, a tool, or an error text) stops
with a message: run it live to try your own change."""

import argparse
import json
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatResult
from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101.lab_tools import (
    TOOL_ORDER,
    failing_lookup,
    named_tools,
    runaway_tool,
)
from ink_2026_winter_ai_course.workshops_v2.agent_anatomy_101.shop import HERE, SHOP, TODAY, Store
from ink_2026_winter_ai_course.workshops_v2.shared.console import BAND_TONE, Tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    Case,
    CeilingReached,
    LabModel,
    NoRecording,
    Outcome,
    Recording,
    grade,
    load_cases,
    usage_of,
)

MODEL_ID = "anthropic/claude-haiku-5.5"
REASONING = "medium"  # reasoning on, so every reply has a reasoning channel to print
MAX_TOKENS = 1000  # the most tokens one reply may use, reasoning included
FIRST_PROMPT = f"You are the support agent for {SHOP}, an online store."  # step 1
SYSTEM_PROMPT = f"{FIRST_PROMPT} Today is {TODAY}. Use the tools."  # step 3 onward
QUESTION = "Can I get a refund on my order 4417?"
RUNAWAY_QUESTION = "List every tracking event for my order 4459, from the very first one."
MISSING_QUESTION = "Where is my order 4418?"
FOLLOW_UP = "What was the total of that order again?"  # Part 3: the second turn
THREAD = {"configurable": {"thread_id": "customer-a"}}  # Part 3: one conversation's id
RECORDINGS = HERE / "recordings"
RESULTS = HERE / "results"
BUILD_CASES = HERE / "data" / "build_cases.jsonl"
# The agent at the end of each build step: (system prompt, tool names) -> stage number.
STAGES: dict[tuple[str, tuple[str, ...]], int] = {
    (FIRST_PROMPT, ()): 1,
    (FIRST_PROMPT, ("lookup_order",)): 2,
    (SYSTEM_PROMPT, ("lookup_order",)): 3,
    (SYSTEM_PROMPT, TOOL_ORDER): 4,
}
STAGE_NAMES = {
    1: "step 1 (the first prompt, no tools)",
    2: "step 2 (the first prompt, lookup_order)",
    3: "step 3 (today's date in the prompt, lookup_order)",
    4: "step 4 (today's date in the prompt, both tools)",
}
Mode = Literal["live", "record", "offline"]


@dataclass(frozen=True)
class Scenario:
    """One way to run the turn: which question, which tools, how many tokens per reply."""

    recording: str  # recordings/<recording>.json
    question: str = QUESTION
    runaway: bool = False  # add order_history, the tool that never ends
    failing_lookup: bool = False  # lookup_order raises for a missing order
    max_tokens: int = MAX_TOKENS


@dataclass(frozen=True)
class Setup:
    """Your agent: the system prompt and the tools from starter.py."""

    system_prompt: str = SYSTEM_PROMPT
    tools: tuple[str | BaseTool, ...] = TOOL_ORDER  # tool names from lab_tools.py, or your own

    @property
    def stage(self) -> int | None:
        """The build step this agent matches, or None for your own prompt or tools."""
        if any(not isinstance(t, str) for t in self.tools):
            return None
        names = tuple(n for n in TOOL_ORDER if n in self.tools)
        if len(names) != len(self.tools):
            return None
        return STAGES.get((self.system_prompt, names))

    def describe(self, offline: bool = True) -> str:
        """Say which build step's agent this is, the first line of every run."""
        if self.stage:
            return f"Your agent: the setup of {STAGE_NAMES[self.stage]}."
        if not offline:
            return "Your agent: your own prompt or tools."
        return (
            "Your agent: your own prompt or tools. Offline has no recording for it: "
            "drop --offline to run it live."
        )


DEFAULT_SETUP = Setup()


def recording_name(scenario: Scenario, setup: Setup) -> str:
    """Return the recording a run replays: before step 4, each step has its own file."""
    if scenario.recording == "refund" and setup.stage in (1, 2, 3):
        return f"build-stage-{setup.stage}"
    return scenario.recording


def pick_scenario(*, runaway: bool, broken_lookup: bool, max_tokens: int) -> Scenario:
    """Return the scenario the command-line flags ask for."""
    if runaway:
        return Scenario("runaway", RUNAWAY_QUESTION, runaway=True, max_tokens=max_tokens)
    if broken_lookup:
        return Scenario("missing", MISSING_QUESTION, failing_lookup=True, max_tokens=max_tokens)
    return Scenario("refund", QUESTION, max_tokens=max_tokens)


def live_model(max_tokens: int) -> BaseChatModel:
    """Return the live model: ChatOpenRouter(model=MODEL_ID) with reasoning on."""
    return get_chat_model(MODEL_ID, reasoning={"effort": REASONING}, max_tokens=max_tokens)


class PrintingModel(LabModel):
    """The lab model, printing each reply's channels as it comes back (with `show` set)."""

    show: bool = False

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        result = super()._generate(messages, stop, run_manager, **kwargs)
        if self.show:
            reply = result.generations[0].message
            assert isinstance(reply, AIMessage)
            print_channels(self.calls, reply)
        return result


def make_model(
    scenario: Scenario,
    mode: Mode,
    recording: Recording | None = None,
    setup: Setup = DEFAULT_SETUP,
    show: bool = False,
) -> PrintingModel:
    """Return the model for one run: it replays offline, and calls the live model otherwise."""
    name = recording_name(scenario, setup)
    return PrintingModel(
        recording=recording or Recording(RECORDINGS / f"{name}.json", MODEL_ID),
        live=None if mode == "offline" else live_model(scenario.max_tokens),
        settings={"max_tokens": scenario.max_tokens, "reasoning": REASONING},
        show=show,
    )


def make_tools(
    scenario: Scenario, lookup_error: str, setup: Setup = DEFAULT_SETUP
) -> list[BaseTool]:
    """Return your agent's tools, in a fixed order, bound to a fresh copy of the shop."""
    store = Store()
    names = [t for t in setup.tools if isinstance(t, str)]
    tools = named_tools(store, names)
    if scenario.failing_lookup:
        if not tools or tools[0].name != "lookup_order":
            raise SystemExit("--broken-lookup replaces lookup_order: add it to TOOLS first.")
        tools[0] = failing_lookup(store, lookup_error)
    tools += [t for t in setup.tools if not isinstance(t, str)]  # your own tools, last
    if scenario.runaway:
        tools.append(runaway_tool())
    return tools


@dataclass
class Report:
    """What one run left behind."""

    messages: list[BaseMessage]
    model_calls: int
    ceiling_hit: bool = False
    error: str | None = None
    no_recording: str | None = None

    @property
    def final(self) -> str:
        replies = [m for m in self.messages if isinstance(m, AIMessage)]
        return replies[-1].text if replies else ""


def run_scenario(
    run_turn: Callable[..., Any],
    scenario: Scenario,
    mode: Mode,
    lookup_error: str = "",
    recording: Recording | None = None,
    reuse_recorded: bool = False,
    setup: Setup = DEFAULT_SETUP,
    show: bool = False,
) -> Report:
    """Run one turn of your loop and return what happened. With `show`, print each reply's
    channels as it comes back. In record mode with no recording given, save the replies and
    write the results file."""
    model = make_model(scenario, mode, recording, setup, show)
    model.reuse_recorded = reuse_recorded
    messages: list[BaseMessage] = [
        SystemMessage(setup.system_prompt),
        HumanMessage(scenario.question),
    ]
    report = Report(messages=messages, model_calls=0)
    try:
        returned = run_turn(model, messages, make_tools(scenario, lookup_error, setup))
        if isinstance(returned, list):
            report.messages = returned
    except CeilingReached:
        report.ceiling_hit = True
    except NoRecording as e:
        report.no_recording = str(e)
    except NotImplementedError as e:
        report.error = f"not written yet: {e}"
    except Exception as e:  # a crash ends the turn; the error is shown, not hidden
        report.error = f"{type(e).__name__}: {e}"
    report.model_calls = min(model.calls, model.ceiling)
    if mode == "record" and recording is None:
        model.recording.save()
        write_results(scenario, report, results_label(scenario, lookup_error, setup), setup)
    return report


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        )
        return out.stdout.strip()
    except OSError:
        return ""


def results_label(scenario: Scenario, lookup_error: str = "", setup: Setup = DEFAULT_SETUP) -> str:
    """Return the results file's name: the run's recording, plus what changed in the run."""
    label = recording_name(scenario, setup)
    if scenario.max_tokens != MAX_TOKENS:
        label += f"-max{scenario.max_tokens}"
    if scenario.failing_lookup:
        label += "-good-error" if "Do not guess" in lookup_error else "-bad-error"
    return label


def write_results(
    scenario: Scenario, report: Report, label: str | None = None, setup: Setup = DEFAULT_SETUP
) -> Path:
    """Write results/<label>.json: per step, the channels and the token bill. Slides and the
    lesson page read their numbers from these files."""
    steps = []
    for m in report.messages:
        if isinstance(m, AIMessage):
            steps.append(
                {
                    **usage_of(m),
                    "tool_calls": [{"name": c["name"], "args": c["args"]} for c in m.tool_calls],
                    "text": m.text,
                    "reasoning_text": reasoning_of(m),
                }
            )
    out = {
        "label": label or scenario.recording,
        "model": MODEL_ID,
        "settings": {"max_tokens": scenario.max_tokens, "reasoning": REASONING},
        "system_prompt": setup.system_prompt,
        "tools": [t if isinstance(t, str) else t.name for t in setup.tools],
        "question": scenario.question,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "model_calls": report.model_calls,
        "ceiling_hit": report.ceiling_hit,
        "error": report.error,
        "message_types": [type(m).__name__ for m in report.messages],
        "totals": {
            k: round(sum(s[k] for s in steps), 6)
            for k in ("input_tokens", "output_tokens", "reasoning", "cost")
        },
        "steps": steps,
        "final": report.final,
    }
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"{out['label']}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def reasoning_of(message: AIMessage) -> str:
    """Return the text of a reply's reasoning blocks (empty if it has none)."""
    return "".join(
        b.get("reasoning", "") for b in message.content_blocks if b.get("type") == "reasoning"
    )


def print_channels(step: int, ai: AIMessage) -> None:
    """Print one reply's channels: content, reasoning, tool calls, finish reason, usage."""
    usage = ai.usage_metadata or {}
    print(f"--- step {step} ---")
    print(f"content:       {ai.text!r}")
    print(f"reasoning:     {reasoning_of(ai)!r}")
    print(f"tool calls:    {[(c['name'], c['args'], c['id']) for c in ai.tool_calls]}")
    print(f"finish reason: {ai.response_metadata.get('finish_reason')}")
    print(
        f"usage:         {usage.get('input_tokens')} in, {usage.get('output_tokens')} out "
        f"({(usage.get('output_token_details') or {}).get('reasoning', 0)} reasoning)"
    )


def count_steps(messages: list[BaseMessage]) -> int:
    """Count the model calls: every reply from the model has usage, a message your code
    writes does not."""
    return sum(1 for m in messages if isinstance(m, AIMessage) and m.usage_metadata)


def print_messages(messages: list[BaseMessage]) -> None:
    """Print the turn's message list, one line per message, and the number of steps."""
    print("\n=== message list ===")
    for i, m in enumerate(messages, 1):
        calls = getattr(m, "tool_calls", None)
        detail = f"tool calls {[c['name'] for c in calls]}" if calls else repr(m.text[:70])
        print(f"{i:>2}. {type(m).__name__:<14} {detail}")
    steps = count_steps(messages)
    print(f"{len(messages)} messages, {steps} step{'' if steps == 1 else 's'} (model calls)")


def report_lines(report: Report) -> list[str]:
    """Return what the plumbing says after your loop has finished."""
    if report.no_recording:
        return [report.no_recording]
    lines = []
    if report.error:
        lines.append(f"The turn crashed: {report.error}")
    if report.ceiling_hit:
        lines.append(
            f"STOPPED BY THE CEILING: the run asked for model call {CEILING + 1}. "
            f"The plumbing never allows more than {CEILING}."
        )
    lines.append(f"Final reply: {report.final or '(none)'}")
    return lines


def tone_of(line: str) -> Tone | None:
    """The colour of one report line: red for a stop or a crash, amber for "Not written yet",
    green when the two lists match, bold for a title."""
    if line.startswith(("STOPPED BY THE CEILING", "The turn crashed", "  NOT the same")):
        return "fail"
    if line.startswith("Not written yet") or "not written yet" in line:
        return "todo"
    if line.startswith("  the same, apart"):
        return "ok"
    if line.startswith(("Final reply:", "Turn 1:", "Turn 2:")):
        return "head"
    return None


def print_lines(lines: list[str]) -> None:
    """Print report lines, each in its colour on a terminal (plain text otherwise)."""
    for line in lines:
        tone = tone_of(line)
        print(line if tone is None else paint(line, tone))


# --- The tests (--test) ------------------------------------------------------------------------


def band(n: int, total: int) -> str:
    """good at 90% or more, fair at 60%, poor below: the lesson page's score bands."""
    share = n / total if total else 0
    return "good" if share >= 0.9 else "fair" if share >= 0.6 else "poor"


def outcome_of(messages: list[BaseMessage]) -> Outcome:
    """What the checks read from one turn: the final reply and every tool call, in order."""
    replies = [m for m in messages if isinstance(m, AIMessage)]
    calls = [{"name": c["name"], "args": c["args"]} for m in replies for c in m.tool_calls]
    return Outcome(reply=replies[-1].text if replies else "", tool_calls=calls)


@dataclass
class CaseResult:
    """One test question: passed, failed (with the reasons), or not run."""

    case: Case
    report: Report
    reasons: list[str]

    @property
    def ran(self) -> bool:
        """True if the turn finished: no crash, and a recording for every request."""
        return not (self.report.no_recording or self.report.error)

    @property
    def passed(self) -> bool:
        """True if the turn finished and every check passed."""
        return self.ran and not self.reasons


def case_scenario(case: Case, stage: int | None) -> Scenario:
    """Return the run for one test question, replayed from the stage's recording."""
    return Scenario(f"build-stage-{stage}", str(case.input))


def run_tests(
    run_turn: Callable[..., Any],
    setup: Setup,
    mode: Mode,
    recording: Recording | None = None,
    reuse_recorded: bool = False,
) -> list[CaseResult]:
    """Run each test question through your run_turn, one turn each, and grade the reply."""
    results = []
    for case in load_cases(BUILD_CASES):
        report = run_scenario(
            run_turn,
            case_scenario(case, setup.stage),
            "live" if mode == "record" and recording is None else mode,
            recording=recording,
            reuse_recorded=reuse_recorded,
            setup=setup,
        )
        reasons = grade(case, outcome_of(report.messages)) if not report.error else []
        results.append(CaseResult(case, report, reasons))
    return results


def score_line(results: list[CaseResult]) -> str:
    """Return the banded score, for example `Score: 3 of 5 [fair]`, in its band's colour."""
    n, total = sum(r.passed for r in results), len(results)
    text = f"Score: {n} of {total} [{band(n, total)}]"
    not_run = sum(not r.ran for r in results)
    if not_run:
        text += f" ({not_run} not run)"
    return paint(text, BAND_TONE[band(n, total)])


def print_tests(results: list[CaseResult]) -> None:
    """Print one line per test question, then the score."""
    print(paint(f"Tests: {len(results)} questions, one turn each", "head"))
    for r in results:
        question = str(r.case.input)
        if not r.ran:
            why = r.report.no_recording or f"crashed: {r.report.error}"
            print(f"  {paint('not run', 'warn')}  {r.case.id:<14} {question}")
            print(paint(f"           {why}", "dim"))
        elif r.passed:
            print(f"  {paint('pass', 'ok')}     {r.case.id:<14} {question}")
        else:
            print(f"  {paint('FAIL', 'fail')}     {r.case.id:<14} {question}")
            print(paint(f"           {'; '.join(r.reasons)}", "dim"))
    print(score_line(results))


# --- Command line ------------------------------------------------------------------------------


def run_cli(
    run_turn: Callable[..., Any],
    system_prompt: str,
    tools: Sequence[str | BaseTool],
    lookup_error: str,
) -> None:
    """Command line for starter.py and the solutions."""
    parser = argparse.ArgumentParser(description=f"One turn of the {SHOP} support agent.")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument("--test", action="store_true", help="run the five test questions")
    parser.add_argument("--max-tokens", type=int, default=MAX_TOKENS, help="tokens per reply")
    parser.add_argument("--runaway", action="store_true", help="Part 2: add order_history")
    parser.add_argument("--broken-lookup", action="store_true", help="stretch: lookup_order raises")
    parser.add_argument("--ask", metavar="QUESTION", help="stretch: ask your own question (live)")
    parser.add_argument(
        "--record",
        action="store_true",
        help="maintainers: save this live run (not with --test)",
    )
    args = parser.parse_args()
    if args.record and args.test:
        parser.error("--record does not record --test runs")
    mode: Mode = "offline" if args.offline else "record" if args.record else "live"
    setup = Setup(system_prompt, tuple(tools))
    print(setup.describe(args.offline))
    if args.offline and setup.stage is None:
        return
    if args.test:
        print()
        print_tests(run_tests(run_turn, setup, mode))
        return
    scenario = pick_scenario(
        runaway=args.runaway, broken_lookup=args.broken_lookup, max_tokens=args.max_tokens
    )
    if args.ask:
        scenario = Scenario("asked", args.ask, max_tokens=args.max_tokens)
        if args.offline:
            print("Your own question has no recording: drop --offline to run it live.")
            return
    elif args.offline and scenario != Scenario("refund") and setup.stage != 4:
        print("This run replays the agent of step 4. Finish steps 1 to 4 first, or run it live.")
        return
    print(f"Question: {scenario.question}\n")
    report = run_scenario(run_turn, scenario, mode, lookup_error, setup=setup, show=True)
    if not report.no_recording:
        print_messages(report.messages)
    print()
    print_lines(report_lines(report))


def message_types(messages: list[BaseMessage]) -> list[str]:
    return [type(m).__name__ for m in messages]


def hand_loop_types() -> list[str]:
    """Return the message types of the recorded hand-loop run, from results/refund.json."""
    return json.loads((RESULTS / "refund.json").read_text(encoding="utf-8"))["message_types"]


def run_framework_cli(build_agent: Callable[[BaseChatModel, list[BaseTool]], Any]) -> None:
    """Command line for framework.py: one turn with create_agent, then (with --memory) a
    second turn on the same thread_id."""
    parser = argparse.ArgumentParser(description="The same agent, built with create_agent.")
    parser.add_argument("--offline", action="store_true", help="replay the recording, no key")
    parser.add_argument("--memory", action="store_true", help="Step 9c: ask a second turn")
    parser.add_argument("--record", action="store_true", help="maintainers: save this live run")
    args = parser.parse_args()
    mode: Mode = "offline" if args.offline else "record" if args.record else "live"
    print_lines(run_framework(build_agent, mode, memory=args.memory))


def run_framework(
    build_agent: Callable[[BaseChatModel, list[BaseTool]], Any],
    mode: Mode,
    *,
    memory: bool,
    recording: Recording | None = None,
    reuse_recorded: bool = False,
) -> list[str]:
    """Run framework.py's agent and return what to print. In record mode with no recording
    given, save the replies."""
    scenario = Scenario("refund")
    model = make_model(scenario, mode, recording)
    model.reuse_recorded = reuse_recorded
    lines: list[str] = []
    try:
        agent = build_agent(model, make_tools(scenario, ""))
        first = agent.invoke({"messages": [HumanMessage(QUESTION)]}, config=THREAD)["messages"]
        hand = hand_loop_types()
        same = hand[1:] == message_types(first)
        lines += [
            f"Turn 1: {QUESTION}",
            f"  create_agent's messages: {message_types(first)}",
            f"  your hand loop's (recorded): {hand}",
            "  the same, apart from the system prompt"
            if same
            else "  NOT the same: compare the two lists",
            f"  final reply: {first[-1].text[:200]}",
        ]
        if memory:
            second = agent.invoke({"messages": [HumanMessage(FOLLOW_UP)]}, config=THREAD)
            second = second["messages"]
            lines += [
                f"Turn 2: {FOLLOW_UP}",
                f"  the conversation now holds {len(second)} messages",
                f"  final reply: {second[-1].text[:300]}",
            ]
    except NoRecording as e:
        lines.append(str(e))
    except NotImplementedError as e:
        lines.append(f"Not written yet: {e}")
    except CeilingReached:
        lines.append(f"STOPPED BY THE CEILING of {CEILING} model calls")
    if mode == "record" and recording is None:
        model.recording.save()
    return lines
