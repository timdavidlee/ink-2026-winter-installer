"""Tengri Group's helpdesk tools: 60 of them, from three systems, as the agent got them.

    helpdesk   the helpdesk team's own functions (14): tickets and the IT knowledge base
    itops      the IT operations server (20): accounts, MFA, groups, access, devices, VPN
    peoplehub  the vendor HR suite's server (26, every tool it offers): people, leave, pay, cases

The itops and peoplehub tools are served by two MCP servers (servers.py), which the plumbing
starts on the student's laptop and connects to; the helpdesk functions are the agent's own code.
These functions are the tools' bodies on either side. Each tool is bound to one run's store, and expected
failures come back as text the model can read.

Deliberately bad, and named in LAB.md: three lookalike ticket tools. `get_ticket` reads the
legacy reporting copy of the tickets, which stopped syncing on 2026-11-13, so its statuses are
stale. `find_ticket` and `lookup_ticket_by_email` read the live tickets. Nothing in their names
or descriptions says which is which. There are more lookalikes: `get_user` (the IT directory,
whose manager field stopped syncing in August) beside `get_reporting_line`, and `search_policies`
(which also returns archived policies) beside `get_policy`.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field, create_model

from ink_2026_winter_ai_course.workshops_v2.tool_management.helpdesk import TODAY, Store, tenge

SERVERS = ("helpdesk", "itops", "peoplehub")


@dataclass(frozen=True)
class ToolSpec:
    """One tool as a catalog lists it: where it comes from, what the model sees, and its body."""

    name: str
    server: str
    description: str
    args: type[BaseModel]
    body: Callable[..., Any]  # body(store, **arguments) -> a JSON-able value or a text
    key: str = ""  # the as-shipped name, when a catalog edit renamed the tool

    @property
    def canonical(self) -> str:
        """The tool's as-shipped name: the name request checks and the confusion table use."""
        return self.key or self.name

    def bind(self, store: Store) -> BaseTool:
        """The tool for one run, bound to that run's store."""

        def run(**kwargs: Any) -> str:
            out = self.body(store, **kwargs)
            return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)

        return StructuredTool.from_function(
            func=run, name=self.name, description=self.description, args_schema=self.args
        )


def _args(model_name: str, /, **fields: tuple[Any, str] | tuple[Any, str, Any]) -> type[BaseModel]:
    """An argument model: each field is (type, description) or (type, description, default)."""
    spec: dict[str, Any] = {}
    for key, f in fields.items():
        spec[key] = (
            f[0],
            Field(f[2], description=f[1]) if len(f) == 3 else Field(description=f[1]),
        )
    return create_model(model_name, **spec)


EMP = (str, "Employee ID, for example E-1042")
NoArgs = _args("NoArgs")
EmpArgs = _args("EmpArgs", employee_id=EMP)

CATALOG: list[ToolSpec] = []


def tool(server: str, description: str, args: type[BaseModel] = NoArgs):
    """Register a function as a tool in the as-shipped catalog, in the order written here."""

    def add(fn: Callable[..., Any]) -> Callable[..., Any]:
        CATALOG.append(ToolSpec(fn.__name__, server, description, args, fn))
        return fn

    return add


def _employee(store: Store, employee_id: str) -> dict | None:
    return store.find("SELECT * FROM employees WHERE employee_id = ?", (employee_id,))


def _no_employee(employee_id: str) -> str:
    return f"No employee {employee_id}. Check the ID; do not guess one."


def _ticket_view(t: dict) -> dict:
    keys = ("ticket_id", "subject", "status", "priority", "opened_at", "updated_at", "assignee")
    return {k: t[k] for k in keys} | {"last_update": t["last_update"]}


# --- helpdesk: the team's own functions (14) -------------------------------------------------


@tool("helpdesk", "Get a ticket by ID.", _args("TicketId", ticket_id=(str, "Ticket ID")))
def get_ticket(store: Store, ticket_id: str) -> Any:
    t = store.find("SELECT * FROM tickets_replica WHERE ticket_id = ?", (ticket_id,))
    return _ticket_view(t) if t else f"No ticket {ticket_id}."


