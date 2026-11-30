"""Stretch Part 9: build the policy lever yourself.

It runs the agent starter.py describes, with the data owner's changes but not the policy
owner's, on the four dev cases about package refunds, with your entries in each run's copy of
the policies table and your lookup_policy tool.

    uv run lab eval_hillclimbing policy.py --offline

Yours (Step 15): ENTRIES and lookup_policy.
"""

import json  # noqa: F401  (yours: lookup_policy)

from langchain_core.tools import tool

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing import starter
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing._plumbing import (
    agent_of,
    current_store,  # noqa: F401  (yours: lookup_policy)
    measure,
    parse,
    print_summary,
)

CASES = [
    "promo_physio_surgery",
    "promo_massage_pregnant",
    "promo_pilates_wrist",
    "promo_whitening_cavity",
]

# The policies table, empty in the shipped database, has these columns, in this order:
# policy_id, topic, condition, action, exceptions, owner, version, effective_date, status.
ENTRIES: list[tuple] = []


@tool
def lookup_policy(topic: str) -> str:
    """Look up the clinic's written policy on a topic, for a case the rules in your
    instructions don't settle. Cite the policy ID and version in your reply."""
    return f"No policy covers {topic!r}."


def agent(base=starter):
    """The base file's agent with the data owner's changes, your entries, and your tool."""
    a = agent_of(base)
    a.owner_changes, a.owner_policy = True, False

    def fill(store):
        for row in ENTRIES:
            store.write(f"INSERT INTO policies VALUES ({', '.join('?' * len(row))})", row)

    a.extra_store = fill
    a.policy_tool = lambda store: lookup_policy
    return a


def main() -> None:
    args = parse("Measure the package refund cases with your policy entries and tool.")
    m = measure(agent(), "offline" if args.offline else "live", runs=args.runs, case_ids=CASES)
    print_summary(m)


if __name__ == "__main__":
    main()
