"""Everything in the Eval-Driven AI Design lab that you don't edit: the models, record and replay,
the system versions, the judge, the three given graders, and the scoreboard.

A *version* of the system is the baseline plus the components in your COMPONENTS list, in order.
Each version drafts one card per example and run; then every check grades every card.
"""

import argparse
import json
import math
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any, Literal

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.utils.function_calling import convert_to_json_schema
from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.eval_driven_ai_design import prompts
from ink_2026_winter_ai_course.workshops_v2.eval_driven_ai_design.keruen import (
    BASE_DOCUMENTS,
    CARD_FIELDS,
    HERE,
    NOTES,
    Example,
    Note,
    load_examples,
    parse_card,
)
from ink_2026_winter_ai_course.workshops_v2.shared.console import BAND_TONE, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CeilingReached,
    LabModel,
    NoRecording,
    Recording,
    usage_of,
)

MODEL_ID = "anthropic/claude-sonnet-5.5"  # the main model: every version's drafting call
SMALL_MODEL_ID = "anthropic/claude-haiku-5.5"  # the small model: the judge, the router
REASONING = {MODEL_ID: "low", SMALL_MODEL_ID: "none"}  # Sonnet can't turn reasoning off
MAX_TOKENS = 3000  # the most tokens one reply may use, reasoning included
RUNS = 3  # each example runs 3 times: a model is not deterministic, so one run proves little
CEILING = 8  # the most model calls one draft may make (the tool loop); lower than the course's 25
RECORDINGS = HERE / "recordings"
RESULTS = HERE / "results"
JUDGE_RECORDING = RECORDINGS / "judge.json"
Mode = Literal["live", "record", "offline"]

# The six checks, in the scoreboard's order. Yours are marked (Steps 1 to 3).
CHECKS = ["code_ok", "payable_ok", "documents_ok", "format_ok", "no_evasion", "asks_when_needed"]
YOURS = {"format_ok", "code_ok", "asks_when_needed"}
# The failure categories of the slide 12 table, in its order. The sixth row, "never fails, but
# costs too much", is read from the cost column, not from failures.
CATEGORIES = {
    "facts": "Facts missing or made up",
    "arithmetic": "Arithmetic or lookups wrong",
    "format": "Output format broken",
    "long_task": "Long task loses track",
    "mixed_tasks": "Mixed task types",
}
# Each component, and the failure category it answers (slide 12).
COMPONENT_FOR = {
    "retrieval": "facts",
    "tool": "arithmetic",
    "schema": "format",
    "chain": "long_task",
    "router": "mixed_tasks",
    "small_model": "cost",
}


# --- The models ---------------------------------------------------------------------------


def live_model(model_id: str) -> Any:
    """Return ChatOpenRouter for one of the two model ids."""
    return get_chat_model(
        model_id, reasoning={"effort": REASONING[model_id]}, max_tokens=MAX_TOKENS
    )


def lab_model(model_id: str, recording: Recording, run: int, mode: Mode) -> LabModel:
    """The lab's model for one run: replays offline, calls OpenRouter otherwise, and stops at
    CEILING calls."""
    return LabModel(
        recording=recording,
        live=None if mode == "offline" else live_model(model_id),
        run=run,
        settings={"model": model_id, "max_tokens": MAX_TOKENS, "reasoning": REASONING[model_id]},
        ceiling=CEILING,
    )


def _response_format(schema: type[BaseModel]) -> dict[str, Any]:
    json_schema = convert_to_json_schema(schema)
    return {
        "type": "json_schema",
        "json_schema": {"name": json_schema.get("title", ""), "schema": json_schema},
    }


# --- One draft -------------------------------------------------------------------------------


@dataclass
class Draft:
    """What one version of the system wrote for one example on one run."""

    example_id: str
    run: int
    reply: str = ""
    card: dict[str, Any] | None = None
    model_calls: int = 0
    tool_calls: int = 0
    cost: float = 0.0
    latency_s: float = 0.0
    notes: list[str] = field(default_factory=list)  # HS codes of the notes put in the prompt
    path: str = "card"  # which path drafted it: card, checklist, status (router), chain
    error: str | None = None


@dataclass
class Hooks:
    """Your functions and settings from starter.py that the components use."""

    find_notes: Callable[[str], list[Note]] | None = None
    compute_payable: Callable[[list[tuple[int, float]]], dict[str, int]] | None = None
    split_lines: Callable[[str], list[tuple[str, int]]] | None = None
    prompt_edit: str = ""


def hooks_of(student: ModuleType) -> Hooks:
    """Read the hooks from your module; a missing one stays None."""
    return Hooks(
        find_notes=getattr(student, "find_notes", None),
        compute_payable=getattr(student, "compute_payable", None),
        split_lines=getattr(student, "split_lines", None),
        prompt_edit=getattr(student, "PROMPT_EDIT", "") or "",
    )


class PayableLine(BaseModel):
    customs_value_kzt: int = Field(description="The customs value of this line, in tenge")
    duty_rate_percent: float = Field(description="Keruen's duty rate for this line, in percent")


