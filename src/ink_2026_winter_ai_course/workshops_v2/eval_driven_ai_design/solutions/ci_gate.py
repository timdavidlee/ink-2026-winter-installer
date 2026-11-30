"""Solution to Step 13a (copy it over ci_gate.py to use it): a CI gate. It
scores the golden set with your current COMPONENTS and exits 1 when an example that passed
reliably before now fails, so a pull request that breaks it cannot merge.

    uv run lab eval_driven_ai_design ci_gate.py --offline   # gate the current version on the core's results
    uv run lab eval_driven_ai_design ci_gate.py --offline \
        --components retrieval schema --against retrieval

"Reliably passing" means: in the reference results file (results/<version>.json, recorded by the
maintainers), the example passed the check in all 3 runs. "Now fails" means: it fails the check
in at least 2 of its 3 runs on the current version.
"""

import argparse
import json
import sys

from ink_2026_winter_ai_course.workshops_v2.eval_driven_ai_design import starter
from ink_2026_winter_ai_course.workshops_v2.eval_driven_ai_design._plumbing import (
    CORE,
    RESULTS,
    RUNS,
    NotWritten,
    Row,
    measure,
    passes,
    version_name,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness import NoRecording


def reliably_passing(reference: dict) -> set[tuple[str, str]]:
    """Return every (example id, check) that passed in all runs of the reference results file.
    reference["per_check"][check][example_id] is the number of runs that passed; reference["runs"]
    is how many runs there were."""
    runs = reference["runs"]
    return {
        (example_id, check)
        for check, per_example in reference["per_check"].items()
        for example_id, passed in per_example.items()
        if passed == runs
    }


def broken(reliable: set[tuple[str, str]], row: Row) -> list[tuple[str, str]]:
    """Return the reliable (example id, check) pairs that now fail in most runs of `row`: passed
    in fewer than row.runs // 2 + 1 runs. passes(row.graded, check) gives runs passed per
    example. Sorted, so the output is the same every time."""
    need = row.runs // 2 + 1
    per_check: dict[str, dict[str, int]] = {}
    out = []
    for example_id, check in reliable:
        if check not in per_check:
            per_check[check] = passes(row.graded, check)
        if example_id in per_check[check] and per_check[check][example_id] < need:
            out.append((example_id, check))
    return sorted(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="replay the recordings; no key")
    parser.add_argument("--against", default=version_name(CORE), help="the reference version")
    parser.add_argument(
        "--components", nargs="+", help="gate these components instead of starter.COMPONENTS"
    )
    args = parser.parse_args()
    reference = json.loads((RESULTS / f"{args.against}.json").read_text(encoding="utf-8"))
    mode = "offline" if args.offline else "live"
    try:
        row = measure(starter, args.components or list(starter.COMPONENTS), mode, runs=RUNS)
    except (NoRecording, NotWritten) as exc:
        print(f"Cannot score the current version: {exc}")
        return 1
    try:
        failed = broken(reliably_passing(reference), row)
    except NotImplementedError as exc:
        print(f"Not written yet: {exc} (Step 13a)")
        return 1
    print(f"Gate: {row.label} against {args.against} (reliably passing there: all {RUNS} runs)")
    for example_id, check in failed:
        print(f"  BROKEN  {example_id} ({check})")
    print("FAIL: block the merge" if failed else "PASS: nothing that passed reliably now fails")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