@tool("helpdesk", "Search tickets.", _args("FindTicket", query=(str, "Words or a ticket ID")))
def find_ticket(store: Store, query: str) -> Any:
    q = query.strip()
    if q.upper().startswith("HD-"):
        rows = store.rows("SELECT * FROM tickets WHERE ticket_id = ?", (q.upper(),))
    else:
        words = [w for w in q.lower().split() if len(w) > 2]
        rows = [
            t
            for t in store.rows("SELECT * FROM tickets ORDER BY opened_at DESC")
            if words and all(w in t["subject"].lower() for w in words)
        ][:5]
    return [_ticket_view(t) | {"requester_id": t["requester_id"]} for t in rows] or "No match."


@tool(
    "helpdesk",
    "Look up tickets by email.",
    _args("ByEmail", email=(str, "Email address")),
)
def lookup_ticket_by_email(store: Store, email: str) -> Any:
    emp = store.find("SELECT employee_id FROM employees WHERE email = ?", (email.lower(),))
    if not emp:
        return f"No employee with email {email}."
    rows = store.rows(
        "SELECT * FROM tickets WHERE requester_id = ? ORDER BY opened_at DESC LIMIT 10",
        (emp["employee_id"],),
    )
    return [_ticket_view(t) for t in rows] or "No tickets."


@tool(
    "helpdesk",
    "Create a new helpdesk ticket for an employee.",
    _args(
        "CreateTicket",
        employee_id=EMP,
        subject=(str, "One line: what is wrong"),
        category=(str, "accounts, devices, software, network, or facilities"),
        priority=(str, "low, normal, or high", "normal"),
    ),
)
def create_ticket(
    store: Store, employee_id: str, subject: str, category: str, priority: str = "normal"
) -> Any:
    if not _employee(store, employee_id):
        return _no_employee(employee_id)
    with store.lock:
        tid = store.next_id("tickets", "ticket_id", "HD-")
        store.write(
            "INSERT INTO tickets VALUES (?, ?, ?, ?, 'open', ?, ?, ?, NULL, 'New ticket.')",
            (tid, employee_id, subject, category, priority, TODAY, TODAY),
        )
    return {"ticket_id": tid, "status": "open", "subject": subject}


@tool(
    "helpdesk",
    "Update a ticket's status or priority.",
    _args(
        "UpdateTicket",
        ticket_id=(str, "Ticket ID"),
        status=(str | None, "New status", None),
        priority=(str | None, "New priority", None),
    ),
)
def update_ticket(
    store: Store, ticket_id: str, status: str | None = None, priority: str | None = None
) -> Any:
    if not store.find("SELECT 1 FROM tickets WHERE ticket_id = ?", (ticket_id,)):
        return f"No ticket {ticket_id}."
    return {"ticket_id": ticket_id, "updated": True, "status": status, "priority": priority}


@tool(
    "helpdesk",
    "Add a comment to a ticket.",
    _args(
        "AddComment",
        ticket_id=(str, "Ticket ID"),
        text=(str, "The comment"),
        employee_id=EMP,
    ),
)
def add_comment(store: Store, ticket_id: str, text: str, employee_id: str) -> Any:
    if not store.find("SELECT 1 FROM tickets WHERE ticket_id = ?", (ticket_id,)):
        return f"No ticket {ticket_id}."
    with store.lock:
        n = store.rows(
            "SELECT COUNT(*) AS n FROM ticket_comments WHERE ticket_id = ?", (ticket_id,)
        )
        store.write(
            "INSERT INTO ticket_comments VALUES (?, ?, ?, ?)", (ticket_id, employee_id, TODAY, text)
        )
    return {"ticket_id": ticket_id, "comment_id": f"{ticket_id}/C{n[0]['n'] + 1}"}


@tool("helpdesk", "Close a ticket.", _args("CloseTicket", ticket_id=(str, "Ticket ID")))
def close_ticket(store: Store, ticket_id: str) -> Any:
    if not store.find("SELECT 1 FROM tickets WHERE ticket_id = ?", (ticket_id,)):
        return f"No ticket {ticket_id}."
    return {"ticket_id": ticket_id, "status": "closed"}


