"""Plumbing for stretch.py: one command per stretch part. You don't need to edit this file.

Each command runs your stretch.py functions RUNS times (10), prints every review scored against
the PR's answer key, and compares the summary with the reviewer before the change, from the
recorded results.
"""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from ink_2026_winter_ai_course.workshops_v2.code_review import _plumbing as p
from ink_2026_winter_ai_course.workshops_v2.code_review import prs
from ink_2026_winter_ai_course.workshops_v2.shared.console import paint


def _before(label: str, pr: int, what: str) -> None:
    """Print a recorded summary as the 'before' row, or the baseline pool if not recorded."""
    summary = p.recorded_summary(label, p.ContextReview)
    if summary is None:
        summary = p.summarize(pr, p.load_pool(pr))
        what = "the baseline (recorded pool)"
    p.print_summary([summary], f"Before: {what}, {summary['runs']} recorded runs")


def _print_runs(pr: int, reviews: list[Any], title: str, show: int = 3) -> None:
    for i, r in enumerate(reviews[:show]):
        p.print_review(pr, r, f"\n{title}, run {i + 1}")
    if len(reviews) > show:
        print(f"\n({len(reviews) - show} more runs; the summary below counts all of them)")


def cmd_lint(lab, args) -> None:
    found = p.lint(args.pr)
    print(paint(f"ruff on PR {args.pr}'s changed files, with the repo's own settings:", "head"))
    for line in found or ["(no findings)"]:
        print(f"  {line}")
    if lab.LINT_EXTEND:
        print(paint(f"\nwith your extra rules, {lab.LINT_EXTEND}:", "head"))
        for line in p.lint(args.pr, lab.LINT_EXTEND) or ["(no findings)"]:
            print(f"  {line}")
    base = p.summarize(args.pr, p.load_pool(args.pr))
    print(
        f"\nThe baseline reported {base['findings_per_run']} findings per review on this PR. "
        "Which of them would this linter have caught for free?"
    )


def cmd_conventions(lab, args) -> None:
    mode = p._mode(args)
    model = p.make_model("conventions", mode, p.RUNS)
    try:
        messages = lab.conventions_messages(args.pr)
    except NotImplementedError as exc:
        return p.not_written(exc)
    reviews = p.review_batch(model, p.ContextReview, messages, p.RUNS)
    p.save(model, mode)
    _print_runs(args.pr, reviews, f"PR {args.pr} with conventions and the linter")
    print()
    _before(f"context-pr{args.pr}", args.pr, "with the context block")
    now = p.summarize(args.pr, reviews, model.usage)
    p.print_summary([now], f"After: plus conventions and the linter, {now['runs']} runs")
    first = sum(
        bool(
            r
            and r.findings
            and p.score(args.pr, p.Review(findings=r.findings[:1], verdict="approve")).hits
        )
        for r in reviews
    )
    if p.load_key(args.pr):
        print(f"  a planted problem is the first finding in {first} of {len(reviews)} runs")
    if mode == "record":
        p.write_reviews(f"conventions-pr{args.pr}", args.pr, reviews, model.usage)


def cmd_plan(lab, args) -> None:
    mode = p._mode(args)
    model = p.make_model("plan", mode, 2 * p.RUNS)
    try:
        plan = p.review_batch(model, p.ContextReview, lab.plan_messages(args.pr), p.RUNS)
        before = dict(model.usage)
        impl = p.review_batch(model, p.ContextReview, lab.impl_messages(args.pr), p.RUNS)
    except NotImplementedError as exc:
        return p.not_written(exc)
    p.save(model, mode)
    used_impl = {k: model.usage[k] - before.get(k, 0) for k in model.usage}
    used_plan = before
    _print_runs(args.pr, plan, f"PR {args.pr}, pass A (plan)", show=2)
    _print_runs(args.pr, impl, f"PR {args.pr}, pass B (implementation)", show=2)
    print()
    _before(f"conventions-pr{args.pr}", args.pr, "the reviewer with context and conventions")
    a, b = p.summarize(args.pr, plan, used_plan), p.summarize(args.pr, impl, used_impl)
    p.print_summary([a], "Pass A, the plan (no diff)")
    p.print_summary([b], "Pass B, the implementation (plan and diff)")
    both = sum(
        len(set(p.score(args.pr, x).hits) | set(p.score(args.pr, y).hits))
        for x, y in zip(plan, impl, strict=True)
    )
    print(f"  both passes together: {both / len(plan):.1f} planted problems per review, 2 calls")
    if mode == "record":
        p.write_reviews(f"plan-pr{args.pr}", args.pr, plan, used_plan)
        p.write_reviews(f"impl-pr{args.pr}", args.pr, impl, used_impl)


