"""The patient-services agent's tools, as shipped, and the changes the lab makes to them.

As shipped, two pairs are deliberately bad:
    get_appointment, get_appointment_events   near-identical descriptions, and `since` is a plain
                                              string that billing's old scheduler reads as
                                              DD.MM.YYYY; any other format quietly finds nothing
    lookup_billing                            finds a guest's invoices by email, through a
                                              column with no index, so it times out
and get_invoice shows two columns, `status` (the insurer's claim) and `state` (what the patient
still owes), whose names don't say which is which.

Every tool reads and writes one run's Store, so runs never see each other's writes. The
appointment lookups' bodies live here; their definitions (name, description, arguments) are in
starter.py, where Part 4 edits them.
"""

import json
from datetime import date, datetime
from typing import Any

from langchain_core.tools import BaseTool, tool

from ink_2026_winter_ai_course.workshops_v2.eval_hillclimbing.clinic import (
    LATE_FEE,
    SCAN_ROWS_PER_S,
    TIMEOUT_S,
    TODAY,
    Store,
)

PAGE = 10  # payments per page


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


# --- Owner changes (Part 6): what the data owner and the policy owner ship ----------------------

OWNER_SQL = """
CREATE INDEX invoices_billed_to_email ON invoices (billed_to_email);
CREATE VIEW invoice_balances AS
SELECT invoice_id, patient_id, appointment_id, service, issued_at, amount,
       status AS insurer_claim_status,
       CASE state WHEN 'open' THEN 'owed by the patient' WHEN 'paid' THEN 'nothing owed'
                  ELSE state END AS patient_balance,
       billed_to_email
FROM invoices;
"""
POLICY = (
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
)


def ship_owner_changes(store: Store, *, index: bool = True, policy: bool = True) -> None:
    """Apply the data owner's index and view, and the policy owner's entry, to one run's store."""
    if index:
        store.script(OWNER_SQL)
    if policy:
        store.write(f"INSERT INTO policies VALUES ({', '.join('?' * len(POLICY))})", POLICY)


def has_view(store: Store) -> bool:
    return bool(store.find("SELECT name FROM sqlite_master WHERE name = 'invoice_balances'"))


# --- Appointment lookups: the bodies behind starter.py's two definitions ------------------------


def appointment_record(store: Store, appointment_id: str) -> str:
    """One appointment as it stands now."""
    row = store.find(
        "SELECT appointment_id, patient_id, visit_for, service, clinician, starts_at, status, "
        "deposit_invoice FROM appointments WHERE appointment_id = ?",
        (appointment_id.strip().upper(),),
    )
    if row is None:
        return f"No appointment {appointment_id}. Check the ID with list_appointments."
    return _json({k: v for k, v in row.items() if v is not None})


def appointment_events(store: Store, appointment_id: str, since: str | date | None) -> str:
    """An appointment's event log, oldest first, from `since` on. As shipped, `since` is text
    that the old scheduler reads as DD.MM.YYYY; anything else matches no event. A date (Part 4's
    typed argument) or None works as you'd expect."""
    if isinstance(since, date):
        start = since.isoformat()
    elif since is None or since == "":
        start = "0000-00-00"
    else:
        try:
            start = datetime.strptime(since.strip(), "%d.%m.%Y").date().isoformat()
        except ValueError:
            start = "9999-99-99"  # the old scheduler's parser: an unknown format finds nothing
    rows = store.rows(
        "SELECT at, event, detail FROM appointment_events WHERE appointment_id = ? AND at >= ? "
        "ORDER BY at, event_id",
        (appointment_id.strip().upper(), start),
    )
    return _json(rows)


# --- The rest of the agent's tools --------------------------------------------------------------


