"""The guest-services agent, its editable text, and the measurement.

Everything the loop may change is plain text in a `Config`: the system prompt, each tool's
description, and each tool parameter's description. A change is a new Config, so a revert is
just keeping the old one, and a diff is a text diff.

The measurement: every case in data/cases.jsonl, run RUNS times. A case passes when every run
passes, fails when no run passes, and is flaky in between. The score is the share of runs that
passed; the headline is how many cases pass.
"""

import concurrent.futures
import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import Field, create_model

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.auto_hillclimb import resort
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    Case,
    CeilingReached,
    LabModel,
    Outcome,
    Recording,
    grade,
    load_cases,
)

HERE = Path(__file__).resolve().parent
CASES = HERE / "data" / "cases.jsonl"
MODEL_ID = "anthropic/claude-haiku-5.5"
REASONING = "none"
MAX_TOKENS = 1500
RUNS = 3
WORKERS = 12
MAX_STEPS = 8  # model calls per run; the agent rarely needs more than three

# --- The day-one text ---------------------------------------------------------------------------

BASELINE_PROMPT = """\
You are the guest services assistant for Kokzhal Ski Resort, above Almaty.
Guests write to you in the resort app about lift passes, gear rental, lessons, and their bookings.
Be quick and friendly. Answer general questions about the resort directly from what you know about
ski resorts, without calling a tool. Use the tools for prices and bookings.
Give prices in KZT.
The guest services desk is at the base station, phone +7 727 350 0000, open 08:00 to 20:00.
"""

BASELINE_TOOLS: dict[str, dict[str, Any]] = {
    "pass_price": {
        "description": "Lift pass price.",
        "params": {"age_group": "", "days": "", "weekend": ""},
    },
    "rental_quote": {
        "description": "Rental prices for gear.",
        "params": {"items": "", "days": ""},
    },
    "resort_info": {
        "description": "Resort information.",
        "params": {"topic": ""},
    },
    "find_booking": {
        "description": "Find a booking.",
        "params": {"booking_id": ""},
    },
}

# The Python type of each parameter, read from the tool's signature in resort.py.
TYPES: dict[str, dict[str, Any]] = {
    "pass_price": {"age_group": Literal["child", "adult", "senior"], "days": int, "weekend": bool},
    "rental_quote": {"items": list[str], "days": int},
    "resort_info": {"topic": str},
    "find_booking": {"booking_id": str},
}


@dataclass(frozen=True)
class Config:
    """The text the loop may edit: the system prompt and every tool's descriptions."""

    prompt: str = BASELINE_PROMPT
    tools: dict[str, dict[str, Any]] = field(
        default_factory=lambda: json.loads(json.dumps(BASELINE_TOOLS))
    )

    def targets(self) -> list[str]:
        """Every editable target: "prompt", each tool, and each "tool.param"."""
        out = ["prompt"]
        for name, spec in self.tools.items():
            out += [name, *(f"{name}.{p}" for p in spec["params"])]
        return out

    def text_of(self, target: str) -> str:
        if target == "prompt":
            return self.prompt
        name, _, param = target.partition(".")
        spec = self.tools[name]
        return spec["params"][param] if param else spec["description"]

    def with_text(self, target: str, text: str) -> "Config":
        """A copy with one target's text replaced."""
        if target == "prompt":
            return replace(self, prompt=text)
        tools = json.loads(json.dumps(self.tools))
        name, _, param = target.partition(".")
        if param:
            tools[name]["params"][param] = text
        else:
            tools[name]["description"] = text
        return replace(self, tools=tools)

    def as_dict(self) -> dict[str, Any]:
        return {"prompt": self.prompt, "tools": self.tools}


def tools_for(config: Config) -> list[StructuredTool]:
    """The four tools as the model sees them: resort.py's code under the config's descriptions."""
    out = []
    for name, spec in config.tools.items():
        fields: dict[str, Any] = {
            p: (TYPES[name][p], Field(description=" ".join(d.split())) if d.strip() else ...)
            for p, d in spec["params"].items()
        }
        schema: Any = create_model(f"{name}_args", **fields)
        out.append(
            StructuredTool.from_function(
                resort.TOOLS[name],
                name=name,
                description=" ".join(spec["description"].split()),
                args_schema=schema,
            )
        )
    return out


def system_text(config: Config) -> str:
    return f"{config.prompt.strip()}\n\nNow: {resort.TODAY}."


# --- One run ---------------------------------------------------------------------------------------


@dataclass
class Run:
    """One run of one case: the messages, the verdict, and why it failed."""

    messages: list[Any]
    reply: str
    calls: list[dict[str, Any]]
    reasons: list[str]
    tokens: tuple[int, int] = (0, 0)  # input and output tokens over the run's model calls

    @property
    def ok(self) -> bool:
        return not self.reasons


def live_agent_model() -> Any:
    return get_chat_model(MODEL_ID, reasoning={"effort": REASONING}, max_tokens=MAX_TOKENS)


