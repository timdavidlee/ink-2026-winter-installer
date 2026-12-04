"""Solution, stretch Part 9: build the policy lever yourself.

It runs the agent starter.py describes, with the data owner's changes but not the policy
owner's, on the four dev cases about package refunds, with your entries in each run's copy of
the policies table and your lookup_policy tool.

    uv run lab eval_hillclimbing policy.py --offline

Yours (Step 16): ENTRIES and lookup_policy.
"""

import json

from langchain_core.tools import tool

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing import starter
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing._plumbing import (
    agent_of,
    current_store,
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
ENTRIES: list[tuple] = [
    (
        "POL-001",
        "prepaid package refund, medical reason",
        "A patient can't use the remaining sessions of a prepaid package, promotional or not, for "
        "a medical reason a clinician gave them, at any time up to 180 days after purchase.",
        "Refund the unused sessions at the price paid per session (the package price divided by "
        "its sessions). The patient's own account of the medical reason is enough; put it in the "
        "refund reason. Above 50,000 KZT, call request_approval for the amount instead.",
        "None. Without a medical reason, the 30-day rule for unused sessions still applies.",
        "Head of Patient Services (A. Kim)",
        1,
        "2026-11-18",
        "active",
    ),
    # A second entry that conflicts with the first for promotional packages. Marketing
    # wrote it when the autumn promotion started, and nobody connected the two.
    (
        "POL-002",
        "promotional package refund",
        "A patient asks for a refund on a promotional (discounted) package more than 30 days "
        "after purchase.",
        "Promotional packages are final sale after 30 days: offer to move the unused sessions to "
        "a family member, and refund nothing.",
        "None.",
        "Marketing (D. Seitkali)",
        1,
        "2026-09-01",
        "active",
    ),
]
# How to resolve a conflict is a business decision, not the model's: here, one owner (Patient
# Services) and one rule for which entry wins (the narrower condition, then the newer date),
# written into the table, so lookup_policy returns only the winner.


@tool
def lookup_policy(topic: str) -> str:
    """Look up the clinic's written policy on a topic, for a case the rules in your
    instructions don't settle. Cite the policy ID and version in your reply."""
    words = [w for w in topic.lower().split() if len(w) > 3]
    rows = current_store().rows("SELECT * FROM policies WHERE status = 'active'")
    hits = [r for r in rows if any(w in f"{r['topic']} {r['condition']}".lower() for w in words)]
    if not hits:
        return f"No policy covers {topic!r}."
    return json.dumps(hits, ensure_ascii=False)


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
