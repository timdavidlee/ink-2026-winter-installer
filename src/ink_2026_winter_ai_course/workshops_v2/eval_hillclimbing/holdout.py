"""Stretch Part 7: score the holdout set. It runs the agent starter.py describes on the 20
holdout cases, 3 runs each, and prints only the score: no per-case table, no traces. Tuning on
the holdout would make it a second dev set, so read its score rarely, and never its traces.

    uv run lab eval_hillclimbing holdout.py --offline
"""

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing import starter
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing._plumbing import (
    agent_of,
    measure,
    parse,
    print_holdout,
)


def main() -> None:
    args = parse("Score the holdout set (prints the score only).")
    mode = "offline" if args.offline else "live"
    m = measure(agent_of(starter), mode, split="holdout", runs=args.runs)
    print_holdout(m)


if __name__ == "__main__":
    main()
