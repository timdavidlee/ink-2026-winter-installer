"""AI Code Review lab, stretch parts: fix the repo, plan and implementation, focused reviewers,
split verdicts, and a reviewer with repo tools. Run from the lab folder:

    uv run lab code_review stretch.py lint --pr 2 --offline         # Part 2: what the linter already finds
    uv run lab code_review stretch.py conventions --pr 2 --offline  # Part 2: conventions file and rule
    uv run lab code_review stretch.py conventions --pr 0 --offline  # Part 2: the clean PR again
    uv run lab code_review stretch.py plan --pr 3 --offline         # Part 3: plan pass, implementation pass
    uv run lab code_review stretch.py focused --pr 4 --offline      # Part 4: three focused passes, merged
    uv run lab code_review stretch.py focused --pr 0 --offline      # Part 4: their noise on the clean PR
    uv run lab code_review stretch.py roles --pr 4 --offline        # Part 4: with and without a role line
    uv run lab code_review stretch.py split --pr 6 --offline        # Part 6: size check and split verdicts
    uv run lab code_review stretch.py rereview --pr 6 --offline     # Part 6: scoped re-review of the fixes
    uv run lab code_review stretch.py tools --pr 7 --offline        # Part 7: a reviewer with repo tools

The finished core (the context block, vote, verify) comes from the checkpoint that starts the
stretch, so this file works whatever state starter.py is in. Yours: the parts marked TODO.
"""

import sys
from typing import Literal

from langchain.agents import create_agent  # noqa: F401
from langchain.agents.middleware import ModelCallLimitMiddleware  # noqa: F401
from langchain.agents.structured_output import ProviderStrategy  # noqa: F401
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from pydantic import BaseModel

from ink_2026_winter_ai_course.workshops_v2.code_review import _stretch_plumbing as sp
from ink_2026_winter_ai_course.workshops_v2.code_review import prs
from ink_2026_winter_ai_course.workshops_v2.code_review._plumbing import (
    BASELINE_PROMPT,  # noqa: F401
    CEILING,  # noqa: F401
    NEAR,  # noqa: F401
    ContextFinding,
    ContextReview,
    Review,
    lint,
    load_card,
    similar,  # noqa: F401
)
from ink_2026_winter_ai_course.workshops_v2.code_review.checkpoints.step_8 import (
    CONTEXT_RULE,
    REVIEW_PROMPT,
    ReviewContext,
    render_context,
)

# Part 2: fix the repo, not the PR.

# >>> LINT_EXTEND: list[str] = []  # TODO Part 2: the linter rules to add
LINT_EXTEND = ["N"]  # pep8-naming: snake_case functions and variables, so the linter says it
# <<<

# >>> CONVENTIONS = ""  # TODO Part 2: the conventions file
CONVENTIONS = """# payments-service conventions

Decisions the team has made. A review does not flag these. Rules a linter checks are not here:
ruff runs in CI before any review.

- Currencies follow ISO 4217 minor units: KZT, USD, EUR and UZS all have 2 decimal places.
- Money math uses Decimal with the default context; that is precise enough for our amounts.
- Business numbers such as the FX markup are module-level constants.
- FX quotes include our markup in the rate the card holder sees: rate * (1 + markup). This is
  intended: the markup is our revenue. A quote is not stored; expires_in tells the checkout page
  when to ask again.
- Handlers are plain def functions. FastAPI runs them in a thread pool, so a blocking HTTP call
  in a handler is fine.
- A first version of an endpoint ships with a happy-path test. Edge cases get a test when they
  are fixed.
"""
# <<<

# >>> LINTER_RULE = ""  # TODO Part 2: the prompt rule
LINTER_RULE = (
    " The linter (ruff) already ran, and its findings are listed: do not repeat them, and do not "
    "comment on anything a linter checks. The conventions file lists decisions the team has "
    "made. Check every finding against it before you report it: if the file says the thing is "
    "decided or intended, leave the finding out. Leave out a finding with no defect."
)
# <<<


def conventions_messages(pr: int, card: str | None = None) -> list:
    """The reviewer so far, plus the conventions file and the linter's output."""
    ctx = ReviewContext(**load_card(pr, card))
    linted = "\n".join(lint(pr, LINT_EXTEND)) or "(no findings)"
    return [
        SystemMessage(REVIEW_PROMPT + CONTEXT_RULE + LINTER_RULE),
        HumanMessage(
            f"Conventions file:\n{CONVENTIONS}\n{render_context(ctx)}\n\n"
            f"Linter:\n{linted}\n\nDiff:\n{prs.diff(pr)}"
        ),
    ]


# Part 3: review the plan and the implementation separately.