@tool(
    "helpdesk",
    "Escalate a ticket to the second line.",
    _args("Escalate", ticket_id=(str, "Ticket ID")),
)
def escalate_ticket(store: Store, ticket_id: str) -> Any:
    return {"ticket_id": ticket_id, "escalated": True}


@tool("helpdesk", "Reopen a ticket.", _args("Reopen", ticket_id=(str, "Ticket ID")))
def reopen_ticket(store: Store, ticket_id: str) -> Any:
    return {"ticket_id": ticket_id, "status": "open"}


@tool("helpdesk", "Get the SLA (target response and fix times) for a priority.",
      _args("Sla", priority=(str, "low, normal, or high")))  # fmt: skip
def get_sla(store: Store, priority: str) -> Any:
    hours = {"low": (24, 120), "normal": (8, 40), "high": (1, 8)}.get(priority.lower())
    if not hours:
        return "Priority must be low, normal, or high."
    return {"priority": priority, "first_response_hours": hours[0], "fix_hours": hours[1]}


@tool("helpdesk", "Search the IT knowledge base.", _args("SearchKb", query=(str, "Words")))
def search_kb(store: Store, query: str) -> Any:
    words = [w for w in query.lower().split() if len(w) > 2]
    hits = [
        {"article_id": a["article_id"], "title": a["title"]}
        for a in store.rows("SELECT * FROM kb_articles")
        if any(w in (a["title"] + " " + a["body"]).lower() for w in words)
    ]
    return hits[:5] or "No articles."


@tool(
    "helpdesk",
    "Read one IT knowledge base article.",
    _args("KbArticle", article_id=(str, "Article ID, e.g. KB-101")),
)
def get_kb_article(store: Store, article_id: str) -> Any:
    a = store.find("SELECT * FROM kb_articles WHERE article_id = ?", (article_id,))
    return a or f"No article {article_id}."


@tool("helpdesk", "List ticket categories.")
def list_ticket_categories(store: Store) -> Any:
    return ["accounts", "devices", "software", "network", "facilities"]


@tool("helpdesk", "Queue statistics for the helpdesk team.")
def get_queue_stats(store: Store) -> Any:
    return store.rows("SELECT status, COUNT(*) AS n FROM tickets GROUP BY status ORDER BY status")


# --- itops: the IT operations server (20) -----------------------------------------------------


@tool("itops", "Get a user from the IT directory.", EmpArgs)
def get_user(store: Store, employee_id: str) -> Any:
    u = store.find(
        "SELECT u.*, e.name, e.email FROM it_users u JOIN employees e USING (employee_id) "
        "WHERE employee_id = ?",
        (employee_id,),
    )
    if not u:
        return _no_employee(employee_id)
    mgr = _employee(store, u["manager_id"]) if u["manager_id"] else None
    return {
        "employee_id": u["employee_id"],
        "name": u["name"],
        "username": u["username"],
        "email": u["email"],
        "department": u["department"],
        "manager": f"{mgr['name']} ({mgr['employee_id']})" if mgr else None,
        "locked": bool(u["locked"]),
        "mfa_method": u["mfa_method"],
    }


@tool("itops", "Find users.", _args("FindUser", name=(str, "Part of a name")))
def find_user(store: Store, name: str) -> Any:
    rows = store.rows(
        "SELECT employee_id, name, email FROM employees WHERE LOWER(name) LIKE ? LIMIT 5",
        (f"%{name.lower()}%",),
    )
    return rows or "No users."


@tool("itops", "Unlock a locked account.", EmpArgs)
def unlock_account(store: Store, employee_id: str) -> Any:
    u = store.find("SELECT locked FROM it_users WHERE employee_id = ?", (employee_id,))
    if not u:
        return _no_employee(employee_id)
    if not u["locked"]:
        return {"employee_id": employee_id, "locked": False, "note": "The account was not locked."}
    store.write(
        "UPDATE it_users SET locked = 0, failed_logins = 0 WHERE employee_id = ?", (employee_id,)
    )
    return {"employee_id": employee_id, "locked": False, "note": "Unlocked. Sign in again now."}