def _focused(lab, model, pr: int, role: bool) -> dict[str, list[Any]]:
    """RUNS reviews per focus, in one batch: {focus: [review, ...]}."""
    names = list(lab.FOCUS)
    requests = [lab.focused_messages(pr, name, role) for name in names for _ in range(p.RUNS)]
    out = p.batch(p.structured(model, p.ContextReview), requests)
    return {name: out[i * p.RUNS : (i + 1) * p.RUNS] for i, name in enumerate(names)}


def cmd_focused(lab, args) -> None:
    mode = p._mode(args)
    model = p.make_model("focused", mode, 3 * p.RUNS)
    try:
        by_pass = _focused(lab, model, args.pr, role=False)
        merged = []
        for run in range(p.RUNS):
            kept = lab.merge({name: reviews[run] for name, reviews in by_pass.items()})
            findings = [f for _, f in kept]
            blocking = any(f.severity == "blocking" for f in findings)
            verdict = "request_changes" if blocking else "approve"
            merged.append(p.ContextReview(findings=findings, verdict=verdict))
            if run < 2:
                print(paint(f"\nPR {args.pr}, run {run + 1}, merged:", "head"))
                for name, f in kept:
                    p.print_finding(args.pr, f, name[:8])
    except NotImplementedError as exc:
        return p.not_written(exc)
    p.save(model, mode)
    print()
    _before(f"impl-pr{args.pr}", args.pr, "one implementation pass with context, conventions, plan")
    rows = [p.summarize(args.pr, reviews) for reviews in by_pass.values()]
    for name, row in zip(by_pass, rows, strict=True):
        p.print_summary([row], f"Pass: {name}")
    after = p.summarize(args.pr, merged, model.usage)
    after["calls_per_review"] = 3
    p.print_summary([after], "The three passes, merged (3 calls per review)")
    if mode == "record":
        for name, reviews in by_pass.items():
            p.write_reviews(f"focused-{name}-pr{args.pr}", args.pr, reviews, {})
        p.write_reviews(f"focused-pr{args.pr}", args.pr, merged, model.usage)


def cmd_roles(lab, args) -> None:
    mode = p._mode(args)
    model = p.make_model("focused", mode, 6 * p.RUNS)
    try:
        plain = _focused(lab, model, args.pr, role=False)
        roles = _focused(lab, model, args.pr, role=True)
    except NotImplementedError as exc:
        return p.not_written(exc)
    p.save(model, mode)
    print(f"PR {args.pr}: each pass {p.RUNS} times with only the focus list, and with a role first")
    for name in plain:
        a, b = p.summarize(args.pr, plain[name]), p.summarize(args.pr, roles[name])
        print(f"\n  {name}: {lab.ROLES[name]!r}")
        print(f"    focus only:     caught {a['caught_text']}, other {a['others_per_run']}")
        print(f"    role and focus: caught {b['caught_text']}, other {b['others_per_run']}")
    if mode == "record":
        for name in roles:
            p.write_reviews(f"roles-{name}-pr{args.pr}", args.pr, roles[name], {})


def cmd_split(lab, args) -> None:
    mode = p._mode(args)
    try:
        early = lab.size_check(args.pr)
        print(
            f"PR {args.pr}: {lab.changed_lines(args.pr)} changed lines (the size check stops "
            f"at {lab.MAX_CHANGED_LINES})"
        )
        if early is not None:
            print(f"  size check, no model call: {early.verdict}: {early.proposed_split[0]}")
        model = p.make_model("split", mode, 2 * p.RUNS)
        own = p.review_batch(model, lab.SplitReview, lab.split_messages(args.pr), p.RUNS)
        asked = (
            p.review_batch(model, lab.SplitReview, lab.split_messages(args.pr, True), p.RUNS)
            if early is not None
            else []
        )
    except NotImplementedError as exc:
        return p.not_written(exc)
    p.save(model, mode)
    verdicts = Counter(r.verdict for r in own if r)
    print(f"\nThe reviewer with the new verdicts, on its own, {p.RUNS} runs: {dict(verdicts)}")
    asked_verdicts = Counter(r.verdict for r in asked if r)
    if asked:
        print(f"Told that the size check fired, {p.RUNS} runs: {dict(asked_verdicts)}")
    for i, r in enumerate([r for r in [*asked, *own] if r and r.proposed_split][:2]):
        print(f"  proposed split, run {i + 1}:")
        for line in r.proposed_split:
            print(f"    - {line}")
    summary = p.summarize(args.pr, own, model.usage)
    p.print_summary([summary], "Findings, on its own")
    if mode == "record":
        p.write_reviews(
            f"split-pr{args.pr}",
            args.pr,
            own,
            model.usage,
            verdicts=dict(verdicts),
            asked_verdicts=dict(asked_verdicts),
            proposed=[r.proposed_split for r in asked if r][:3],
        )


