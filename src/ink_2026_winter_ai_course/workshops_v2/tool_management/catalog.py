"""The two catalogs the lab measures: the 60 tools as shipped, and the Part 2 edit, finished for
you. PART2.diff shows the edit tool by tool; read it before you switch to it.

The Part 2 edit (lecture slide 4), in the order it was made:
1. Allowlist the vendor's HR server (PeopleHub): keep the 8 tools the requests need, of its 26.
2. Prefix that server's tools with its system, `hr_`, as an MCP client can do per server.
3. Merge the worst lookalike cluster, the three ticket lookups (`get_ticket`, `find_ticket`,
   `lookup_ticket_by_email`), into one `helpdesk_search_tickets` with filters, and give it a
   description that says when to use it and when not to (a tie-breaker).
4. Delete the helpdesk and IT tools that no request in the baseline traces ever called.
"""

from dataclasses import replace
from typing import Any

from ink_2026_winter_ai_course.workshops_v2.tool_management.helpdesk import Store
from ink_2026_winter_ai_course.workshops_v2.tool_management.lab_tools import (
    BY_NAME,
    CATALOG,
    ToolSpec,
    _args,
    _ticket_view,
)

HR_KEEP = [
    "get_employee",
    "get_reporting_line",
    "get_time_off_balance",
    "request_time_off",
    "list_holidays",
    "get_payslip",
    "list_payslips",
    "get_policy",
]
HR_PREFIX = "hr_"
MERGED = ["get_ticket", "find_ticket", "lookup_ticket_by_email"]
NEVER_CALLED = [
    "update_ticket",
    "close_ticket",
    "escalate_ticket",
    "reopen_ticket",
    "get_sla",
    "list_ticket_categories",
    "get_queue_stats",
    "find_user",
    "get_group_members",
    "add_to_group",
    "get_license_usage",
]


def search_tickets(
    store: Store,
    ticket_id: str | None = None,
    requester_email: str | None = None,
    words: str | None = None,
    status: str | None = None,
) -> Any:
    """The merged ticket lookup: live tickets, filtered by any of ID, requester, words, status."""
    sql, params = "SELECT t.* FROM tickets t JOIN employees e ON e.employee_id = t.requester_id", []
    where = []
    if ticket_id:
        where.append("t.ticket_id = ?")
        params.append(ticket_id.strip().upper())
    if requester_email:
        where.append("e.email = ?")
        params.append(requester_email.strip().lower())
    if status:
        where.append("t.status = ?")
        params.append(status)
    if not where and not words:
        return "Give at least one filter: ticket_id, requester_email, words, or status."
    sql += (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY t.opened_at DESC"
    rows = store.rows(sql, tuple(params))
    if words:
        ws = [w for w in words.lower().split() if len(w) > 2]
        rows = [t for t in rows if all(w in t["subject"].lower() for w in ws)]
    return [_ticket_view(t) for t in rows[:10]] or "No tickets match."


SEARCH_TICKETS = ToolSpec(
    "helpdesk_search_tickets",
    "helpdesk",
    "Find helpdesk tickets (IDs HD-...) in the live ticket system, by ticket ID, by the "
    "requester's email, by words in the subject, or by status. Use it for any question about "
    "an IT ticket. HR cases (IDs HR-...) are not tickets: this tool does not see them.",
    _args(
        "SearchTickets",
        ticket_id=(str | None, "A ticket ID, for example HD-20418", None),
        requester_email=(str | None, "The email of the employee who opened the ticket", None),
        words=(str | None, "Words from the ticket's subject", None),
        status=(str | None, "open, in_progress, resolved, or closed", None),
    ),
    search_tickets,
)


def edited() -> list[ToolSpec]:
    """The catalog after the Part 2 edit, in catalog order: 29 tools."""
    out: list[ToolSpec] = []
    for spec in CATALOG:
        if spec.name in NEVER_CALLED:
            continue
        if spec.name in MERGED:
            if spec.name == MERGED[0]:
                out.append(SEARCH_TICKETS)
            continue
        if spec.server == "peoplehub":
            if spec.name in HR_KEEP:
                out.append(replace(spec, name=HR_PREFIX + spec.name, key=spec.name))
            continue
        out.append(spec)
    return out


EDITED = edited()
CATALOGS = {"as_shipped": CATALOG, "edited": EDITED}


def catalog(name: str) -> list[ToolSpec]:
    """One catalog by name: "as_shipped" (the 60 tools) or "edited" (after Part 2)."""
    if name not in CATALOGS:
        raise SystemExit(f"CATALOG must be one of {', '.join(CATALOGS)}, not {name!r}.")
    return CATALOGS[name]


def listing(specs: list[ToolSpec]) -> str:
    """The catalog as text, one tool per line: server, name, arguments, description."""
    lines = []
    for s in specs:
        args = ", ".join(s.args.model_fields)
        lines.append(f"{s.server:<10} {s.name}({args})\n{'':<11}{s.description}")
    return "\n".join(lines) + "\n"


__all__ = ["BY_NAME", "CATALOGS", "EDITED", "catalog", "listing"]