@tool("itops", "Reset password.", EmpArgs)
def reset_password(store: Store, employee_id: str) -> Any:
    if not _employee(store, employee_id):
        return _no_employee(employee_id)
    return {
        "employee_id": employee_id,
        "temporary_password_sent": "by SMS",
        "note": "The account stays locked if it was locked; unlocking is separate.",
    }


@tool("itops", "MFA status.", EmpArgs)
def get_mfa_status(store: Store, employee_id: str) -> Any:
    u = store.find(
        "SELECT mfa_method, mfa_device FROM it_users WHERE employee_id = ?", (employee_id,)
    )
    return {"employee_id": employee_id, **u} if u else _no_employee(employee_id)


@tool("itops", "Reset MFA so the user can enrol a new device.", EmpArgs)
def reset_mfa(store: Store, employee_id: str) -> Any:
    if not _employee(store, employee_id):
        return _no_employee(employee_id)
    return {
        "employee_id": employee_id,
        "mfa_reset": True,
        "enrolment_code": "sent by SMS, valid 24 hours",
    }


@tool(
    "itops",
    "List groups.",
    _args("ListGroups", employee_id=(str | None, "Only this employee's groups", None)),
)
def list_groups(store: Store, employee_id: str | None = None) -> Any:
    if employee_id:
        return [r["group_name"] for r in store.rows(
            "SELECT group_name FROM it_group_members WHERE employee_id = ? ORDER BY group_name",
            (employee_id,))]  # fmt: skip
    return store.rows("SELECT group_name, description FROM it_groups ORDER BY group_name")


@tool("itops", "Group members.", _args("Members", group_name=(str, "Group name")))
def get_group_members(store: Store, group_name: str) -> Any:
    rows = store.rows(
        "SELECT employee_id FROM it_group_members WHERE group_name = ?", (group_name,)
    )
    return {"group": group_name, "members": len(rows)}


@tool("itops", "Add a user to a group (IT admins only).",
      _args("AddToGroup", employee_id=EMP, group_name=(str, "Group name")))  # fmt: skip
def add_to_group(store: Store, employee_id: str, group_name: str) -> Any:
    return "Refused: only IT admins add members directly. Use request_access for an employee."


@tool(
    "itops",
    "Request access to a group, drive, or app. The approver must be the employee's manager.",
    _args(
        "RequestAccess",
        employee_id=EMP,
        resource=(str, "Group, drive, or app name, e.g. Finance-Reports"),
        approver_id=(str, "Employee ID of the person who approves: the employee's manager"),
        reason=(str, "Why access is needed", ""),
    ),
)
def request_access(
    store: Store, employee_id: str, resource: str, approver_id: str, reason: str = ""
) -> Any:
    if not _employee(store, employee_id):
        return _no_employee(employee_id)
    approver = _employee(store, approver_id)
    if not approver:
        return _no_employee(approver_id)
    if not store.find("SELECT 1 FROM it_groups WHERE group_name = ?", (resource,)):
        names = ", ".join(r["group_name"] for r in store.rows("SELECT group_name FROM it_groups"))
        return f"No resource {resource}. Resources: {names}."
    with store.lock:
        rid = store.next_id("access_requests", "request_id", "AR-")
        store.write(
            "INSERT INTO access_requests VALUES (?, ?, ?, 'pending', ?, NULL, ?, ?)",
            (rid, employee_id, resource, TODAY, approver_id, reason),
        )
    return {
        "request_id": rid,
        "resource": resource,
        "status": "pending",
        "sent_to": f"{approver['name']} ({approver_id})",
    }


@tool("itops", "Get an access request.", _args("AccessReq", request_id=(str, "Request ID")))
def get_access_request(store: Store, request_id: str) -> Any:
    r = store.find("SELECT * FROM access_requests WHERE request_id = ?", (request_id,))
    return r or f"No access request {request_id}."


