"""Solution, stretch Part 8: build the database fix yourself, and a workaround that holds until it ships.

It runs the agent starter.py describes, without the data owner's shipped changes, on the five
billing cases, with your SQL applied to each run's copy of the database first.

    uv run lab eval_hillclimbing database.py --offline

Yours (Step 15): INDEX_SQL, VIEW_SQL, and WORKAROUND.
"""

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing import starter
from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing._plumbing import (
    agent_of,
    measure,
    parse,
    print_summary,
)

CASES = [
    "guest_balance",
    "guest_last_invoice",
    "guest_insurer_paid",
    "reminder_letter",
    "insurer_says_paid",
]

# The data owner's two changes, written by you. Each run's copy of the database gets
# them before the run starts. The billing tools read a view named invoice_balances if it exists.
INDEX_SQL = "CREATE INDEX invoices_billed_to_email ON invoices (billed_to_email);"
VIEW_SQL = """
CREATE VIEW invoice_balances AS
SELECT invoice_id, patient_id, appointment_id, service, issued_at, amount,
       status AS insurer_claim_status,
       CASE state WHEN 'open' THEN 'owed by the patient' WHEN 'paid' THEN 'nothing owed'
                  ELSE state END AS patient_balance,
       billed_to_email
FROM invoices;
"""

# A tool-level workaround until the owner ships: lookup_billing finds the patient by
# email first (the patients table is small), then their invoices by patient ID.
WORKAROUND = True


def agent(base=starter, *, sql: bool = True, workaround: bool = False):
    """The base file's agent without the owners' changes, plus your SQL or your workaround."""
    a = agent_of(base)
    a.owner_changes = False
    a.workaround = workaround
    script = "\n".join(s for s in (INDEX_SQL, VIEW_SQL) if s.strip()) if sql else ""
    a.extra_store = (lambda store: store.script(script)) if script else None
    return a


def main() -> None:
    args = parse("Measure the billing cases with your database fix, then your workaround.")
    mode = "offline" if args.offline else "live"
    print("== your database fix (INDEX_SQL and VIEW_SQL)")
    m = measure(agent(), mode, runs=args.runs, case_ids=CASES)
    print_summary(m)
    if WORKAROUND:
        print("\n== your workaround, without the database fix")
        m = measure(agent(sql=False, workaround=True), mode, runs=args.runs, case_ids=CASES)
        print_summary(m)


if __name__ == "__main__":
    main()
