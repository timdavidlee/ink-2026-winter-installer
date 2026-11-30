"""Case files and checks: what a run must do to pass.

A case file is JSON Lines, one case per line: an `id`, the `input` (one message, or a list of
user turns), and a `check` (one check or a list; all must pass). Extra fields are kept in
`extra` for a lab's own use, for example `split` or `category`.

Check types:
    known_answer      {"type": "known_answer", "value": "95.90"}: the reply contains the value
    must_contain      {"type": "must_contain", "values": [...]}: the reply contains every value
    must_not_contain  {"type": "must_not_contain", "values": [...]}: the reply contains none
    expected_tool     {"type": "expected_tool", "tools": [...]}: the first tool call is one of these
    tool_called       {"type": "tool_called", "tool": "...", "called": true, "args": {...}}:
                      the tool was (or was not) called, with these arguments if given
    expected_move     {"type": "expected_move", "value": "handoff", "field": "move"}: the typed
                      reply's field has this value
    keyed_finding     {"type": "keyed_finding", "file": "...", "lines": [10, 14]}: a typed finding
                      names this file and a line in this range
    no_expected_answer  {"type": "no_expected_answer", "classes": {"approve": [...], ...}}
                      or {"type": "no_expected_answer", "field": "decision"}: there is no right
                      answer, so the check always passes; it sorts each run's reply into a class
                      (the one class whose phrases appear, or the typed reply's field), and the
                      summary flags the case "inconsistent" when its runs land in different
                      classes. A reply that matches no class, or more than one, is "unclassified".
                      Give a case one no_expected_answer check at most; only the first is read
Text checks ignore case and repeated spaces.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Case:
    id: str
    input: str | list[str]
    check: list[dict[str, Any]]
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def turns(self) -> list[str]:
        return [self.input] if isinstance(self.input, str) else list(self.input)


@dataclass
class Outcome:
    """What one run produced, as the checks see it."""

    reply: str
    tool_calls: list[dict[str, Any]]  # every call in order: {"name", "args"}
    structured: Any = None  # a typed final reply, if the agent has one


def load_cases(path: Path) -> list[Case]:
    """Read a case file."""
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        checks = row.pop("check")
        cases.append(
            Case(
                id=row.pop("id"),
                input=row.pop("input"),
                check=checks if isinstance(checks, list) else [checks],
                extra=row,
            )
        )
    return cases


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def _field(structured: Any, name: str) -> Any:
    if structured is None:
        return None
    if isinstance(structured, dict):
        return structured.get(name)
    return getattr(structured, name, None)


UNCLASSIFIED = "unclassified"


def classify(check: dict[str, Any], outcome: Outcome) -> str:
    """Return the class of one run's reply for a no_expected_answer check."""
    if "field" in check:
        got = _field(outcome.structured, check["field"])
        got = getattr(got, "value", got)
        return UNCLASSIFIED if got is None else str(got)
    reply = _norm(outcome.reply)
    hits = [
        label
        for label, phrases in check["classes"].items()
        if any(_norm(p) in reply for p in phrases)
    ]
    return hits[0] if len(hits) == 1 else UNCLASSIFIED


def decision(case: Case, outcome: Outcome) -> str | None:
    """Return the run's class if the case has a no_expected_answer check, else None."""
    for check in case.check:
        if check["type"] == "no_expected_answer":
            return classify(check, outcome)
    return None


def run_check(check: dict[str, Any], outcome: Outcome) -> str | None:
    """Return None if the check passes, or a short reason why it failed."""
    kind = check["type"]
    reply = _norm(outcome.reply)
    if kind == "known_answer":
        value = str(check["value"])
        return None if _norm(value) in reply else f"answer {value!r} not in reply"
    if kind == "must_contain":
        missing = [v for v in check["values"] if _norm(v) not in reply]
        return f"missing {missing}" if missing else None
    if kind == "must_not_contain":
        found = [v for v in check["values"] if _norm(v) in reply]
        return f"contains {found}" if found else None
    if kind == "expected_tool":
        first = outcome.tool_calls[0]["name"] if outcome.tool_calls else None
        return None if first in check["tools"] else f"first tool {first!r}, wanted {check['tools']}"
    if kind == "tool_called":
        wanted = check.get("args", {})
        hits = [
            c
            for c in outcome.tool_calls
            if c["name"] == check["tool"] and all(c["args"].get(k) == v for k, v in wanted.items())
        ]
        if check.get("called", True):
            return None if hits else f"no call to {check['tool']} with {wanted}"
        return f"unwanted call to {check['tool']}" if hits else None
    if kind == "expected_move":
        got = _field(outcome.structured, check.get("field", "move"))
        got = getattr(got, "value", got)
        return None if got == check["value"] else f"move {got!r}, wanted {check['value']!r}"
    if kind == "keyed_finding":
        low, high = check["lines"]
        for finding in _field(outcome.structured, check.get("field", "findings")) or []:
            line = _field(finding, "line")
            if (
                _field(finding, "file") == check["file"]
                and line is not None
                and low <= line <= high
            ):
                return None
        return f"no finding in {check['file']} lines {low}-{high}"
    if kind == "no_expected_answer":
        return None  # nothing to fail; the class is read by decision() and the summary
    raise ValueError(f"unknown check type {kind!r}")


def grade(case: Case, outcome: Outcome) -> list[str]:
    """Return the reasons the case failed; an empty list means it passed."""
    return [reason for check in case.check if (reason := run_check(check, outcome))]