# >>> PLAN_PROMPT = ""  # TODO Part 3: the plan pass's prompt
PLAN_PROMPT = (
    "You review the plan of a pull request for payments-service, the payments API of Tulpar "
    "Pay, before its code. You get the ticket, the PR description, the context card, and the "
    "list of changed files, but not the diff. Is this the right approach for this service, and "
    "what must be true for it to work? Report each problem as a finding on the file it concerns, "
    "at line 1, with a concrete state that makes it go wrong. An empty or vague description is "
    "itself a finding. The verdict is request_changes if any finding is blocking."
)
# <<<

# >>> IMPL_RULE = ""  # TODO Part 3: the implementation pass's rule
IMPL_RULE = (
    " You also get the plan: the ticket and the PR description. Check that the diff does what "
    "the plan says, all of it, and nothing else: a change the plan does not mention is a finding."
)
# <<<


def plan_text(pr: int) -> str:
    return (
        f"Ticket:\n{prs.pull_file(pr, 'ticket.md')}\n"
        f"PR description:\n{prs.pull_file(pr, 'description.md')}"
    )


def plan_messages(pr: int) -> list:
    """Pass A: the plan. Ticket, description, context, the list of files. No diff."""
    # >>> raise NotImplementedError("Part 3: write plan_messages")
    ctx = ReviewContext(**load_card(pr))
    files = "\n".join(prs.changed_files(pr))
    return [
        SystemMessage(PLAN_PROMPT + CONTEXT_RULE),
        HumanMessage(f"{plan_text(pr)}\n{render_context(ctx)}\n\nChanged files:\n{files}"),
    ]
    # <<<


def impl_messages(pr: int) -> list:
    """Pass B: the implementation. The reviewer so far, plus the plan."""
    # >>> raise NotImplementedError("Part 3: write impl_messages")
    system, human = conventions_messages(pr)
    return [
        SystemMessage(system.text + IMPL_RULE),
        HumanMessage(f"{plan_text(pr)}\n{human.text}"),
    ]
    # <<<


# Part 4: focused reviewers.

# >>> FOCUS: dict[str, str] = {}  # TODO Part 4: one focus list per pass
FOCUS = {
    "access": (
        "Look only at access control: who may call this code, and on whose data. "
        "Ignore everything else."
    ),
    "failure": (
        "Look only at failure behavior: a slow or failing provider, a timeout, a retried or "
        "repeated request. Ignore everything else."
    ),
    "maintainability": (
        "Look only at maintainability: tests, naming, structure, duplication. "
        "Ignore everything else."
    ),
}
# <<<
ROLES = {
    "access": "You are a security engineer.",
    "failure": "You are the on-call engineer for this service.",
    "maintainability": "You are the maintainer of this codebase.",
}


def focused_messages(pr: int, focus: str, role: bool = False) -> list:
    """The implementation pass told what to look for and what to ignore, with or without a
    role sentence before the focus list."""
    # >>> raise NotImplementedError("Part 4: write focused_messages")
    system, human = impl_messages(pr)
    who = f" {ROLES[focus]}" if role else ""
    return [SystemMessage(f"{system.text}{who} {FOCUS[focus]}"), human]
    # <<<


def merge(passes: dict[str, ContextReview | None]) -> list[tuple[str, ContextFinding]]:
    """Every pass's findings, tagged with the pass, without the ones another pass already
    reported (same file, a line within NEAR, a similar claim)."""
    # >>> raise NotImplementedError("Part 4: write merge")
    kept: list[tuple[str, ContextFinding]] = []
    for name, review in passes.items():
        for f in review.findings if review else []:
            same = any(
                f.file == g.file and abs(f.line - g.line) <= NEAR and similar(f, g) for _, g in kept
            )
            if not same:
                kept.append((name, f))
    return kept
    # <<<


# Part 6: scoped re-review, and two more verdicts.

MAX_CHANGED_LINES = 400


class SplitReview(BaseModel):
    findings: list[ContextFinding]
    # >>> verdict: Literal["approve", "request_changes"]  # TODO Part 6: two more verdicts
    verdict: Literal["approve", "approve_with_followups", "request_changes", "split_first"]
    proposed_split: list[str]  # split_first only: one line per smaller PR
    # <<<


# >>> SPLIT_RULE = ""  # TODO Part 6: when to use the new verdicts
SPLIT_RULE = (
    " Two more verdicts. approve_with_followups: nothing is blocking, and the should_fix findings "
    "become follow-up tickets. split_first: the PR mixes changes that should be reviewed apart "
    "(a rename, a dependency bump, a behavior change); list the smaller PRs in proposed_split, "
    "one line each, and report only blocking findings. proposed_split is empty otherwise."
)
# <<<


