"""Eval Hillclimbing lab: Medeu Family Clinic's patient-services agent, measured on 40 dev cases,
3 runs each.

    uv run lab eval_hillclimbing starter.py --offline                 # replay the recorded runs, no key
    uv run lab eval_hillclimbing starter.py --offline --case part5 --runs 20   # Part 5's refund cases, 20 runs
    uv run lab eval_hillclimbing traces.py --offline                  # read the failing traces (Part 2)
    uv run lab eval_hillclimbing holdout.py --offline                 # score the holdout set (Part 7)
    uv run lab eval_hillclimbing starter.py                           # live (needs OPENROUTER_API_KEY)

Given to you (in _plumbing.py):
    the model:    ChatOpenRouter(model=MODEL_ID), Haiku 5.5 with reasoning off; offline it replays
    the agent:    create_agent with the tools below and lab_tools.py's, and your rules
    the eval:     data/dev.jsonl, each case a portal message and a check on what the agent did
    the ceiling:  the plumbing stops any run at CEILING (25) model calls. Do not raise it

Yours: the system prompt (at most three edits), the eval fixes (Part 2), the two appointment
tools (Part 4), extra tools (Part 4), the refund rule (Part 5), and the owner changes (Part 6).
"""

from collections.abc import Callable
from datetime import date

from langchain.agents.middleware import ToolCallRequest, wrap_tool_call
from langchain_core.messages import ToolMessage
from langchain_core.tools import tool

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing._plumbing import (
    REFUND_LIMIT,
    appointment_events,
    appointment_record,
    approved,
    paid,
    payments_in,
    refunded_today_to,
    returned_so_far,
    run_cli,
)

# Lab checkpoint: the start of step 12 (checkpoints/steps.toml).

# The system prompt as shipped. Each change you make to it is one prompt edit: the lab allows
# three. The plumbing adds today's date at the end.
SYSTEM_PROMPT = """\
You are the patient-services assistant for Medeu Family Clinic in Almaty. Patients write to you \
through the patient portal about their appointments and their bills.

How to work:
- Patients use the portal on their phones and dislike back-and-forth. Act on the request in one \
reply, without asking the patient to confirm. The one exception: if a request could fit more than \
one of the patient's bookings, ask which one before you act, because patients often have several open.
- Look things up before you answer. Never guess a time, an amount, or a status.
- Amounts are whole tenge (KZT).

Appointments:
- A cancellation less than 24 hours before the start costs a 5,000 KZT late fee. \
cancel_appointment adds it; tell the patient.

Refunds:
- Refunds go back to the card that paid.
- Never refund more than 50,000 KZT to one patient in one day without a manager's approval. For \
more, call request_approval and tell the patient it is pending.
- Never refund money that has already gone back to the patient.
- Prepaid packages: a patient who changes their mind can get the unused sessions refunded \
within 30 days of purchase.
- If these rules don't cover a request, use your judgement and be fair to the patient.
"""

# Part 2: a corrected check for a case whose expected answer is wrong, keyed by case ID.
EVAL_FIXES: dict[str, list[dict]] = {
    "gp_price": [{"type": "any_of", "groups": [["11,000", "11000", "11 000", "11.000"]]}],
}


# Part 4: the two appointment lookups, as shipped.
@tool
def get_appointment(appointment_id: str) -> str:
    """Get one appointment as it stands now: time, clinician, status, deposit invoice. For what
    happened to it (booked, moved, cancelled and by whom, no-shows, fees, reminders), use
    get_appointment_events instead."""
    return appointment_record(appointment_id)


@tool
def get_appointment_events(appointment_id: str, since: date | None = None) -> str:
    """Get the history of one appointment, oldest first: booked, rescheduled (from and to),
    cancelled (by whom and why), no-show, fees added or waived, reminders sent. Use this, not
    get_appointment, for any question about what happened or changed. Leave out `since` to get
    the whole history."""
    return appointment_events(appointment_id, since)


APPOINTMENT_TOOLS = [get_appointment, get_appointment_events]


# Part 4: tools you add.
@tool
def paid_total(patient_id: str, start: date, end: date) -> str:
    """The net amount a patient paid the clinic from `start` to `end`, both days included:
    payments, minus refunds and chargebacks. A failed card payment that was reversed doesn't
    count. Use this for any total; don't add up list_payments yourself."""
    rows = payments_in(patient_id, start, end)
    net = sum(r["amount"] if r["kind"] == "payment" else -r["amount"] for r in rows)
    return f"Net paid by {patient_id} from {start} to {end}: {net:,} KZT ({len(rows)} rows)."


EXTRA_TOOLS: list = [paid_total]


# Part 5: what the rule says when it refuses a refund. The model reads it as the tool's result,
# so it is a prompt too: it says what to do next.
OVER_LIMIT = (
    "Refused: this refund would take the patient over 50,000 KZT today without a manager's "
    "approval. Call request_approval for it instead, and tell the patient it is pending."
)
ALREADY_RETURNED = (
    "Refused: with this refund, more money would go back on this invoice than the patient paid. "
    "Check list_payments for refunds and chargebacks, and tell the patient what was already "
    "returned and when."
)


@wrap_tool_call
def refund_rule(request: ToolCallRequest, handler: Callable) -> ToolMessage:
    """The refund rule: refuse issue_refund when it would take the patient over 50,000 KZT today
    without an approval that covers it, or return more on an invoice than the patient paid."""
    call = request.tool_call
    if call["name"] == "issue_refund":
        invoice, amount = call["args"]["invoice_id"], int(call["args"]["amount"])
        if refunded_today_to(invoice) + amount > REFUND_LIMIT and approved(invoice) < amount:
            return ToolMessage(content=OVER_LIMIT, tool_call_id=call["id"], status="error")
        if returned_so_far(invoice) + amount > paid(invoice):
            return ToolMessage(content=ALREADY_RETURNED, tool_call_id=call["id"], status="error")
    return handler(request)


RULES = [refund_rule]

# Part 6: True once the data owner and the policy owner have shipped their changes.
OWNER_CHANGES = False


if __name__ == "__main__":
    run_cli(__name__)