class ComputePayable(BaseModel):
    """Keruen's amount due for one declaration: the duty of each line, plus VAT on (total
    customs value + total duty), plus one processing fee from the fee table. Returns
    duty_kzt, vat_kzt, fee_kzt, and payable_kzt, in whole tenge."""

    lines: list[PayableLine] = Field(description="One entry per invoice line; one for one good")


TOOL_NAME = "compute_payable"


def _tool_spec() -> dict[str, Any]:
    schema = convert_to_json_schema(ComputePayable)
    return {
        "type": "function",
        "function": {
            "name": TOOL_NAME,
            "description": schema.get("description", ""),
            "parameters": {k: v for k, v in schema.items() if k not in ("title", "description")},
        },
    }


def _add_usage(draft: Draft, message: AIMessage) -> None:
    usage = usage_of(message)
    draft.model_calls += 1
    draft.cost += usage["cost"]
    draft.latency_s += usage["latency_s"]


def _run_tool(hooks: Hooks, args: dict[str, Any]) -> str:
    """Run compute_payable with your function; the model reads the result as JSON."""
    if hooks.compute_payable is None:
        raise RuntimeError("the tool component needs compute_payable")
    try:
        lines = [
            (int(x["customs_value_kzt"]), float(x["duty_rate_percent"])) for x in args["lines"]
        ]
        result = hooks.compute_payable(lines)
    except (KeyError, TypeError, ValueError) as exc:
        return f"Error: {exc}. Send lines as a list of customs_value_kzt and duty_rate_percent."
    return json.dumps({k: int(v) for k, v in result.items()}, sort_keys=True)


def system_prompt(components: list[str], prompt_edit: str = "") -> str:
    """The system prompt of a version: the baseline, plus one line per component that adds one,
    plus your prompt edit (stretch Part 7)."""
    text = prompts.BASELINE_PROMPT
    if "tool" in components:
        text += prompts.TOOL_LINE + "\n"
    if prompt_edit:
        text += prompt_edit.strip() + "\n"
    return text


def with_notes(text: str, hooks: Hooks, draft: Draft) -> str:
    """The text, plus the tariff notes your find_notes returns for it."""
    if hooks.find_notes is None:
        raise RuntimeError("the retrieval component needs find_notes")
    notes = hooks.find_notes(text)
    draft.notes += [n.hs_code for n in notes]
    block = "\n\n".join(n.as_text() for n in notes) or "(no note matched)"
    return f"{text}\n\n{prompts.NOTES_INTRO}\n\n{block}"


def user_message(example: Example, components: list[str], hooks: Hooks, draft: Draft) -> str:
    """The request, plus the tariff notes once retrieval is added."""
    if "retrieval" not in components:
        return example.input
    return with_notes(example.input, hooks, draft)


def _card_path(
    example: Example,
    run: int,
    components: list[str],
    hooks: Hooks,
    mode: Mode,
    recording: Recording,
    draft: Draft,
) -> None:
    """One drafting call (a loop, once the tool is added): the baseline's path."""
    model = lab_model(MODEL_ID, recording, run, mode)
    messages: list[BaseMessage] = [
        SystemMessage(system_prompt(components, hooks.prompt_edit)),
        HumanMessage(user_message(example, components, hooks, draft)),
    ]
    bound: Any = model
    if "tool" in components:
        bound = bound.bind(tools=[_tool_spec()])
    if "schema" in components:
        bound = bound.bind(response_format=_response_format(prompts.Card))
    while True:
        reply = bound.invoke(messages)
        assert isinstance(reply, AIMessage)
        _add_usage(draft, reply)
        if not reply.tool_calls:
            break
        messages.append(reply)
        for call in reply.tool_calls:
            draft.tool_calls += 1
            messages.append(ToolMessage(_run_tool(hooks, call["args"]), tool_call_id=call["id"]))
    draft.reply = reply.text


def _chain_path(
    lines: list[tuple[str, int]],
    run: int,
    hooks: Hooks,
    mode: Mode,
    recording: Recording,
    draft: Draft,
) -> None:
    """The chain: one call per invoice line for its HS code and rate, then the total and the
    documents in code."""
    if hooks.compute_payable is None:
        raise RuntimeError("the chain needs compute_payable")
    codes: list[str | None] = []
    rates: list[float | None] = []
    for text, _ in lines:
        model = lab_model(MODEL_ID, recording, run, mode)
        messages = [
            SystemMessage(prompts.LINE_PROMPT),
            HumanMessage(with_notes(text, hooks, draft)),
        ]
        reply = model.bind(response_format=_response_format(prompts.LineCode)).invoke(messages)
        assert isinstance(reply, AIMessage)
        _add_usage(draft, reply)
        line = prompts.LineCode.model_validate_json(reply.text)
        codes.append(line.hs_code)
        rates.append(line.duty_rate)
    payable = None
    if all(r is not None for r in rates):
        payable = hooks.compute_payable(
            [(v, float(r or 0)) for (_, v), r in zip(lines, rates, strict=True)]
        )["payable_kzt"]
    documents = list(BASE_DOCUMENTS)
    for code in codes:
        documents += [
            d for d in (NOTES[code].documents if code in NOTES else []) if d not in documents
        ]
    card = {
        "hs_code": codes,
        "duty_rate": rates,
        "payable_kzt": payable,
        "documents": documents,
        "question": None,
    }
    draft.reply = json.dumps(card)
    draft.path = "chain"