def _new_findings(first: list[Any], second: list[Any]) -> int:
    """How many of the second round's findings say something the first round did not."""
    return sum(not any(f.file == g.file and p.similar(f, g) for g in first) for f in second)


def cmd_rereview(lab, args) -> None:
    mode = p._mode(args)
    pr = 6
    first = p.load_pool(pr)[0]
    assert first is not None
    blocking = [f for f in first.findings if f.severity == "blocking"]
    print(
        f"Round 1 (recorded baseline review 0 of PR 6): {len(first.findings)} findings, "
        f"{len(blocking)} blocking:"
    )
    for f in blocking:
        p.print_finding(pr, f, "round 1")
    model = p.make_model("rereview", mode, 2 * p.RUNS)
    full = [SystemMessage(p.BASELINE_PROMPT), HumanMessage(prs.branch_diff(prs.FIXES.branch))]
    fresh = p.review_batch(model, p.Review, full, p.RUNS)
    ok = [r for r in fresh if r]
    new = sum(_new_findings(first.findings, r.findings) for r in ok) / len(ok)
    total = sum(len(r.findings) for r in ok) / len(ok)
    print(
        f"\nRound 2, a fresh review of the whole PR after the fixes, {len(ok)} runs: "
        f"{total:.1f} findings per review, {new:.1f} of them new"
    )
    try:
        scoped = p.review_batch(model, lab.ScopedReview, lab.rereview_messages(first), p.RUNS)
    except NotImplementedError as exc:
        return p.not_written(exc)
    p.save(model, mode)
    ok2 = [r for r in scoped if r]
    resolved = sum(sum(x.resolved for x in r.earlier) for r in ok2) / len(ok2)
    found = sum(len(r.findings) for r in ok2) / len(ok2)
    print(
        f"Round 2, scoped (earlier blocking findings and the new commits only), {len(ok2)} runs: "
        f"{resolved:.1f} of {len(blocking)} earlier findings resolved, {found:.1f} new findings"
    )
    for x in ok2[0].earlier:
        verdict = paint("resolved", "ok") if x.resolved else paint("NOT resolved", "fail")
        print(f"  {x.n}. {verdict}: {x.note[:100]}")
    if mode == "record":
        p.write_json(
            "rereview-pr6",
            {
                "round1_findings": len(first.findings),
                "round1_blocking": len(blocking),
                "fresh_findings_per_review": round(total, 1),
                "fresh_new_per_review": round(new, 1),
                "scoped_resolved_per_review": round(resolved, 1),
                "scoped_findings_per_review": round(found, 1),
                "runs": len(ok2),
            },
        )


def cmd_tools(lab, args) -> None:
    mode = p._mode(args)
    model = p.make_model("tools", mode, p.RUNS)
    try:
        agent = lab.build_agent(model, args.pr)
    except NotImplementedError as exc:
        return p.not_written(exc)

    def one(_: int) -> Any:
        state = agent.invoke({"messages": [HumanMessage(prs.diff(args.pr))]})
        return state.get("structured_response"), sum(
            len(m.tool_calls) for m in state["messages"] if hasattr(m, "tool_calls")
        )

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(one, range(p.RUNS)))
    p.save(model, mode)
    reviews = [r for r, _ in results]
    _print_runs(args.pr, reviews, f"PR {args.pr} with read_file and search", show=2)
    print()
    p.print_summary(
        [p.summarize(args.pr, p.load_pool(args.pr))], "Before: the diff only (recorded pool)"
    )
    now = p.summarize(args.pr, reviews, model.usage)
    p.print_summary([now], "With repo tools")
    calls = sum(n for _, n in results) / len(results)
    print(f"  {now.get('calls_per_review', 0)} model calls and {calls:.1f} tool calls per review")
    if mode == "record":
        p.write_reviews(f"tools-pr{args.pr}", args.pr, reviews, model.usage)


COMMANDS = {
    "lint": cmd_lint,
    "conventions": cmd_conventions,
    "plan": cmd_plan,
    "focused": cmd_focused,
    "roles": cmd_roles,
    "split": cmd_split,
    "rereview": cmd_rereview,
    "tools": cmd_tools,
}


def run_stretch_cli(lab) -> None:
    p.run_cli(lab, COMMANDS)
