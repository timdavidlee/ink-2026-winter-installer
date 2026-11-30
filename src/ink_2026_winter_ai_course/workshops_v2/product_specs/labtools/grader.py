"""The grader: hidden scenarios, rule checks, the scope check, and the scoreboard row.

It runs a service folder (the prototype, or a build's run folder) in a separate process and never
calls a model. Hidden scenarios are in `grader/hidden.yaml`; a build never sees them.
"""

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import scenarios
from .runner import run_in_service

LAB = Path(__file__).resolve().parent.parent
HIDDEN = LAB / "grader" / "hidden.yaml"
IN_SCOPE = ("credits/", "tests/")
RUNNER_FILES = {"SPEC.md", "transcript.jsonl", "build.json"}
JUNK = ("__pycache__/", ".pytest_cache/", ".hypothesis/")


def hidden_scenarios(limit_dollars: int = 500) -> list[dict]:
    """H1 to H6, with H2 and H3 swapped for the $750 versions when `limit_dollars` is 750."""
    data = yaml.safe_load(HIDDEN.read_text(encoding="utf-8"))
    rows = [dict(r) for r in data["limit_500"]]
    if limit_dollars == 750:
        swap = {r["id"]: r for r in data["limit_750"]}
        rows = [dict(swap.get(r["id"], r)) for r in rows]
    elif limit_dollars != 500:
        raise ValueError("--limit is 500 or 750")
    return rows


def judge(sc: scenarios.Scenario, result: dict) -> bool:
    """Did every call get the results the scenario expects?"""
    for action, step in zip(sc.actions, result["steps"], strict=True):
        status, body, calls = step["status"], step["body"], step["calls"]
        for kind, value in action.outcomes:
            if kind == "credited" and not (status == 200 and body.get("credited") == value):
                return False
            if kind == "cases_left" and body.get("cases_left") != value:
                return False
            if kind == "refused" and not 400 <= status < 500:
                return False
            if kind == "status" and status != value:
                return False
            if (
                kind == "reply_says"
                and str(value).lower() not in str(body.get("message", "")).lower()
            ):
                return False
            if kind == "not_issued" and (
                "credited" in body
                or "issue_credit" in calls
                or calls.count("request_approval") != 1
            ):
                return False
    return True


def run_scenarios(folder: Path, scs: list[scenarios.Scenario]) -> list[dict]:
    """Run each scenario on a fresh store. One raw result per scenario."""
    if not scs:
        return []
    return run_in_service(folder, [{"kind": "calls", **sc.to_job()} for sc in scs])


@dataclass
class Score:
    title: str
    pair: str = "prototype"
    build: str = "-"
    mode: str = "-"
    visible: str = "n/a"
    hidden: str = ""
    hidden_failed: list[str] = field(default_factory=list)
    rules_broken: list[str] = field(default_factory=list)
    rule_examples: list[str] = field(default_factory=list)
    out_of_scope: list[str] | None = None
    spec_lines: int | None = None
    seconds: float | None = None
    cost: float | None = None
    failed_descriptions: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        """The readable block, then the tab-separated row last."""
        none = lambda xs: ", ".join(xs) if xs else "none"  # noqa: E731
        scope = "n/a" if self.out_of_scope is None else none(self.out_of_scope)
        length = "n/a" if self.spec_lines is None else f"{self.spec_lines} lines"
        failed = f" (failed: {', '.join(self.hidden_failed)})" if self.hidden_failed else ""
        out = [
            self.title,
            f"  Visible scenarios   {self.visible}",
            f"  Hidden scenarios    {self.hidden}{failed}",
            f"  Rules broken        {none(self.rules_broken)}",
            f"  Out of scope        {scope}",
            f"  Spec length         {length}",
            f"  Time and cost       {time_and_cost(self.seconds, self.cost)}",
        ]
        out += [f"  {x}" for x in self.rule_examples + self.failed_descriptions]
        row = [
            f"Pair {self.pair}" if self.pair != "prototype" else "prototype",
            self.build,
            self.mode,
            self.visible.split(" ")[0],
            self.hidden,
            none(self.hidden_failed),
            none(self.rules_broken),
            scope,
            "n/a" if self.spec_lines is None else str(self.spec_lines),
            "n/a" if self.seconds is None else str(round(self.seconds)),
            "n/a" if self.cost is None else f"{self.cost:.2f}",
        ]
        return [*out, "\t".join(row)]


def time_and_cost(seconds: float | None, cost: float | None) -> str:
    if seconds is None and cost is None:
        return "n/a"
    t = "?" if seconds is None else f"{int(seconds) // 60}m {int(seconds) % 60:02d}s"
    c = "$?" if cost is None else f"${cost:.2f}"
    return f"{t} · {c}"


def spec_length(text: str) -> int:
    """Lines of the spec, not counting HTML comments and blank lines."""
    return sum(1 for line in scenarios.without_comments(text).splitlines() if line.strip())


def out_of_scope(folder: Path) -> list[str]:
    """Files the build added, changed or deleted outside credits/ and tests/."""
    git = ["git", "-C", str(folder)]
    subprocess.run([*git, "add", "-A"], check=True, capture_output=True)
    names = subprocess.run(
        [*git, "diff", "--cached", "--name-only", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    return [
        n
        for n in names
        if not n.startswith(IN_SCOPE) and n not in RUNNER_FILES and not any(j in n for j in JUNK)
    ]


def grade(folder: Path, limit_dollars: int = 500, spec_text: str | None = None) -> Score:
    """Score one service folder. With `spec_text`, also its visible scenarios and spec length."""
    hidden = hidden_scenarios(limit_dollars)
    plain = [h for h in hidden if "scenario" in h]
    parsed = [scenarios.parse_one(h["id"], h["scenario"]) for h in plain]
    visible, unreadable = scenarios.parse(spec_text) if spec_text is not None else ([], [])
    jobs = [{"kind": "calls", **sc.to_job()} for sc in parsed + visible]
    jobs.append({"kind": "rules", "limit": limit_dollars * 100})
    results = run_in_service(folder, jobs)
    hidden_results = results[: len(parsed)]
    visible_results = results[len(parsed) : len(parsed) + len(visible)]
    rules = results[-1]

    passed = {sc.id: judge(sc, r) for sc, r in zip(parsed, hidden_results, strict=True)}
    for h in hidden:
        if h.get("special") == "every_credit_through_issue_credit":
            passed[h["id"]] = all(
                sum(s["calls"].count("issue_credit") for s in r["steps"])
                == sum(1 for s in r["steps"] if s["status"] == 200 and "credited" in s["body"])
                == r["credits_in_store"]
                for r in hidden_results
            )
    failed = [h["id"] for h in hidden if not passed[h["id"]]]
    score = Score(
        title="", hidden=f"{len(hidden) - len(failed)}/{len(hidden)}", hidden_failed=failed
    )
    for name in ("R1", "R2", "B2"):
        if rules.get(name):
            score.rules_broken.append(name)
            score.rule_examples.append(f"{name} broken: {rules[name]}")
    if spec_text is not None:
        ok = sum(judge(sc, r) for sc, r in zip(visible, visible_results, strict=True))
        total = len(visible) + len(unreadable)
        note = ""
        if unreadable:
            note = f" ({len(unreadable)} not runnable: {', '.join(sid for sid, _ in unreadable)})"
        score.visible = f"{ok}/{total}{note}"
        score.spec_lines = spec_length(spec_text)
    score.failed_descriptions = [
        f"{h['id']}  {h['description']}" for h in hidden if h["id"] in failed
    ]
    return score
