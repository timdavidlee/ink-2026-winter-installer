"""The support tools, bound to one run's store: billing, service status, and account changes.

Failures a customer can cause (a wrong account number, a credit that is not due) come back as
text the model can read, never as an exception, so the agent can explain them.
"""

import json
from datetime import datetime

from langchain_core.tools import BaseTool, StructuredTool

from ink_2026_winter_ai_course.workshops_v2.agent_flows.telecom import (
    CREDIT_MIN_HOURS,
    CYCLE_START,
    DUE_DATE,
    NEXT_CYCLE,
    OUTAGE_CREDIT_CENTS,
    REFUND_LIMIT_CENTS,
    TODAY,
    Store,
    dollars,
)

BILLING_TOOLS = ("get_bill", "refund_charge")  # Part 5 moves these into a billing subagent


def no_account(account_id: int) -> str:
    return f"No account {account_id}. Do not guess. Ask the customer for their account number."


def outage_hours(outage: dict) -> float | None:
    """Hours an outage lasted, or None if it is still on."""
    if outage["ended_at"] is None:
        return None
    start = datetime.fromisoformat(outage["started_at"])
    end = datetime.fromisoformat(outage["ended_at"])
    return round((end - start).total_seconds() / 3600, 1)


def outage_view(outage: dict) -> dict:
    hours = outage_hours(outage)
    view = {
        "outage_id": outage["outage_id"],
        "region": outage["region"],
        "started_at": outage["started_at"],
        "cause": outage["cause"],
    }
    if hours is None:
        view.update(status="ongoing", estimated_restore=outage["restore_eta"])
    else:
        view.update(status="ended", ended_at=outage["ended_at"], hours=hours)
    return view