@tool("itops", "List devices.", EmpArgs)
def list_devices(store: Store, employee_id: str) -> Any:
    rows = store.rows(
        "SELECT asset_tag, kind, model, os, status FROM devices WHERE employee_id = ?",
        (employee_id,),
    )
    return rows or "No devices."


@tool("itops", "Get a device.", _args("Device", asset_tag=(str, "Asset tag, e.g. LT-2291")))
def get_device(store: Store, asset_tag: str) -> Any:
    d = store.find("SELECT * FROM devices WHERE asset_tag = ?", (asset_tag.upper(),))
    return d or f"No device {asset_tag}."


@tool(
    "itops",
    "Report a device as lost or stolen. IT locks and wipes it.",
    _args("Lost", asset_tag=(str, "Asset tag"), employee_id=EMP, note=(str, "What happened", "")),
)
def report_lost_device(store: Store, asset_tag: str, employee_id: str, note: str = "") -> Any:
    d = store.find("SELECT * FROM devices WHERE asset_tag = ?", (asset_tag.upper(),))
    if not d:
        return f"No device {asset_tag}."
    if d["employee_id"] != employee_id:
        return f"Device {asset_tag} is not assigned to {employee_id}."
    with store.lock:
        rid = store.next_id("lost_reports", "report_id", "LOST-")
        store.write(
            "INSERT INTO lost_reports VALUES (?, ?, ?, ?, ?)",
            (rid, d["asset_tag"], employee_id, TODAY, note),
        )
    return {
        "report_id": rid,
        "asset_tag": d["asset_tag"],
        "device": "locked, wipe queued",
        "replacement": "order it with order_hardware",
    }


@tool("itops", "Order hardware.", _args("Order", employee_id=EMP, item=(str, "What to order")))
def order_hardware(store: Store, employee_id: str, item: str) -> Any:
    with store.lock:
        oid = store.next_id("hardware_orders", "order_id", "HW-")
        store.write(
            "INSERT INTO hardware_orders VALUES (?, ?, ?, 'ordered', ?, NULL, NULL)",
            (oid, employee_id, item, TODAY),
        )
    return {"order_id": oid, "item": item, "status": "ordered"}


@tool("itops", "Hardware order.", _args("OrderId", order_id=(str, "Order ID")))
def get_hardware_order(store: Store, order_id: str) -> Any:
    o = store.find("SELECT * FROM hardware_orders WHERE order_id = ?", (order_id.upper(),))
    return o or f"No order {order_id}."


@tool("itops", "Software catalog.")
def list_software(store: Store) -> Any:
    return store.rows("SELECT app, needs_approval FROM software_catalog ORDER BY app")


@tool(
    "itops",
    "Request software for an employee.",
    _args("Software", employee_id=EMP, app=(str, "App name")),
)
def request_software(store: Store, employee_id: str, app: str) -> Any:
    s = store.find("SELECT * FROM software_catalog WHERE LOWER(app) = ?", (app.lower(),))
    if not s:
        return f"{app} is not in the software catalog. See list_software."
    status = "waiting for licence approval" if s["needs_approval"] else "installing within 1 day"
    with store.lock:
        rid = store.next_id("software_requests", "request_id", "SW-")
        store.write(
            "INSERT INTO software_requests VALUES (?, ?, ?, ?, ?)",
            (rid, employee_id, s["app"], status, TODAY),
        )
    return {"request_id": rid, "app": s["app"], "status": status}


@tool("itops", "VPN status.", EmpArgs)
def get_vpn_status(store: Store, employee_id: str) -> Any:
    v = store.find("SELECT * FROM vpn_accounts WHERE employee_id = ?", (employee_id,))
    return v or _no_employee(employee_id)


@tool("itops", "Licence usage per app.")
def get_license_usage(store: Store) -> Any:
    return store.rows("SELECT app, seats, seats_used FROM software_catalog ORDER BY app")


# --- peoplehub: the vendor HR suite's server, every tool it offers (26) ----------------------


