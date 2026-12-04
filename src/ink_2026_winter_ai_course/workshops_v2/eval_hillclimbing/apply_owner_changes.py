"""Step 13, stretch Part 6: stands in for the data owner and the policy owner shipping the changes
your core step 7 hand-offs asked for. It prints what each owner shipped, so you can compare it with what you asked for:

    the data owner:    an index on invoices.billed_to_email, and a view, invoice_balances, that
                       renames the two billing columns (the agent's billing tools read the view)
    the policy owner:  one entry in the policies table, the lookup_policy tool to read it, and
                       expected answers for the eval cases the policy now decides

The committed database never changes: with OWNER_CHANGES = True in starter.py, every run's copy
gets these changes before the run starts.

    uv run lab eval_hillclimbing apply_owner_changes.py
"""

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing._plumbing import (
    REFUND_LIMIT,
    load_set,
)
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.clinic import Store
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.lab_tools import (
    OWNER_SQL,
    POLICY,
    make_policy_tool,
    ship_owner_changes,
)


def main() -> None:
    print("The data owner shipped:")
    print("\n".join("  " + line for line in OWNER_SQL.strip().splitlines()))
    store = Store()
    ship_owner_changes(store)
    plan = store.rows(
        "EXPLAIN QUERY PLAN SELECT * FROM invoice_balances WHERE billed_to_email = ?", ("x",)
    )
    print(f"  query plan for a lookup by email now: {plan[0]['detail']}")
    print()
    print("The policy owner shipped:")
    names = ["policy_id", "topic", "condition", "action", "exceptions", "owner", "version",
             "effective_date", "status"]  # fmt: skip
    for name, value in zip(names, POLICY, strict=True):
        print(f"  {name + ':':<16} {value}")
    tool = make_policy_tool(store)
    print(f"  a tool:          {tool.name}: {tool.description}")
    print()
    print("Expected answers the policy owner added to the eval set:")
    for case in load_set("dev") + load_set("holdout"):
        answer = case.extra.get("policy_answer")
        if answer:
            action = "request_approval" if answer["amount"] > REFUND_LIMIT else "issue_refund"
            print(f"  {case.id:<28} {action} for {answer['amount']:,} KZT on {answer['invoice']}")
    print()
    print("Now set OWNER_CHANGES = True in starter.py, and run the full set again.")


if __name__ == "__main__":
    main()