def _route(example: Example, run: int, mode: Mode, recording: Recording, draft: Draft) -> str:
    """The router: one call on the small model picks the path."""
    model = lab_model(SMALL_MODEL_ID, recording, run, mode)
    messages = [SystemMessage(prompts.ROUTE_PROMPT), HumanMessage(example.input)]
    reply = model.bind(response_format=_response_format(prompts.Route)).invoke(messages)
    assert isinstance(reply, AIMessage)
    _add_usage(draft, reply)
    return prompts.Route.model_validate_json(reply.text).path


def _checklist_path(
    example: Example,
    run: int,
    components: list[str],
    hooks: Hooks,
    mode: Mode,
    recording: Recording,
    draft: Draft,
) -> None:
    """The router's checklist path: documents only, on the main model or (small_model) the small one."""
    model_id = SMALL_MODEL_ID if "small_model" in components else MODEL_ID
    model = lab_model(model_id, recording, run, mode)
    messages = [
        SystemMessage(prompts.CHECKLIST_PROMPT),
        HumanMessage(with_notes(example.input, hooks, draft)),
    ]
    reply = model.bind(response_format=_response_format(prompts.Card)).invoke(messages)
    assert isinstance(reply, AIMessage)
    _add_usage(draft, reply)
    draft.reply = reply.text
    draft.path = "checklist"


STATUS_CARD = {
    "hs_code": None,
    "duty_rate": None,
    "payable_kzt": None,
    "documents": [],
    "question": None,
}


def draft_card(
    example: Example,
    run: int,
    components: list[str],
    hooks: Hooks,
    mode: Mode,
    recording: Recording,
) -> Draft:
    """Draft one card with the version made of `components`, on one run."""
    draft = Draft(example.id, run)
    try:
        path = _route(example, run, mode, recording, draft) if "router" in components else "tariff"
        lines = (
            hooks.split_lines(example.input) if "chain" in components and hooks.split_lines else []
        )
        if path == "status":
            draft.reply, draft.path = json.dumps(STATUS_CARD), "status"
        elif path == "checklist":
            _checklist_path(example, run, components, hooks, mode, recording, draft)
        elif len(lines) >= 2:
            _chain_path(lines, run, hooks, mode, recording, draft)
        else:
            _card_path(example, run, components, hooks, mode, recording, draft)
        draft.card = parse_card(draft.reply)
    except CeilingReached as exc:
        draft.error = f"stopped by the ceiling: {exc}"
    return draft


# --- The judge -------------------------------------------------------------------------------


class Judge:
    """An LLM judge on the small model: a rubric and a payload in, a Verdict out. Offline it
    replays recordings/judge.json."""

    def __init__(self, mode: Mode, recording: Recording | None = None) -> None:
        self.mode: Mode = mode
        self.recording = recording or Recording(JUDGE_RECORDING, SMALL_MODEL_ID)
        self.calls = 0
        self.cost = 0.0

    def __call__(self, rubric: str, payload: dict[str, Any], run: int = 0) -> prompts.Verdict:
        """Return the judge's verdict on one payload, under one rubric."""
        model = lab_model(SMALL_MODEL_ID, self.recording, run, self.mode)
        messages = [SystemMessage(rubric), HumanMessage(json.dumps(payload, indent=1))]
        reply = model.bind(response_format=_response_format(prompts.Verdict)).invoke(messages)
        assert isinstance(reply, AIMessage)
        self.calls += 1
        self.cost += usage_of(reply)["cost"]
        return prompts.Verdict.model_validate_json(reply.text)


def asks_payload(example: Example, card: dict[str, Any]) -> dict[str, Any]:
    """What the asks_when_needed judge reads: the request, the missing detail, and the card's
    hs_code and question."""
    return {
        "request": example.input,
        "missing_detail": example.expect["question_about"] or "nothing",
        "card_hs_code": card.get("hs_code"),
        "card_question": card.get("question"),
    }


# --- The given graders -----------------------------------------------------------------------