def changed_lines(pr: int) -> int:
    """Added plus removed lines in PR n's diff."""
    return sum(
        1
        for line in prs.raw_diff(
            prs.PRS[pr].branch, prs.PRS[pr].base, prs.ensure_repo()
        ).splitlines()
        if line[:1] in "+-" and not line.startswith(("+++", "---"))
    )


def size_check(pr: int) -> SplitReview | None:
    """In code, before any model call: a PR over MAX_CHANGED_LINES is split_first."""
    # >>> raise NotImplementedError("Part 6: write size_check")
    n = changed_lines(pr)
    if n <= MAX_CHANGED_LINES:
        return None
    return SplitReview(
        findings=[],
        verdict="split_first",
        proposed_split=[f"{n} changed lines is more than {MAX_CHANGED_LINES}: split it first"],
    )
    # <<<


SPLIT_ASK = (
    " The size check in code found this PR too big to review as one unit: answer split_first, "
    "and propose the split."
)


def split_messages(pr: int, too_big: bool = False) -> list:
    """The reviewer with the new verdicts; told to propose a split when the size check fired."""
    system, human = conventions_messages(pr)
    return [SystemMessage(system.text + SPLIT_RULE + (SPLIT_ASK if too_big else "")), human]


class Resolution(BaseModel):
    n: int  # the number of the earlier blocking finding
    resolved: bool
    note: str


class ScopedReview(BaseModel):
    earlier: list[Resolution]  # one per earlier blocking finding
    findings: list[ContextFinding]  # problems in the new commits only
    verdict: Literal["approve", "request_changes"]


# >>> RE_REVIEW_PROMPT = ""  # TODO Part 6: the scoped re-review's prompt
RE_REVIEW_PROMPT = (
    "You re-review a pull request for payments-service after the author pushed fixes. You get "
    "the blocking findings of the first review, numbered, and the diff of the new commits only. "
    "For each earlier finding, say whether the new commits resolve it. Then report problems in "
    "the new commits only: do not review code the new commits do not change. The verdict is "
    "request_changes if an earlier finding is unresolved or a new finding is blocking."
)
# <<<


def rereview_messages(first_round: Review) -> list:
    """Round two, scoped: the first round's blocking findings, and the new commits' diff."""
    # >>> raise NotImplementedError("Part 6: write rereview_messages")
    blocking = [f for f in first_round.findings if f.severity == "blocking"]
    listed = "\n".join(f"{i}. {f.file}:{f.line} {f.claim}" for i, f in enumerate(blocking, 1))
    new_commits = prs.branch_diff(prs.FIXES.branch, prs.FIXES.base)
    return [
        SystemMessage(RE_REVIEW_PROMPT),
        HumanMessage(f"Earlier blocking findings:\n{listed}\n\nNew commits:\n{new_commits}"),
    ]
    # <<<


# Part 7: the bug is not in the diff.

# >>> TOOLS_RULE = ""  # TODO Part 7: tell the reviewer about its tools
TOOLS_RULE = (
    " You can read any file of the repository at the PR's branch with read_file, and search it "
    "with search. A change can break code the diff does not show: check the callers of every "
    "function whose behavior the diff changes. A finding may name a file outside the diff."
)
# <<<


def make_tools(pr: int) -> list:
    """read_file and search over PR n's branch of the local repo."""
    branch = prs.PRS[pr].branch

    @tool
    def read_file(path: str) -> str:
        """Read one file of the repository, as it is on the pull request's branch. Lines are
        numbered."""
        try:
            text = prs.git("show", f"{branch}:{path}")
        except Exception:
            return f"No file {path} on the branch. Use search to find the right path."
        return "\n".join(f"{i:>4}  {line}" for i, line in enumerate(text.splitlines(), 1))

    @tool
    def search(pattern: str) -> str:
        """Search every file of the repository on the pull request's branch for a regular
        expression. Returns up to 30 matching lines as path:line:text."""
        try:
            out = prs.git("grep", "-n", "-E", pattern, branch, "--")
        except Exception:
            return f"No matches for {pattern!r}."
        lines = [line.removeprefix(f"{branch}:") for line in out.splitlines()]
        return "\n".join(lines[:30]) + (f"\n... {len(lines) - 30} more" if len(lines) > 30 else "")

    return [read_file, search]


def build_agent(model, pr: int):
    """The baseline reviewer as an agent with read_file and search."""
    # >>> raise NotImplementedError("Part 7: write build_agent")
    return create_agent(
        model,
        make_tools(pr),
        system_prompt=BASELINE_PROMPT + TOOLS_RULE,
        response_format=ProviderStrategy(Review),
        middleware=[ModelCallLimitMiddleware(run_limit=CEILING, exit_behavior="end")],
    )
    # <<<


if __name__ == "__main__":
    sp.run_stretch_cli(sys.modules[__name__])
