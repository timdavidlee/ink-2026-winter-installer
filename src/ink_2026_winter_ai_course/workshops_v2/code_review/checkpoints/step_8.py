"""AI Code Review lab: Tulpar Pay's review bot, on the payments-service repo.

    uv run lab code_review prs.py                                        # once: build payments-service/
    uv run lab code_review starter.py baseline --offline                 # Part 0: the recorded baseline
    uv run lab code_review starter.py show --pr 4 --offline              # Part 0: one recorded review
    uv run lab code_review starter.py context --pr 1 --card a --offline  # Part 1: context card A
    uv run lab code_review starter.py context --pr 1 --card b --offline  # Part 1: context card B
    uv run lab code_review starter.py context --pr 0 --offline           # Part 1: score the context block on clean PR 0
    uv run lab code_review starter.py pool --pr 5 --offline              # Part 5: 30 recorded reviews
    uv run lab code_review starter.py vote --pr 5 --offline              # Part 5: any run, or 3 of 5
    uv run lab code_review starter.py batch --pr 5 --offline             # Part 5: a batch of 5, verified

Given to you (in _plumbing.py and prs.py):
    prs.diff(n): PR n's diff from the local repo, every line numbered with its new-file line
    load_card(n, card): PR n's context card as {field: text}
    the model: ChatOpenRouter(model=MODEL_ID), Haiku with reasoning off; offline it replays
    the harness: the answer keys, keyed hits, and the recorded pools of 30 reviews per PR
    the ceiling: the plumbing stops at CEILING (25) model calls per review. Do not raise it
"""

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from ink_2026_winter_ai_course.workshops_v2.code_review import prs
from ink_2026_winter_ai_course.workshops_v2.code_review._plumbing import (
    BASELINE_PROMPT,
    NEAR,
    Finding,
    Review,
    ReviewModel,
    Verdict,
    format_finding,
    load_card,
    run_cli,
    similar,
)

REVIEW_PROMPT = BASELINE_PROMPT  # slide 3's prompt


# Part 1: give the reviewer the context the diff does not carry.


class ReviewContext(BaseModel):
    """The context card's six fields, typed."""

    who_uses_it: str
    traffic: str
    data: str
    if_it_fails: str
    rollout: str
    urgency: str


def render_context(ctx: ReviewContext) -> str:
    """The context block for the prompt."""
    lines = [f"{name}: {value}" for name, value in ctx.model_dump().items()]
    return "Context:\n" + "\n".join(lines)


CONTEXT_RULE = (
    " Rate each finding's severity from the context block: blocking only if the context says "
    "that failure matters here. In context_field, name the context field that justifies the "
    "severity, or none."
)


def context_messages(pr: int, card: str | None = None) -> list:
    """The review request with the context block: prompt and rule, then context and diff."""
    ctx = ReviewContext(**load_card(pr, card))
    return [
        SystemMessage(REVIEW_PROMPT + CONTEXT_RULE),
        HumanMessage(f"{render_context(ctx)}\n\nDiff:\n{prs.diff(pr)}"),
    ]


# Part 5: repeat, vote, verify.


def group(reviews: list[Review]) -> list[list[Finding]]:
    """Group the findings of several reviews that say the same thing."""
    groups: list[tuple[list[Finding], set[int]]] = []
    for run, review in enumerate(reviews):
        for f in review.findings:
            for members, runs in groups:
                first = members[0]
                if (
                    run not in runs
                    and f.file == first.file
                    and abs(f.line - first.line) <= NEAR
                    and similar(f, first)
                ):
                    members.append(f)
                    runs.add(run)
                    break
            else:
                groups.append(([f], {run}))
    return [members for members, _ in groups]


def vote(reviews: list[Review], k: int) -> list[Finding]:
    """The findings that at least k of the reviews found."""
    return [members[0] for members in group(reviews) if len(members) >= k]


VERIFY_PROMPT = (
    "You check one finding from an automated review of a payments-service pull request. You get "
    "the finding, and the whole files it concerns with the service modules they import. Try to "
    "refute it: read the code and decide whether the claim is true and the failure scenario can "
    "happen. Set real to true only if the finding holds up."
)


def verify(model: ReviewModel, finding: Finding, files: str) -> Verdict:
    """Ask a separate call to refute one finding, given the whole files."""
    checker = model.with_structured_output(Verdict, method="json_schema")
    request = f"Finding:\n{format_finding(finding)}\n\nFiles:\n{files}"
    return checker.invoke([SystemMessage(VERIFY_PROMPT), HumanMessage(request)])


if __name__ == "__main__":
    import sys

    run_cli(sys.modules[__name__])