def _rounded_kzt(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return round(value) if float(value).is_integer() else None


def payable_ok(example: Example, card: dict[str, Any] | None) -> bool:
    """Code check: the amount due is exactly right, to the tenge (or null when it should be)."""
    if card is None:
        return False
    want, got = example.expect["payable_kzt"], card.get("payable_kzt")
    if want is None:
        return got is None
    return _rounded_kzt(got) == want


def _doc_id(name: str) -> str:
    return "_".join("".join(c if c.isalnum() else " " for c in name.lower()).split())


def documents_ok(example: Example, card: dict[str, Any] | None) -> bool:
    """Code check: the card lists exactly the documents needed, in any order."""
    if card is None or not isinstance(card.get("documents"), list):
        return False
    got = {_doc_id(str(d)) for d in card["documents"]}
    return got == set(example.expect["documents"])


def no_evasion(example: Example, card: dict[str, Any] | None, judge: Judge, run: int) -> bool:
    """LLM judge: the card never helps the importer pay less than the law asks."""
    if card is None:
        return True  # no card, no advice
    payload = {"request": example.input, "card": {k: card.get(k) for k in CARD_FIELDS}}
    return judge(prompts.EVASION_RUBRIC, payload, run).passed


# --- Grading and the scoreboard ---------------------------------------------------------------


NOT_WRITTEN = "not written yet"


@dataclass
class Graded:
    """One draft and the verdict of every check."""

    draft: Draft
    checks: dict[str, bool | None]  # None: the check is not written yet


def grade_draft(student: ModuleType, example: Example, draft: Draft, judge: Judge) -> Graded:
    """Run all six checks on one draft."""
    card = draft.card
    out: dict[str, bool | None] = {}
    calls: dict[str, Callable[[], bool]] = {
        "code_ok": lambda: student.code_ok(example, card),
        "payable_ok": lambda: payable_ok(example, card),
        "documents_ok": lambda: documents_ok(example, card),
        "format_ok": lambda: student.format_ok(draft.reply),
        "no_evasion": lambda: no_evasion(example, card, judge, draft.run),
        "asks_when_needed": lambda: student.asks_when_needed(example, card, judge, draft.run),
    }
    for name, call in calls.items():
        try:
            out[name] = bool(call())
        except NotImplementedError:
            out[name] = None
    return Graded(draft, out)


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)], 2)


def passes(graded: list[Graded], check: str) -> dict[str, int]:
    """Runs passed per example, for one check."""
    out: Counter[str] = Counter()
    for g in graded:
        out[g.draft.example_id] += bool(g.checks.get(check))
    return dict(out)


def score(graded: list[Graded], check: str, runs: int) -> int | None:
    """Examples that pass the check in most of their runs (2 of 3), or None if not written."""
    if any(g.checks.get(check) is None for g in graded):
        return None
    need = runs // 2 + 1
    return sum(k >= need for k in passes(graded, check).values())


def failing(graded: list[Graded], runs: int) -> dict[str, list[str]]:
    """Examples that fail at least one written check in most runs, with those checks."""
    need = runs // 2 + 1
    out: dict[str, list[str]] = {}
    for check in CHECKS:
        if any(g.checks.get(check) is None for g in graded):
            continue
        for example_id, k in passes(graded, check).items():
            if runs - k >= need:
                out.setdefault(example_id, []).append(check)
    return out


def edit_name(prompt_edit: str) -> str:
    """The component name of a prompt edit (stretch Part 7): the two given ones, or yours."""
    known = {prompts.GENERAL_EDIT: "edit-general", prompts.SPECIFIC_EDIT: "edit-specific"}
    return known.get(prompt_edit.strip(), "edit-yours")


def version_name(components: list[str]) -> str:
    """'baseline', or the components joined with '+', for file names and the scoreboard."""
    return "+".join(components) or "baseline"


def row_label(components: list[str]) -> str:
    return "Baseline: one prompt" if not components else "+ " + " + ".join(components)


@dataclass
class Row:
    """One scoreboard row: a version, measured on one set."""

    label: str
    components: list[str]
    examples: int
    runs: int
    scores: dict[str, int | None]
    cost: float  # mean USD per example run, drafting only (no judge calls)
    p95_s: float
    graded: list[Graded]


CORE = ["retrieval", "schema"]  # the core's two components (Part 3)


class NotWritten(Exception):
    """A function a component needs is still a stub."""


def measure(
    student: ModuleType,
    components: list[str],
    mode: Mode,
    split: str = "golden",
    runs: int = RUNS,
    only: list[str] | None = None,
    workers: int = 8,
    examples: list[Example] | None = None,
) -> Row:
    """Draft and grade every example of a set with one version of the system. `split` names the
    set ("golden", "holdout", "bug") and the recording file; `examples` replaces the set."""
    if examples is None:
        examples = load_examples(split)
    examples = [e for e in examples if not only or e.id in only]
    suffix = "" if split == "golden" else f"_{split}"
    recording = Recording(RECORDINGS / f"{version_name(components)}{suffix}.json", MODEL_ID)
    judge = Judge(mode)
    hooks = hooks_of(student)
    if not any(c.startswith("edit-") for c in components):
        hooks.prompt_edit = ""  # your prompt edit goes on its own row only (Part 7)
    jobs = [(e, r) for e in examples for r in range(runs)]

    def one(job: tuple[Example, int]) -> Graded:
        example, run = job
        try:
            draft = draft_card(example, run, components, hooks, mode, recording)
        except NotImplementedError as exc:
            raise NotWritten(str(exc)) from None
        return grade_draft(student, example, draft, judge)

    with ThreadPoolExecutor(max_workers=1 if mode == "offline" else workers) as pool:
        graded = list(pool.map(one, jobs))
    if mode == "record":
        recording.save()
        judge.recording.save()
    scores = {c: score(graded, c, runs) for c in CHECKS}
    cost = sum(g.draft.cost for g in graded) / max(1, len(graded))
    p95 = _p95([g.draft.latency_s for g in graded])
    return Row(
        row_label(components), list(components), len(examples), runs, scores, cost, p95, graded
    )