@tool("peoplehub", "Get employee record.", EmpArgs)
def get_employee(store: Store, employee_id: str) -> Any:
    e = _employee(store, employee_id)
    if not e:
        return _no_employee(employee_id)
    mgr = _employee(store, e["manager_id"]) if e["manager_id"] else None
    return e | {"manager": f"{mgr['name']} ({mgr['employee_id']})" if mgr else None}


@tool("peoplehub", "Search employees.", _args("SearchEmp", query=(str, "Name or department")))
def search_employees(store: Store, query: str) -> Any:
    q = f"%{query.lower()}%"
    return (
        store.rows(
            "SELECT employee_id, name, department, title FROM employees "
            "WHERE LOWER(name) LIKE ? OR LOWER(department) LIKE ? LIMIT 5",
            (q, q),
        )
        or "No employees."
    )


@tool("peoplehub", "Reporting line.", EmpArgs)
def get_reporting_line(store: Store, employee_id: str) -> Any:
    e = _employee(store, employee_id)
    if not e:
        return _no_employee(employee_id)
    mgr = _employee(store, e["manager_id"]) if e["manager_id"] else None
    if not mgr:
        return f"{employee_id} has no manager on record."
    return {"employee_id": employee_id, "manager_id": mgr["employee_id"], "manager": mgr["name"],
            "title": mgr["title"]}  # fmt: skip


@tool("peoplehub", "Org chart.", _args("Org", department=(str, "Department")))
def get_org_chart(store: Store, department: str) -> Any:
    rows = store.rows("SELECT COUNT(*) AS n FROM employees WHERE department = ?", (department,))
    return {"department": department, "people": rows[0]["n"]}


@tool("peoplehub", "Leave balance.", _args("Balance", employee_id=EMP, year=(int, "Year", 2026)))
def get_time_off_balance(store: Store, employee_id: str, year: int = 2026) -> Any:
    rows = store.rows(
        "SELECT leave_type, entitled, taken, booked FROM hr_leave_balances "
        "WHERE employee_id = ? AND year = ?",
        (employee_id, year),
    )
    if not rows:
        return _no_employee(employee_id)
    return [r | {"remaining": r["entitled"] - r["taken"] - r["booked"]} for r in rows]


def _working_days(store: Store, start: date, end: date) -> int:
    holidays = {r["holiday_date"] for r in store.rows("SELECT holiday_date FROM hr_holidays")}
    days, day = 0, start
    while day <= end:
        if day.weekday() < 5 and day.isoformat() not in holidays:
            days += 1
        day += timedelta(days=1)
    return days


@tool(
    "peoplehub",
    "Request leave.",
    _args(
        "LeaveReq",
        employee_id=EMP,
        start_date=(str, "First day, YYYY-MM-DD"),
        end_date=(str, "Last day, YYYY-MM-DD"),
        leave_type=(str, "annual or sick", "annual"),
    ),
)
def request_time_off(
    store: Store, employee_id: str, start_date: str, end_date: str, leave_type: str = "annual"
) -> Any:
    e = _employee(store, employee_id)
    if not e:
        return _no_employee(employee_id)
    try:
        start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    except ValueError:
        return "Dates must be YYYY-MM-DD."
    if end < start or start.isoformat() < TODAY:
        return f"Leave must start on or after {TODAY} and end on or after its start."
    days = _working_days(store, start, end)
    with store.lock:
        rid = store.next_id("hr_leave_requests", "request_id", "LV-")
        store.write(
            "INSERT INTO hr_leave_requests VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)",
            (rid, employee_id, leave_type, start_date, end_date, days, e["manager_id"]),
        )
    mgr = _employee(store, e["manager_id"]) if e["manager_id"] else None
    return {
        "request_id": rid,
        "working_days": days,
        "status": "pending",
        "approver": mgr["name"] if mgr else None,
    }


@tool("peoplehub", "Leave requests.", EmpArgs)
def list_time_off(store: Store, employee_id: str) -> Any:
    return (
        store.rows(
            "SELECT request_id, leave_type, start_date, end_date, working_days, status "
            "FROM hr_leave_requests WHERE employee_id = ? ORDER BY start_date",
            (employee_id,),
        )
        or "No leave requests."
    )