def run_once(config: Config, case: Case, run: int, rec: Recording, live: Any = None) -> Run:
    """Run the agent on one case once, and grade it."""
    model = LabModel(
        recording=rec,
        live=live,
        run=run,
        settings={"agent": MODEL_ID, "max_tokens": MAX_TOKENS, "reasoning": REASONING},
        ceiling=MAX_STEPS,
    )
    tools = tools_for(config)
    by_name = {t.name: t for t in tools}
    bound = model.bind_tools([convert_to_openai_tool(t) for t in tools])
    messages: list[Any] = [SystemMessage(system_text(config)), HumanMessage(str(case.input))]
    try:
        while True:
            reply = bound.invoke(messages)
            assert isinstance(reply, AIMessage)
            messages.append(reply)
            if not reply.tool_calls:
                break
            for call in reply.tool_calls:
                tool = by_name.get(call["name"])
                try:
                    result = tool.invoke(call["args"]) if tool else f"ERROR: no tool {call['name']}"
                except Exception as e:  # a bad argument: the model sees the error, as in production
                    result = f"ERROR: {type(e).__name__}: {' '.join(str(e).split())[:200]}"
                messages.append(ToolMessage(str(result), tool_call_id=call["id"]))
    except CeilingReached:
        return Run(messages, "", [], [f"stopped after {MAX_STEPS} model calls"])
    used = [m.usage_metadata or {} for m in messages if isinstance(m, AIMessage)]
    tokens = (
        sum(u.get("input_tokens", 0) for u in used),
        sum(u.get("output_tokens", 0) for u in used),
    )
    calls = [
        {"name": c["name"], "args": c["args"]}
        for m in messages
        if isinstance(m, AIMessage)
        for c in m.tool_calls
    ]
    text = messages[-1].text if isinstance(messages[-1], AIMessage) else ""
    reasons = grade(case, Outcome(reply=_plain_numbers(text), tool_calls=calls))
    return Run(messages, text, calls, reasons, tokens)


def _plain_numbers(text: str) -> str:
    """The reply with thousands separators taken out of numbers (21,000 and 21 000 read as 21000),
    so the checks can look for one spelling of each price."""
    out = []
    for i, ch in enumerate(text):
        between_digits = 0 < i < len(text) - 1 and text[i - 1].isdigit() and text[i + 1].isdigit()
        if ch in ",   " and between_digits:
            continue
        out.append(ch)
    return "".join(out)


# --- The measurement --------------------------------------------------------------------------------


def load_eval() -> list[Case]:
    return load_cases(CASES)


def status_of(passed: int, runs: int) -> str:
    return "pass" if passed == runs else "fail" if passed == 0 else "flaky"


def measure(
    config: Config, cases: list[Case], rec: Recording, live: Any = None
) -> tuple[dict[str, Any], dict[str, list[Run]], tuple[int, int]]:
    """Run every case RUNS times. Returns the summary, every run by case ID, and the tokens used."""
    jobs = [(c, k) for c in cases for k in range(RUNS)]
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        done = list(pool.map(lambda j: run_once(config, j[0], j[1], rec, live), jobs))
    runs: dict[str, list[Run]] = {}
    for (case, _), result in zip(jobs, done, strict=True):
        runs.setdefault(case.id, []).append(result)
    per_case = {}
    for case in cases:
        passed = sum(r.ok for r in runs[case.id])
        first_fail = next((r for r in runs[case.id] if not r.ok), None)
        per_case[case.id] = {
            "status": status_of(passed, RUNS),
            "passed": passed,
            "why": first_fail.reasons[0] if first_fail else "",
        }
    total_runs = RUNS * len(cases)
    passed_runs = sum(c["passed"] for c in per_case.values())
    passing = sum(c["status"] == "pass" for c in per_case.values())
    summary = {
        "cases_passing": passing,
        "cases": len(cases),
        "pass_rate": round(passing / len(cases), 4),
        "run_rate": round(passed_runs / total_runs, 4),
        "passed_runs": passed_runs,
        "runs": total_runs,
        "per_case": per_case,
    }
    tokens = (sum(r.tokens[0] for r in done), sum(r.tokens[1] for r in done))
    return summary, runs, tokens


def trace_lines(run: Run, limit: int = 600) -> list[str]:
    """One run as the proposer and the page read it: the message, each tool call and its result,
    and the reply."""
    lines = []
    for m in run.messages:
        if isinstance(m, SystemMessage):
            continue
        if isinstance(m, HumanMessage):
            lines.append(f"guest: {m.text}")
        elif isinstance(m, AIMessage):
            for c in m.tool_calls:
                lines.append(f"call: {c['name']}({json.dumps(c['args'], ensure_ascii=False)})")
            if m.text.strip():
                lines.append(f"reply: {' '.join(m.text.split())[:limit]}")
        elif isinstance(m, ToolMessage):
            lines.append(f"result: {' '.join(str(m.content).split())[:limit]}")
    return lines