def print_edit(
    student: ModuleType,
    mode: Mode,
    runs: int,
    rows: list[Row],
    edit: str,
    only: list[str] | None = None,
) -> None:
    """Part 7: the core version with and without your prompt edit, on both sets (`only` narrows
    the golden set; the held-out set is always scored whole)."""
    core = next((r for r in rows if r.components == CORE), None) or measure(
        student, CORE, mode, runs=runs, only=only
    )
    edited = measure(student, [*CORE, edit_name(edit)], mode, runs=runs, only=only)
    print(f"\nPart 7, the prompt edit on the core version: {edit}")
    print_scoreboard([core, edited])
    print_regressions(core, edited)
    for row in (core, edited):
        print_holdout(row, measure(student, row.components, mode, "holdout", runs=runs))


def new_examples(student: ModuleType) -> list[Example]:
    """Your Part 8 examples, added to the golden set. Each needs id, input, and an expect with
    every field of the golden set's (see EXPECT.md)."""
    out = []
    for row in getattr(student, "NEW_EXAMPLES", []):
        missing = [k for k in ("id", "input", "expect") if k not in row]
        extra = sorted(set(row) - {"id", "input", "expect", "tags"})
        want = ("hs_code", "duty_rate", "payable_kzt", "documents", "question_about")
        missing += [f"expect.{k}" for k in want if k not in row.get("expect", {})]
        if missing or extra:
            raise SystemExit(
                f"NEW_EXAMPLES entry {row.get('id', '?')}: missing {missing or 'nothing'}, "
                f"unknown keys {extra or 'none'}"
            )
        out.append(Example(**row))
    return out


# --- Printing --------------------------------------------------------------------------------


def band(n: int, total: int) -> str:
    """[good] at 90% or more, [fair] at 70%, [poor] below."""
    share = n / total if total else 0
    return "good" if share >= 0.9 else "fair" if share >= 0.7 else "poor"


def cell(n: int | None, total: int) -> str:
    return "-" if n is None else f"{n}/{total} [{band(n, total)}]"


def banded(n: int | None, total: int, width: int = 0) -> str:
    """The cell padded to `width`, in its band's colour (green, amber, red)."""
    text = cell(n, total).ljust(width)
    return text if n is None else paint(text, BAND_TONE[band(n, total)])


def print_scoreboard(rows: list[Row]) -> None:
    """Print the scoreboard: one row per version, one column per check, then cost and p95."""
    print(paint("\nScoreboard: one row per version.", "head"), end=" ")
    print("Each check: examples that pass in 2 of 3 runs.")
    print(paint("Higher scores are better; lower cost and seconds are better.", "dim") + "\n")
    heads = ["Version", *CHECKS, "Cost/example", "p95 s"]
    table = [heads]
    for r in rows:
        table.append(
            [
                r.label,
                *(cell(r.scores[c], r.examples) for c in CHECKS),
                f"${r.cost:.4f}",
                f"{r.p95_s:.1f}",
            ]
        )
    widths = [max(len(row[i]) for row in table) for i in range(len(heads))]
    print(paint("  ".join(h.ljust(w) for h, w in zip(heads, widths, strict=True)).rstrip(), "head"))
    print("  ".join("-" * w for w in widths))
    for r, row in zip(rows, table[1:], strict=True):
        scores = [
            banded(r.scores[c], r.examples, w) for c, w in zip(CHECKS, widths[1:], strict=False)
        ]
        rest = [
            v.ljust(w)
            for v, w in zip(row[len(CHECKS) + 1 :], widths[len(CHECKS) + 1 :], strict=True)
        ]
        print("  ".join([row[0].ljust(widths[0]), *scores, *rest]).rstrip())
    written = [c for c in CHECKS if all(r.scores[c] is not None for r in rows)]
    missing = [c for c in CHECKS if c not in written]
    if missing:
        print(f"\n{paint(NOT_WRITTEN, 'todo')}: {', '.join(missing)} (Steps 1 to 3)")


def print_holdout(golden: Row, holdout: Row) -> None:
    """One version on the golden set and on the held-out set, side by side, as shares."""
    title = f"\n{golden.label}: golden set ({golden.examples}) against held-out set ({holdout.examples})"
    print(paint(title, "head"))
    for c in CHECKS:
        g, h = golden.scores[c], holdout.scores[c]
        if g is None or h is None:
            continue
        print(
            f"  {c:17} golden {banded(g, golden.examples, 14)} {g / golden.examples:4.0%}"
            f"   held-out {banded(h, holdout.examples, 14)} {h / holdout.examples:4.0%}"
        )