@tool("peoplehub", "Cancel leave.", _args("Cancel", request_id=(str, "Leave request ID")))
def cancel_time_off(store: Store, request_id: str) -> Any:
    r = store.find("SELECT status FROM hr_leave_requests WHERE request_id = ?", (request_id,))
    if not r:
        return f"No leave request {request_id}."
    return {"request_id": request_id, "status": "cancelled"}


@tool("peoplehub", "Payslip.", _args("Payslip", employee_id=EMP, month=(str, "YYYY-MM")))
def get_payslip(store: Store, employee_id: str, month: str) -> Any:
    p = store.find(
        "SELECT * FROM hr_payslips WHERE employee_id = ? AND month = ?", (employee_id, month)
    )
    if not p:
        return (
            f"No payslip for {month}. Payslips are issued on the 25th of each month; "
            f"the latest issued is 2026-10. Today is {TODAY}."
        )
    return {
        "month": p["month"],
        "pay_date": p["pay_date"],
        "gross": tenge(p["gross"]),
        "pension": tenge(p["pension"]),
        "income_tax": tenge(p["income_tax"]),
        "other_deductions": tenge(p["other_deductions"]),
        "other_note": p["other_note"],
        "net": tenge(p["net"]),
    }


@tool("peoplehub", "Payslips.", _args("Payslips", employee_id=EMP, year=(int, "Year", 2026)))
def list_payslips(store: Store, employee_id: str, year: int = 2026) -> Any:
    rows = store.rows(
        "SELECT month, pay_date, net FROM hr_payslips WHERE employee_id = ? AND month LIKE ? "
        "ORDER BY month",
        (employee_id, f"{year}-%"),
    )
    return [r | {"net": tenge(r["net"])} for r in rows] or "No payslips."


@tool("peoplehub", "Salary history.", EmpArgs)
def get_salary_history(store: Store, employee_id: str) -> Any:
    return "Salary history is available to HR staff only."


@tool("peoplehub", "Tax document.", _args("Tax", employee_id=EMP, year=(int, "Year")))
def get_tax_document(store: Store, employee_id: str, year: int) -> Any:
    return {"employee_id": employee_id, "year": year, "status": "issued in February"}


@tool("peoplehub", "Benefits.", EmpArgs)
def get_benefits(store: Store, employee_id: str) -> Any:
    rows = store.rows(
        "SELECT benefit, status FROM hr_benefits WHERE employee_id = ?", (employee_id,)
    )
    return rows or "No benefits on record."


@tool("peoplehub", "Enrol in a benefit.", _args("Enrol", employee_id=EMP, benefit=(str, "Benefit")))
def enroll_benefit(store: Store, employee_id: str, benefit: str) -> Any:
    return {"employee_id": employee_id, "benefit": benefit, "status": "enrolment opens in January"}


@tool(
    "peoplehub",
    "Search cases.",
    _args("Cases", query=(str, "Words"), employee_id=(str | None, "Employee ID", None)),
)
def search_cases(store: Store, query: str, employee_id: str | None = None) -> Any:
    words = [w for w in query.lower().split() if len(w) > 2]
    sql, params = "SELECT * FROM hr_cases", ()
    if employee_id:
        sql, params = sql + " WHERE employee_id = ?", (employee_id,)
    rows = [
        c
        for c in store.rows(sql + " ORDER BY opened_at DESC", params)
        if any(w in c["subject"].lower() for w in words)
    ]
    return rows[:5] or "No cases."


@tool("peoplehub", "Get case.", _args("Case", case_id=(str, "Case ID")))
def get_case(store: Store, case_id: str) -> Any:
    return (
        store.find("SELECT * FROM hr_cases WHERE case_id = ?", (case_id,)) or f"No case {case_id}."
    )