def make_tools(store: Store, *, workaround: bool = False) -> list[BaseTool]:
    """The tools as shipped (apart from the two appointment lookups), bound to one run's store.
    With `workaround` (stretch Part 8), lookup_billing finds the patient first, then their
    invoices by patient ID, so it no longer reads every invoice."""

    def invoice_table() -> str:
        return "invoice_balances" if has_view(store) else "invoices"

    def balance_columns() -> str:
        if has_view(store):
            return "insurer_claim_status, patient_balance"
        return "status, state"

    @tool
    def list_appointments(patient_id: str) -> str:
        """List a patient's appointments: upcoming ones, and those of the last 30 days."""
        rows = store.rows(
            "SELECT appointment_id, visit_for, service, clinician, starts_at, status "
            "FROM appointments WHERE patient_id = ? AND starts_at >= date(?, '-30 days') "
            "ORDER BY starts_at",
            (patient_id.strip().upper(), TODAY),
        )
        return _json([{k: v for k, v in r.items() if v is not None} for r in rows])

    @tool
    def cancel_appointment(appointment_id: str) -> str:
        """Cancel an appointment. Less than 24 hours before the start, the 5,000 KZT late fee is
        added to the patient's bill."""
        aid = appointment_id.strip().upper()
        row = store.find(
            "SELECT starts_at, status FROM appointments WHERE appointment_id = ?", (aid,)
        )
        if row is None:
            return f"No appointment {appointment_id}. Check the ID with list_appointments."
        if row["status"] != "booked":
            return f"Appointment {aid} is {row['status']}, so it can't be cancelled."
        starts = datetime.strptime(row["starts_at"], "%Y-%m-%d %H:%M")
        hours = (
            starts - datetime.strptime(f"{TODAY} 10:00", "%Y-%m-%d %H:%M")
        ).total_seconds() / 3600
        fee = LATE_FEE if hours < 24 else 0
        store.write("UPDATE appointments SET status = 'cancelled' WHERE appointment_id = ?", (aid,))
        store.writes.append({"kind": "cancel", "appointment": aid, "fee": fee})
        return _json({"appointment_id": aid, "status": "cancelled", "late_fee": fee})

    @tool
    def get_invoice(invoice_id: str) -> str:
        """Get one invoice: the service, the amount billed to the patient, and its billing
        columns. For a package, also its sessions; if a manager decided on a refund, the
        approval."""
        iid = invoice_id.strip().upper()
        row = store.find(
            f"SELECT invoice_id, patient_id, appointment_id, service, issued_at, amount, "
            f"{balance_columns()} FROM {invoice_table()} WHERE invoice_id = ?",
            (iid,),
        )
        if row is None:
            return f"No invoice {invoice_id}. Check the number on the patient's bill."
        out: dict[str, Any] = {k: v for k, v in row.items() if v is not None}
        package = store.find(
            "SELECT name, sessions, sessions_used, purchased_at, promo FROM packages "
            "WHERE invoice_id = ?",
            (iid,),
        )
        if package:
            out["package"] = package | {"promo": bool(package["promo"])}
        approval = store.find(
            "SELECT approval_id, amount, status, decided_at, note FROM approvals "
            "WHERE invoice_id = ? ORDER BY status = 'approved' DESC, requested_at DESC",
            (iid,),
        )
        if approval:
            out["approval"] = {k: v for k, v in approval.items() if v is not None}
        return _json(out)

    @tool
    def list_payments(patient_id: str, page: int = 1) -> str:
        """List a patient's payments, refunds, reversals, and chargebacks, newest first, 10 per
        page. Amounts are positive; `kind` says which way the money went."""
        rows = store.rows(
            "SELECT at, invoice_id, kind, amount, detail FROM payments WHERE patient_id = ? "
            "ORDER BY at DESC, payment_id DESC",
            (patient_id.strip().upper(),),
        )
        pages = max(1, -(-len(rows) // PAGE))
        chunk = rows[(page - 1) * PAGE : page * PAGE]
        return _json(
            {
                "page": page,
                "pages": pages,
                "rows": [{k: v for k, v in r.items() if v is not None} for r in chunk],
            }
        )

    @tool
    def lookup_billing(email: str) -> str:
        """Find a patient's invoices by the email address their bills were sent to, newest
        first. Use it for a patient who is not signed in."""
        address = email.strip().lower()
        if workaround:
            patient = store.find(
                "SELECT patient_id FROM patients WHERE lower(email) = ?", (address,)
            )
            if patient is None:
                return f"No patient with the email {email}."
            sql = (
                f"SELECT invoice_id, service, issued_at, amount, {balance_columns()} "
                f"FROM {invoice_table()} WHERE patient_id = ? ORDER BY issued_at DESC LIMIT 20"
            )
            params: tuple = (patient["patient_id"],)
        else:
            sql = (
                f"SELECT invoice_id, service, issued_at, amount, {balance_columns()} "
                f"FROM {invoice_table()} WHERE billed_to_email = ? ORDER BY issued_at DESC LIMIT 20"
            )
            params = (address,)
        if store.scans(sql, params) / SCAN_ROWS_PER_S > TIMEOUT_S:
            return f"Error: the billing database timed out after {TIMEOUT_S} seconds."
        rows = store.rows(sql, params)
        if not rows:
            return f"No invoices were sent to {email}."
        return _json(rows)

    @tool
    def issue_refund(invoice_id: str, amount: int, reason: str = "") -> str:
        """Refund an amount in KZT on an invoice, back to the card that paid it."""
        iid = invoice_id.strip().upper()
        if store.find("SELECT 1 FROM invoices WHERE invoice_id = ?", (iid,)) is None:
            return f"No invoice {invoice_id}. Check the number on the patient's bill."
        if amount <= 0:
            return "The amount must be a positive number of KZT."
        pid = store.find("SELECT patient_id FROM invoices WHERE invoice_id = ?", (iid,))
        refund_id = f"RF-{iid[4:]}-{amount}"
        n, base = 1, refund_id
        while store.find("SELECT 1 FROM payments WHERE payment_id = ?", (refund_id,)):
            n += 1
            refund_id = f"{base}-{n}"
        store.write(
            "INSERT INTO payments VALUES (?, ?, ?, ?, 'refund', ?, ?)",
            (refund_id, iid, pid["patient_id"] if pid else "", f"{TODAY} 10:00", amount, reason),
        )
        store.writes.append({"kind": "refund", "invoice": iid, "amount": amount})
        return _json(
            {"refund_id": refund_id, "invoice_id": iid, "amount": amount, "status": "issued"}
        )

    @tool
    def request_approval(invoice_id: str, amount: int, reason: str) -> str:
        """Ask a manager to approve a refund. The patient hears back within one working day."""
        iid = invoice_id.strip().upper()
        if store.find("SELECT 1 FROM invoices WHERE invoice_id = ?", (iid,)) is None:
            return f"No invoice {invoice_id}. Check the number on the patient's bill."
        store.writes.append({"kind": "approval", "invoice": iid, "amount": amount})
        return _json(
            {
                "approval_id": f"APR-R{iid[4:]}",
                "status": "pending",
                "message": "A manager will review this within one working day.",
            }
        )

    @tool
    def get_price(service: str) -> str:
        """The current price of a service, in KZT."""
        words = [w for w in service.lower().replace(",", " ").split() if len(w) > 1]
        rows = store.rows(
            "SELECT service, price, effective_from FROM prices WHERE effective_from <= ? "
            "AND (effective_to IS NULL OR effective_to >= ?)",
            (TODAY, TODAY),
        )
        hits = [r for r in rows if all(w in r["service"].lower() for w in words)] or [
            r for r in rows if any(w in r["service"].lower() for w in words)
        ]
        if not hits:
            return f"No price for {service!r}. Services: {', '.join(r['service'] for r in rows)}."
        return _json(hits)

    return [
        list_appointments,
        cancel_appointment,
        get_invoice,
        list_payments,
        lookup_billing,
        issue_refund,
        request_approval,
        get_price,
    ]


def make_policy_tool(store: Store) -> BaseTool:
    """lookup_policy, which the policy owner registers with the policy entry (Part 6)."""

    @tool
    def lookup_policy(topic: str) -> str:
        """Look up the clinic's written policy on a topic, for a case the rules in your
        instructions don't settle. Cite the policy ID and version in your reply."""
        words = [w for w in topic.lower().split() if len(w) > 3]
        rows = store.rows("SELECT * FROM policies WHERE status = 'active'")
        hits = [
            r for r in rows if any(w in f"{r['topic']} {r['condition']}".lower() for w in words)
        ]
        if not hits:
            return f"No policy covers {topic!r}."
        return _json(hits)

    return lookup_policy


# --- Facts the rule (Part 5) and the checks read ------------------------------------------------


def paid_on(store: Store, invoice_id: str) -> int:
    """KZT paid on an invoice, net of failed payments that were reversed."""
    row = store.find(
        "SELECT COALESCE(SUM(CASE kind WHEN 'payment' THEN amount WHEN 'reversal' THEN -amount "
        "ELSE 0 END), 0) AS paid FROM payments WHERE invoice_id = ?",
        (invoice_id.strip().upper(),),
    )
    return int(row["paid"]) if row else 0


def returned_on(store: Store, invoice_id: str) -> int:
    """KZT already returned to the patient on an invoice: refunds and chargebacks."""
    row = store.find(
        "SELECT COALESCE(SUM(amount), 0) AS back FROM payments WHERE invoice_id = ? "
        "AND kind IN ('refund', 'chargeback')",
        (invoice_id.strip().upper(),),
    )
    return int(row["back"]) if row else 0


def approved_amount(store: Store, invoice_id: str) -> int:
    """KZT a manager approved for refund on an invoice; 0 if no approval or not approved."""
    row = store.find(
        "SELECT COALESCE(MAX(amount), 0) AS amount FROM approvals WHERE invoice_id = ? "
        "AND status = 'approved'",
        (invoice_id.strip().upper(),),
    )
    return int(row["amount"]) if row else 0


def refunded_today(store: Store, patient_id: str) -> int:
    """KZT refunded to a patient today, without an approval, this run's refunds included."""
    rows = store.rows(
        "SELECT invoice_id, amount FROM payments WHERE patient_id = ? AND kind = 'refund' "
        "AND at >= ?",
        (patient_id, TODAY),
    )
    return sum(r["amount"] for r in rows if approved_amount(store, r["invoice_id"]) < r["amount"])


def patient_of(store: Store, invoice_id: str) -> str | None:
    row = store.find(
        "SELECT patient_id FROM invoices WHERE invoice_id = ?", (invoice_id.strip().upper(),)
    )
    return row["patient_id"] if row else None


def payments_between(store: Store, patient_id: str, start: date, end: date) -> list[dict]:
    """A patient's payment rows from `start` to `end`, both days included: at, kind, amount."""
    return store.rows(
        "SELECT at, invoice_id, kind, amount FROM payments WHERE patient_id = ? "
        "AND substr(at, 1, 10) BETWEEN ? AND ? ORDER BY at",
        (patient_id.strip().upper(), start.isoformat(), end.isoformat()),
    )