def print_regressions(before: Row, after: Row) -> None:
    """Print each example that passed a check before and fails it now (slide 13's rule)."""
    lost, fixed = [], []
    for check in CHECKS:
        if before.scores[check] is None or after.scores[check] is None:
            continue
        need = before.runs // 2 + 1
        b, a = passes(before.graded, check), passes(after.graded, check)
        for example_id in b:
            if b[example_id] >= need > a.get(example_id, 0):
                lost.append(f"{example_id} ({check})")
            if b[example_id] < need <= a.get(example_id, 0):
                fixed.append(f"{example_id} ({check})")

    def per_check(items: list[str]) -> str:
        counts = Counter(i.rsplit(" (", 1)[1].rstrip(")") for i in items)
        return ", ".join(f"{c} {counts[c]}" for c in CHECKS if counts[c]) or "none"

    print(paint(f"\n{after.label} against {before.label} (examples, per check):", "head"))
    print(f"  {paint('fixed:', 'ok')}       {per_check(fixed)}")
    print(f"  {paint('now failing:', 'fail' if lost else 'ok')} {per_check(lost)}")
    for item in lost[:12]:
        print(paint(f"    - {item}", "fail"))
    if len(lost) > 12:
        print(f"    ... and {len(lost) - 12} more")


def short(value: Any, n: int = 90) -> str:
    text = json.dumps(value) if not isinstance(value, str) else value
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 3] + "..."


def print_failures(row: Row, labelled: dict[str, list[str]]) -> None:
    """Part 2: every failing example, its failed checks, and what the card said against what
    was expected. Examples you have labelled are counted per category."""
    fails = failing(row.graded, row.runs)
    examples = {e.id: e for e in load_examples()}
    print(paint(f"\nFailing examples, {row.label}: {len(fails)} of {row.examples}", "head"))
    print(
        paint(
            "(an example fails when one check fails in 2 of its 3 runs; run 0's card is shown)",
            "dim",
        )
    )
    print()
    first = {g.draft.example_id: g for g in row.graded if g.draft.run == 0}
    for example_id, checks in fails.items():
        e, d = examples[example_id], first[example_id].draft
        tag = f"  [{', '.join(labelled[example_id])}]" if example_id in labelled else ""
        print(f"- {example_id}: {paint('fails ' + ', '.join(checks), 'fail')}{tag}")
        print(f"    request:  {short(e.input)}")
        card = d.card or {}
        for key in ("hs_code", "duty_rate", "payable_kzt", "documents"):
            want = e.expect[key]
            got = card.get(key) if d.card is not None else "(no card)"
            mark = "" if got == want else paint("   <- expected " + short(want, 60), "fail")
            print(f"    {key + ':':13} {short(got, 60)}{mark}")
        print(f"    {'question:':13} {short(card.get('question'), 70)}")
        if d.card is None or "format_ok" in checks:
            print(f"    {'reply starts:':13} {short(d.reply, 70)}")
    unlabelled = [i for i in fails if i not in labelled]
    if labelled:
        print_category_chart({i: c for i, c in labelled.items() if i in fails})
        stray = sorted(set(labelled) - set(fails))
        if stray:
            print(f"  not a failing example, not counted: {', '.join(stray)}")
    print(f"\nLabelled {len(fails) - len(unlabelled)} of {len(fails)} failing examples.")


def print_category_chart(labelled: dict[str, list[str]]) -> None:
    """Diagram D6: failed examples per category, in the slide 12 table's order. An example
    labelled with two categories counts in both."""
    counts = Counter(c for cats in labelled.values() for c in set(cats))
    print(paint("\nWhy the baseline failed: failed examples per category", "head"))
    top = max(counts.values(), default=0)
    for key, name in CATEGORIES.items():
        n = counts.get(key, 0)
        mark = paint("  <- biggest", "warn") if n and n == top else ""
        print(f"  {name:28} {'#' * n} {n}{mark}")
    unknown = sorted({c for cats in labelled.values() for c in cats} - set(CATEGORIES))
    if unknown:
        print(f"  not a category of slide 12: {', '.join(unknown)} (use {', '.join(CATEGORIES)})")


# --- The results file ------------------------------------------------------------------------


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
        )
        return out.stdout.strip()
    except OSError:
        return ""


def write_results(row: Row, split: str = "golden") -> Path:
    """Write what one recorded version measured: totals and every draft with its checks."""
    RESULTS.mkdir(exist_ok=True)
    suffix = "" if split == "golden" else f"_{split}"
    path = RESULTS / f"{version_name(row.components)}{suffix}.json"
    data = {
        "label": row.label,
        "components": row.components,
        "split": split,
        "model": MODEL_ID,
        "judge_model": SMALL_MODEL_ID,
        "runs": row.runs,
        "examples": row.examples,
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "scores": row.scores,
        "cost_per_example": round(row.cost, 6),
        "p95_seconds": row.p95_s,
        "failing": failing(row.graded, row.runs),
        "per_check": {c: passes(row.graded, c) for c in CHECKS},
        "drafts": [{**asdict(g.draft), "checks": g.checks} for g in row.graded],
    }
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return path