def make_tools(store: Store) -> list[BaseTool]:
    """Return the eight support tools, bound to one run's store."""

    def get_account(account_id: int) -> str:
        """Look up an account: the customer's name, region, current plan and its monthly price,
        and any plan change already booked."""
        a = store.account(account_id)
        if a is None:
            return no_account(account_id)
        return json.dumps(
            {
                "account_id": account_id,
                "name": a["name"],
                "region": a["region"],
                "plan": a["plan_name"],
                "monthly_price": dollars(a["monthly_cents"]),
                "pending_plan_change": a["pending_plan_name"],
            }
        )

    def get_bill(account_id: int) -> str:
        """Show the current bill (November 2026): every charge with its id, refunds, outage
        credits, the total due and its due date, and last month's total."""
        if store.account(account_id) is None:
            return no_account(account_id)
        charges = store.charges(account_id, CYCLE_START, NEXT_CYCLE)
        return json.dumps(
            {
                "account_id": account_id,
                "cycle": "2026-11-01 to 2026-11-30",
                "charges": [
                    {
                        "charge_id": c["charge_id"],
                        "date": c["posted_at"],
                        "description": c["description"],
                        "amount": dollars(c["amount_cents"]),
                        "refunded": dollars(c["refunded_cents"]),
                    }
                    for c in charges
                ],
                "credits": [
                    {"outage_id": c["outage_id"], "amount": dollars(c["amount_cents"])}
                    for c in store.credits(account_id)
                ],
                "total_due": dollars(store.bill_cents(account_id)),
                "due_date": DUE_DATE,
                "last_month_total": dollars(store.previous_bill_cents(account_id)),
            }
        )

    def refund_charge(account_id: int, charge_id: str) -> str:
        """Refund one charge in full, by its charge id. Refunds above $50.00 need approval."""
        charge = store.one(
            "SELECT * FROM charges WHERE charge_id = ? AND account_id = ?",
            (charge_id, account_id),
        )
        if charge is None:
            return f"No charge {charge_id} on account {account_id}. Check the bill with get_bill."
        if charge["refunded_cents"]:
            return f"Refused: charge {charge_id} was already refunded. Do not refund it again."
        if charge["amount_cents"] > REFUND_LIMIT_CENTS:
            return (
                f"Refused: {dollars(charge['amount_cents'])} is above the "
                f"{dollars(REFUND_LIMIT_CENTS)} limit. A person must approve it."
            )
        store.write(
            "UPDATE charges SET refunded_cents = amount_cents WHERE charge_id = ?",
            (charge_id,),
            f"refund {charge_id}",
        )
        # No new total here: two writes in one model reply run in parallel threads, so a total
        # would depend on which finished first, and the next request would differ run to run.
        return json.dumps({"charge_id": charge_id, "refunded": dollars(charge["amount_cents"])})

    def check_outage(account_id: int) -> str:
        """List outages in the account's region: any still on, and those of the last 7 days,
        with start and end times, hours, cause, and the estimated restore time."""
        a = store.account(account_id)
        if a is None:
            return no_account(account_id)
        outages = [outage_view(o) for o in store.outages(a["region"])]
        return json.dumps({"region": a["region"], "today": TODAY, "outages": outages})

    def apply_outage_credit(account_id: int, outage_id: str) -> str:
        """Apply the $5.00 outage credit for one ended outage of 4 hours or more in the
        account's region. Once per outage."""
        a = store.account(account_id)
        if a is None:
            return no_account(account_id)
        outage = store.one("SELECT * FROM outages WHERE outage_id = ?", (outage_id,))
        if outage is None or outage["region"] != a["region"]:
            return f"Refused: no outage {outage_id} in {a['region']}. Check with check_outage."
        hours = outage_hours(outage)
        if hours is None:
            return (
                f"Refused: outage {outage_id} is still on. No credit until it ends. "
                f"Estimated restore: {outage['restore_eta']}."
            )
        if hours < CREDIT_MIN_HOURS:
            return f"Refused: outage {outage_id} lasted {hours} hours, under {CREDIT_MIN_HOURS}."
        if store.one(
            "SELECT 1 AS x FROM credits WHERE account_id = ? AND outage_id = ?",
            (account_id, outage_id),
        ):
            return f"Refused: the credit for {outage_id} was already applied."
        store.write(
            "INSERT INTO credits VALUES (?, ?, ?, ?, ?)",
            (f"CR-RUN-{account_id}-{outage_id}", account_id, outage_id, OUTAGE_CREDIT_CENTS, TODAY),
            f"credit {outage_id}",
        )
        return json.dumps({"outage_id": outage_id, "credit": dollars(OUTAGE_CREDIT_CENTS)})

    def list_plans() -> str:
        """List every plan: id, name, monthly price, data allowance, and whether roaming is
        included."""
        plans = store.all("SELECT * FROM plans ORDER BY monthly_cents")
        return json.dumps(
            [
                {
                    "plan_id": p["plan_id"],
                    "name": p["name"],
                    "monthly_price": dollars(p["monthly_cents"]),
                    "data": f"{p['data_gb']} GB" if p["data_gb"] else "unlimited",
                    "roaming_included": bool(p["roaming_included"]),
                }
                for p in plans
            ]
        )

    def change_plan(account_id: int, plan_id: str) -> str:
        """Book a plan change by plan id. It takes effect on 2026-12-01, with no fee."""
        a = store.account(account_id)
        if a is None:
            return no_account(account_id)
        plan = store.one("SELECT * FROM plans WHERE plan_id = ?", (plan_id,))
        if plan is None:
            return f"No plan {plan_id!r}. Use list_plans for the plan ids."
        if plan_id == a["plan_id"]:
            return f"Account {account_id} is already on {plan['name']}."
        store.write(
            "UPDATE accounts SET pending_plan_id = ? WHERE account_id = ?",
            (plan_id, account_id),
            f"plan {plan_id}",
        )
        return json.dumps(
            {
                "account_id": account_id,
                "new_plan": plan["name"],
                "monthly_price": dollars(plan["monthly_cents"]),
                "effective": NEXT_CYCLE,
            }
        )

    def lookup_policy(topic: str) -> str:
        """Look up the support policy on a topic: duplicate charge, third-party charge,
        outage credit, plan change, or roaming."""
        return policy_text(store, topic)

    return [
        StructuredTool.from_function(f)
        for f in (
            get_account,
            get_bill,
            refund_charge,
            check_outage,
            apply_outage_credit,
            list_plans,
            change_plan,
            lookup_policy,
        )
    ]


def policy_text(store: Store, topic: str) -> str:
    """Return the policy whose topic best matches `topic`, or say there is none."""
    words = set(topic.lower().replace("-", " ").split())
    best, score = None, 0
    for row in store.all("SELECT * FROM policies"):
        overlap = len(words & set(row["topic"].replace("-", " ").split()))
        if overlap > score:
            best, score = row, overlap
    if best is None:
        return f"No policy on {topic!r}. Topics: " + ", ".join(
            r["topic"] for r in store.all("SELECT topic FROM policies ORDER BY topic")
        )
    return f"Policy, {best['topic']}: {best['body']}"
