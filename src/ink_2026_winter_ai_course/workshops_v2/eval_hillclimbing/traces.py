"""Part 2: read the traces. Runs the agent starter.py describes on the dev cases and prints each
run's trace: the patient's message, every tool call with its arguments, what came back, and the
reply. By default it prints only the cases that are not a pass.

    uv run lab eval_hillclimbing traces.py --offline                         # every case that is not a pass
    uv run lab eval_hillclimbing traces.py --offline --case derm_moved       # one case, all its runs
    uv run lab eval_hillclimbing traces.py --offline --all                   # every case
    uv run lab eval_hillclimbing traces.py --offline --runs 1                # the first run of each only
"""

import concurrent.futures

from langchain_core.messages import HumanMessage

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing import starter
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing._plumbing import (
    MAX_TOKENS,
    RUNS,
    STATUS_TONE,
    STORE,
    WORKERS,
    LabModel,
    agent_of,
    build,
    lab_check,
    live_model,
    load_set,
    parse,
    recording,
    scored,
    ship_owner_changes,
    trace_lines,
    with_fixes,
)
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.clinic import Store
from ink_2026_winter_ai_course.workshops_v2.shared.console import paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import CEILING, Outcome


def one_trace(agent, case, run, rec, live):
    """Run one case once; return its trace lines, whether it passed, and what it wrote."""
    store = Store()
    if agent.owner_changes:
        ship_owner_changes(store, index=agent.owner_index, policy=agent.owner_policy)
    token = STORE.set(store)
    try:
        model = LabModel(
            recording=rec,
            live=live,
            run=run,
            settings={"max_tokens": MAX_TOKENS, "reasoning": agent.reasoning},
            ceiling=CEILING,
        )
        try:
            out = build(agent, model, store).invoke({"messages": [HumanMessage(str(case.input))]})
        except Exception as e:  # a missing recording, or the ceiling
            return [f"  (run stopped: {type(e).__name__}: {str(e)[:160]})"], False, []
        messages = out["messages"]
        reply = messages[-1].text if messages else ""
        calls = [
            {"name": c["name"], "args": c["args"]}
            for m in messages
            for c in getattr(m, "tool_calls", [])
        ]
        outcome = Outcome(reply=reply, tool_calls=calls)
        reasons = [r for c in case.check if (r := lab_check(c, outcome, store))]
        return trace_lines(messages), not reasons, list(store.writes)
    finally:
        STORE.reset(token)


def _options(parser) -> None:
    parser.add_argument("--all", action="store_true", help="every case, passes too")


def main() -> None:
    args = parse("Print the agent's traces on the dev cases.", _options)
    agent = agent_of(starter)
    rec = recording()
    live = None if args.offline else live_model(agent.reasoning)
    cases = [with_fixes(c, agent) for c in load_set("dev", args.case)]
    first = RUNS if args.again else 0
    jobs = [(c, k) for c in cases for k in range(first, first + args.runs)]
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        done = list(pool.map(lambda j: (j, one_trace(agent, j[0], j[1], rec, live)), jobs))
    by_case: dict[str, list] = {}
    for (case, run), result in done:
        by_case.setdefault(case.id, []).append((run, result))
    for case in cases:
        runs = by_case[case.id]
        passes = sum(ok for _, (_, ok, _) in runs)
        if scored(case):
            status = "pass" if passes == len(runs) else "fail" if passes == 0 else "flaky"
        else:
            status = "no expected answer"
        if status == "pass" and not (args.all or args.case):
            continue
        shown = paint(status, STATUS_TONE[status]) if status in STATUS_TONE else status
        print(f"=== {case.id}: {shown} ({passes} of {len(runs)} runs passed)"
              if scored(case) else f"=== {case.id}: {shown}")  # fmt: skip
        for run, (lines, ok, writes) in sorted(runs, key=lambda x: x[0]):
            wrote = "; ".join(f"{w['kind']} {w.get('invoice') or w.get('appointment')}"
                              + (f" {w['amount']:,}" if "amount" in w else "") for w in writes)  # fmt: skip
            verdict = (
                ""
                if not scored(case)
                else " " + (paint("passed", "ok") if ok else paint("FAILED", "fail"))
            )
            print(
                f"--- run {run + 1}{verdict}"
                + (f"; wrote: {wrote}" if wrote else "; wrote nothing")
            )
            print("\n".join(lines))
        print()


if __name__ == "__main__":
    main()