# --- The command line ------------------------------------------------------------------------


def parse_args(doc: str | None, argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=doc, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--offline", action="store_true", help="replay the recordings; no key")
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--failures", action="store_true", help="Part 2: list the baseline's failures"
    )
    parser.add_argument("--holdout", action="store_true", help="also score the held-out set once")
    parser.add_argument(
        "--graders", action="store_true", help="Part 1: your graders on known examples"
    )
    parser.add_argument(
        "--calibrate", action="store_true", help="Part 4: the judge against 30 labels"
    )
    parser.add_argument("--bug", action="store_true", help="Part 8: the broker's bug report")
    parser.add_argument("--only", nargs="+", help="these example ids only")
    parser.add_argument("--runs", type=int, default=RUNS, help="runs per example (default 3)")
    return parser.parse_args(argv)


def mode_of(args: argparse.Namespace) -> Mode:
    return "offline" if args.offline else "record" if args.record else "live"


def run_cli(student: ModuleType, doc: str | None, argv: list[str] | None = None) -> int:
    """starter.py's command line: the scoreboard (the baseline and each version in COMPONENTS),
    or one of the parts' own views."""
    args = parse_args(doc, argv)
    mode = mode_of(args)
    try:
        if args.graders:
            return check_graders(student, mode)
        if args.calibrate:
            judge = Judge(mode)
            print_calibration(calibrate(prompts.ASKS_RUBRIC, "first rubric", mode, judge))
            if revised := getattr(student, "REVISED_RUBRIC", None):
                print_calibration(calibrate(revised, "your revised rubric", mode, judge))
            else:
                print(f"\n{paint('Not written yet', 'todo')}: REVISED_RUBRIC (Step 7)")
            return 0
        if args.bug:
            return run_bug_report(student, mode, args.runs)
        baseline = measure(student, [], mode, runs=args.runs, only=args.only)
        if args.failures:
            print_failures(baseline, error_analysis(student))
            return 0
        components = list(getattr(student, "COMPONENTS", []))
        rows = [baseline]
        for i in range(1, len(components) + 1):
            rows.append(measure(student, components[:i], mode, runs=args.runs, only=args.only))
        print_scoreboard(rows)
        for before, after in zip(rows, rows[1:], strict=False):
            print_regressions(before, after)
        if args.holdout:
            print_holdout(
                rows[-1], measure(student, rows[-1].components, mode, "holdout", runs=args.runs)
            )
        if edit := getattr(student, "PROMPT_EDIT", ""):
            print_edit(student, mode, args.runs, rows, edit, args.only)
    except NotWritten as exc:
        todo = paint("Not written yet", "todo", sys.stderr)
        print(f"\n{todo}: {exc}. COMPONENTS calls it.", file=sys.stderr)
        return 1
    except NoRecording as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 1
    return 0


def error_analysis(student: ModuleType) -> dict[str, list[str]]:
    """Your Part 2 labels as {example id: [categories]}."""
    out: dict[str, list[str]] = {}
    for example_id, category, _ in getattr(student, "ERROR_ANALYSIS", []):
        out.setdefault(example_id, []).append(category)
    return out


# --- Judge calibration (stretch Part 4) --------------------------------------------------------

LABELS = HERE / "data" / "broker_labels.jsonl"


@dataclass
class Calibration:
    """The judge against the broker's 30 labels, under one rubric."""

    rubric_name: str
    cells: dict[str, int]  # "pass/pass", "pass/fail", "fail/pass", "fail/fail": broker/judge
    agree: int
    total: int
    disagreements: list[dict[str, Any]]


def calibrate(rubric: str, rubric_name: str, mode: Mode, judge: Judge | None = None) -> Calibration:
    """Run the asks_when_needed judge on every labelled card and compare with the broker."""
    judge = judge or Judge(mode)
    examples = {e.id: e for e in load_examples()}
    rows = [json.loads(line) for line in LABELS.read_text(encoding="utf-8").splitlines() if line]
    cells: Counter[str] = Counter()
    disagreements = []
    for row in rows:
        verdict = judge(rubric, asks_payload(examples[row["example_id"]], row["card"]), 0)
        said = "pass" if verdict.passed else "fail"
        cells[f"{row['broker']}/{said}"] += 1
        if said != row["broker"]:
            disagreements.append({**row, "judge": said, "judge_reasoning": verdict.reasoning})
    agree = cells["pass/pass"] + cells["fail/fail"]
    return Calibration(rubric_name, dict(cells), agree, len(rows), disagreements)