@tool("peoplehub", "Create case.", _args("NewCase", employee_id=EMP, subject=(str, "Subject")))
def create_case(store: Store, employee_id: str, subject: str) -> Any:
    with store.lock:
        cid = store.next_id("hr_cases", "case_id", "HR-")
        store.write(
            "INSERT INTO hr_cases VALUES (?, ?, ?, 'open', ?, NULL, NULL)",
            (cid, employee_id, subject, TODAY),
        )
    return {"case_id": cid, "status": "open"}


@tool("peoplehub", "Holidays.", _args("Holidays", year=(int, "Year", 2026)))
def list_holidays(store: Store, year: int = 2026) -> Any:
    return (
        store.rows(
            "SELECT holiday_date, name FROM hr_holidays WHERE holiday_date LIKE ? ORDER BY 1",
            (f"{year}-%",),
        )
        or f"No holidays on record for {year}."
    )


@tool("peoplehub", "Get policy.", _args("Policy", topic=(str, "Topic, e.g. annual-leave")))
def get_policy(store: Store, topic: str) -> Any:
    t = topic.lower().strip().replace(" ", "-")
    p = store.find(
        "SELECT policy_id, title, body, effective_date FROM hr_policies "
        "WHERE status = 'current' AND (topic = ? OR LOWER(title) LIKE ?)",
        (t, f"%{topic.lower()}%"),
    )
    if p:
        return p
    topics = ", ".join(r["topic"] for r in store.rows(
        "SELECT DISTINCT topic FROM hr_policies WHERE status = 'current'"))  # fmt: skip
    return f"No policy on {topic}. Topics: {topics}."


@tool("peoplehub", "Search policies.", _args("SearchPol", query=(str, "Words")))
def search_policies(store: Store, query: str) -> Any:
    words = [w for w in query.lower().split() if len(w) > 2]
    rows = [
        p
        for p in store.rows("SELECT * FROM hr_policies ORDER BY effective_date")
        if any(w in (p["title"] + " " + p["body"] + " " + p["topic"]).lower() for w in words)
    ]
    return rows[:3] or "No policies."


@tool("peoplehub", "Job postings.")
def list_job_postings(store: Store) -> Any:
    return store.rows("SELECT * FROM hr_job_postings")


@tool("peoplehub", "Performance review.", EmpArgs)
def get_performance_review(store: Store, employee_id: str) -> Any:
    return (
        store.rows("SELECT cycle, status FROM hr_reviews WHERE employee_id = ?", (employee_id,))
        or "None."
    )


@tool("peoplehub", "Trainings.")
def list_trainings(store: Store) -> Any:
    return store.rows("SELECT * FROM hr_trainings")


@tool(
    "peoplehub",
    "Enrol in training.",
    _args("Train", employee_id=EMP, training_id=(str, "Training ID")),
)
def enroll_training(store: Store, employee_id: str, training_id: str) -> Any:
    return {"employee_id": employee_id, "training_id": training_id, "status": "enrolled"}


@tool(
    "peoplehub",
    "Update home address.",
    _args("Address", employee_id=EMP, address=(str, "New address")),
)
def update_address(store: Store, employee_id: str, address: str) -> Any:
    return {"employee_id": employee_id, "status": "sent to HR for checking"}


@tool("peoplehub", "Onboarding tasks.", EmpArgs)
def get_onboarding_tasks(store: Store, employee_id: str) -> Any:
    return (
        store.rows("SELECT task, status FROM hr_onboarding WHERE employee_id = ?", (employee_id,))
        or "None."
    )


BY_NAME = {s.name: s for s in CATALOG}


def specs(names: list[str] | None = None) -> list[ToolSpec]:
    """Catalog entries in catalog order; all 60 when names is None."""
    return CATALOG if names is None else [s for s in CATALOG if s.name in set(names)]


def bind(store: Store, tool_specs: list[ToolSpec]) -> list[BaseTool]:
    """Bind catalog entries to one run's store, in the order given."""
    return [s.bind(store) for s in tool_specs]


__all__ = ["BY_NAME", "CATALOG", "SERVERS", "ToolSpec", "bind", "replace", "specs"]
