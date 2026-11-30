"""The assembled reviewer of slide 17, built from the lab's solutions: size check, plan pass,
focused passes repeated, group and vote, verify, severity filter, verdict. The deck's slide 17
and 19 numbers come from it (`_record.py`). Not a lab part: read it once you have done Parts 1 to 6.
"""

from typing import Any

from ink_2026_winter_ai_course.workshops_v2.code_review import _plumbing as p
from ink_2026_winter_ai_course.workshops_v2.code_review.checkpoints import step_8 as core
from ink_2026_winter_ai_course.workshops_v2.code_review.solutions import stretch

REPEATS = 3  # each focused pass runs this many times
KEEP = 2  # a finding stays if this many of the repeats found it
NON_BLOCKING_CAP = 3  # findings below blocking: at most this many are posted, the rest summarized


def review_pr(model: p.ReviewModel, pr: int) -> tuple[p.ContextReview, dict[str, Any]]:
    """Review PR n end to end. Returns the posted review and, per stage, its model calls and
    what it changed."""
    stages: dict[str, Any] = {}

    def calls() -> float:
        return model.usage.get("calls", 0)

    early = stretch.size_check(pr)
    stages["size check"] = {"calls": 0, "result": early.verdict if early else "pass"}
    if early is not None:
        return p.ContextReview(findings=[], verdict="request_changes"), stages

    start = calls()
    plan = p.structured(model, p.ContextReview).invoke(stretch.plan_messages(pr))
    stages["plan pass"] = {"calls": calls() - start, "findings": len(plan.findings)}

    start = calls()
    names = list(stretch.FOCUS)
    requests = [stretch.focused_messages(pr, n) for n in names for _ in range(REPEATS)]
    out = p.batch(p.structured(model, p.ContextReview), requests)
    repeats = []
    for r in range(REPEATS):
        passes = {n: out[i * REPEATS + r] for i, n in enumerate(names)}
        merged = [f for _, f in stretch.merge(passes)]
        repeats.append(p.ContextReview(findings=merged, verdict="approve"))
    raw = sum(len(x.findings) for x in repeats) / REPEATS
    stages["focused passes"] = {"calls": calls() - start, "findings_per_repeat": round(raw, 1)}

    runs = [p.Review(findings=[*x.findings], verdict="approve") for x in (plan, *repeats)]
    voted = core.vote(runs, KEEP)
    stages["group and vote"] = {"calls": 0, "kept": len(voted)}

    start = calls()
    files = p.files_for(pr)
    kept = [f for f in voted if core.verify(model, f, files).real]
    stages["verify"] = {
        "calls": calls() - start,
        "kept": len(kept),
        "removed": len(voted) - len(kept),
    }

    blocking = [f for f in kept if f.severity == "blocking"]
    rest = [f for f in kept if f.severity != "blocking"][:NON_BLOCKING_CAP]
    posted = [*blocking, *rest]
    stages["severity filter"] = {"calls": 0, "posted": len(posted), "blocking": len(blocking)}
    verdict = "request_changes" if blocking else "approve"
    findings = [p.ContextFinding.model_validate(f.model_dump()) for f in posted]
    return p.ContextReview(findings=findings, verdict=verdict), stages