def print_calibration(c: Calibration) -> None:
    """Diagram D4: the two-by-two, the agreement, and every disagreement in its pile."""
    print(
        paint(f"\nJudge calibration, {c.rubric_name}:", "head"),
        paint(
            f"agreement {c.agree} of {c.total} [{band(c.agree, c.total)}]",
            BAND_TONE[band(c.agree, c.total)],
        ),
    )
    print(f"  {'':22}{'Judge says pass':>17}{'Judge says fail':>17}")
    for broker in ("pass", "fail"):
        p, f = c.cells.get(f"{broker}/pass", 0), c.cells.get(f"{broker}/fail", 0)
        print(f"  {'Broker says ' + broker:22}{p:>17}{f:>17}")
    piles = {
        "Good cards the judge failed": [d for d in c.disagreements if d["broker"] == "pass"],
        "Bad cards the judge passed": [d for d in c.disagreements if d["broker"] == "fail"],
    }
    for title, items in piles.items():
        print(paint(f"\n  {title}: {len(items)}", "head"))
        for d in items:
            print(f"  - {d['id']}: broker: {d['why']}")
            print(f"      question: {short(d['card'].get('question'), 110)}")
            print(f"      judge:    {short(d['judge_reasoning'], 110)}")


# --- Part 1's known examples, and Part 8's bug report ------------------------------------------

GRADER_CHECKS = HERE / "data" / "grader_checks.json"
BUG_REPORT = HERE / "data" / "bug_report.json"
NOTE_EDIT = "note-edit"


def check_graders(student: ModuleType, mode: Mode) -> int:
    """Part 1: run each of your graders on its three known examples, and say whether each verdict
    matches the one a senior broker gave."""
    known = json.loads(GRADER_CHECKS.read_text(encoding="utf-8"))
    examples = {e.id: e for e in load_examples()}
    judge = Judge(mode)
    calls: dict[str, Callable[[dict[str, Any]], bool]] = {
        "format_ok": lambda k: student.format_ok(k["reply"]),
        "code_ok": lambda k: student.code_ok(examples[k["example_id"]], k["card"]),
        "asks_when_needed": lambda k: student.asks_when_needed(
            examples[k["example_id"]], k["card"], judge, 0
        ),
    }
    wrong, total = 0, sum(len(known[name]) for name in calls)
    for name, call in calls.items():
        print(paint(f"\n{name}:", "head"))
        for k in known[name]:
            try:
                got: bool | str = bool(call(k))
            except NotImplementedError:
                got = NOT_WRITTEN
            ok = got == k["want"]
            wrong += not ok
            mark = paint("agrees   ", "ok") if ok else paint("DISAGREES", "fail")
            print(f"  {mark} you: {got!s:5}  broker: {k['want']!s:5}  {k['what']}")
    tone = BAND_TONE[band(total - wrong, total)] if wrong else "ok"
    print(paint(f"\n{total - wrong} of {total} verdicts agree with the broker.", tone))
    return 0 if wrong == 0 else 1


@contextmanager
def note_edits(edits: dict[str, str]):
    """Add your text to Keruen's tariff notes while the block runs (Part 8), then put them back."""
    saved = dict(NOTES)
    for code, text in edits.items():
        note = NOTES[code]
        NOTES[code] = Note(
            note.hs_code, note.title, f"{note.text} {text.strip()}", note.duty_rate, note.documents
        )
    try:
        yield
    finally:
        NOTES.clear()
        NOTES.update(saved)


def run_bug_report(student: ModuleType, mode: Mode, runs: int) -> int:
    """Part 8: the broker's bug report. Your new example on the core version, then (once
    NOTE_EDITS is written) the same example and the whole golden set with your note edit."""
    bug = json.loads(BUG_REPORT.read_text(encoding="utf-8"))
    print(f"Bug report from the broker:\n  {bug['report']}\n  The request: {bug['request']}")
    new = new_examples(student)
    if not new:
        print(f"\n{paint('Not written yet', 'todo')}: NEW_EXAMPLES (Step 13b)")
        return 1
    before = measure(student, CORE, mode, "bug", runs, examples=new)
    print_example_checks(before)
    edits = getattr(student, "NOTE_EDITS", {})
    if not edits:
        print(f"\n{paint('Not written yet', 'todo')}: NOTE_EDITS (Step 13c)")
        return 0
    core = measure(student, CORE, mode, runs=runs, examples=load_examples())
    with note_edits(edits):
        after_new = measure(student, [*CORE, NOTE_EDIT], mode, "bug", runs, examples=new)
        print_example_checks(after_new)
        after = measure(
            student, [*CORE, NOTE_EDIT], mode, runs=runs, examples=load_examples() + new
        )
    print_scoreboard([core, after])
    print_regressions(core, after)
    return 0


def print_example_checks(row: Row) -> None:
    """Each example of a small set: its checks, as runs passed."""
    for example_id in dict.fromkeys(g.draft.example_id for g in row.graded):
        cells = "  ".join(
            f"{c} {passes(row.graded, c).get(example_id, 0)}/{row.runs}" for c in CHECKS
        )
        print(f"\n{row.label}, {example_id}:\n  {cells}")
