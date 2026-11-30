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

LINT_EXTEND: list[str] = []  # TODO Part 2: the linter rules to add

CONVENTIONS = ""  # TODO Part 2: the conventions file

LINTER_RULE = ""  # TODO Part 2: the prompt rule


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

PLAN_PROMPT = ""  # TODO Part 3: the plan pass's prompt

IMPL_RULE = ""  # TODO Part 3: the implementation pass's rule


def plan_text(pr: int) -> str:
    return (
        f"Ticket:\n{prs.pull_file(pr, 'ticket.md')}\n"
        f"PR description:\n{prs.pull_file(pr, 'description.md')}"
    )


def plan_messages(pr: int) -> list:
    """Pass A: the plan. Ticket, description, context, the list of files. No diff."""
    raise NotImplementedError("Part 3: write plan_messages")


def impl_messages(pr: int) -> list:
    """Pass B: the implementation. The reviewer so far, plus the plan."""
    raise NotImplementedError("Part 3: write impl_messages")


# Part 4: focused reviewers.

FOCUS: dict[str, str] = {}  # TODO Part 4: one focus list per pass
ROLES = {
    "access": "You are a security engineer.",
    "failure": "You are the on-call engineer for this service.",
    "maintainability": "You are the maintainer of this codebase.",
}


def focused_messages(pr: int, focus: str, role: bool = False) -> list:
    """The implementation pass told what to look for and what to ignore, with or without a
    role sentence before the focus list."""
    raise NotImplementedError("Part 4: write focused_messages")


def merge(passes: dict[str, ContextReview | None]) -> list[tuple[str, ContextFinding]]:
    """Every pass's findings, tagged with the pass, without the ones another pass already
    reported (same file, a line within NEAR, a similar claim)."""
    raise NotImplementedError("Part 4: write merge")


# Part 6: scoped re-review, and two more verdicts.

MAX_CHANGED_LINES = 400


class SplitReview(BaseModel):
    findings: list[ContextFinding]
    verdict: Literal["approve", "request_changes"]  # TODO Part 6: two more verdicts


SPLIT_RULE = ""  # TODO Part 6: when to use the new verdicts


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
    raise NotImplementedError("Part 6: write size_check")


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


RE_REVIEW_PROMPT = ""  # TODO Part 6: the scoped re-review's prompt


def rereview_messages(first_round: Review) -> list:
    """Round two, scoped: the first round's blocking findings, and the new commits' diff."""
    raise NotImplementedError("Part 6: write rereview_messages")


# Part 7: the bug is not in the diff.

TOOLS_RULE = ""  # TODO Part 7: tell the reviewer about its tools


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
    raise NotImplementedError("Part 7: write build_agent")


if __name__ == "__main__":
    sp.run_stretch_cli(sys.modules[__name__])
