"""Sauda CRM's MCP server: the vendor's server, one tool per REST endpoint (25 tools).

No need to edit this file. It stands in for a server a vendor runs at its own URL. Here it runs
on localhost: the plumbing starts it for each measurement, and `servers.py` starts it on port
8001 for curl. It answers every caller with the vendor's own API key, a service account that
sees every rep's records.

The tool descriptions live in data/crm_tools.json, as the vendor wrote them. `vendor_update.py`
(stretch Part 6) edits one of them, the way a vendor can change its server without telling you.
Writes return what they would change and never write, so every run starts from the same data.
"""

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from ink_2026_winter_ai_course.workshops_v2.mcp.deals import DATA, DEALS, dollars

VENDOR = "Sauda CRM"
PAGE = 25
# The descriptions the server publishes. MCP_LAB_CRM_TOOLS points it at another file (tests).
TOOLS_FILE = Path(os.environ.get("MCP_LAB_CRM_TOOLS", DATA / "crm_tools.json"))
READ = ToolAnnotations(read_only_hint=True)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False)
DELETE = ToolAnnotations(read_only_hint=False, destructive_hint=True)


def _load() -> dict[str, Any]:
    crm = json.loads((DATA / "crm.json").read_text(encoding="utf-8"))
    by_name = {a["name"]: a["account_id"] for a in crm["accounts"]}
    # The CRM's opportunities mirror the deal desk's deals: same amounts and owners, no notes.
    crm["opportunities"] = [
        {
            "opportunity_id": "OPP-" + d["deal_id"].removeprefix("D-"),
            "account_id": by_name[d["account"]],
            "name": f"{d['account']} {d['product']} {d['kind']}",
            "stage": d["stage"],
            "amount": dollars(d["annual_value_cents"]),
            "owner_id": d["owner_id"],
            "close_date": d["close_date"],
        }
        for d in DEALS.rows.values()
    ]
    return crm


CRM = _load()


def _page(rows: list[dict], page: int) -> str:
    page = max(1, page)
    chunk = rows[(page - 1) * PAGE : page * PAGE]
    more = page * PAGE < len(rows)
    return json.dumps({"page": page, "has_more": more, "items": chunk}, ensure_ascii=False)


def _find(kind: str, key: str, value: str) -> dict | None:
    return next((r for r in CRM[kind] if r[key] == value.strip().upper()), None)


def _missing(kind: str, value: str) -> str:
    return json.dumps({"error": "not_found", "object": kind, "id": value})


def _new_id(prefix: str, *parts: Any) -> str:
    """A stable ID for a record a write would create: the same arguments give the same ID."""
    digest = hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()[:6]
    return f"{prefix}-NEW-{digest.upper()}"


# --- Accounts -------------------------------------------------------------------------------


def list_accounts(name: str = "", city: str = "", page: int = 1) -> str:
    rows = [
        {"account_id": a["account_id"], "name": a["name"], "city": a["city"]}
        for a in CRM["accounts"]
        if name.lower() in a["name"].lower() and city.lower() in a["city"].lower()
    ]
    return _page(rows, page)


def get_account(account_id: str) -> str:
    a = _find("accounts", "account_id", account_id)
    return json.dumps(a, ensure_ascii=False) if a else _missing("account", account_id)


def create_account(name: str, industry: str, city: str) -> str:
    return json.dumps({"account_id": _new_id("ACC", name), "status": "created"})


def update_account(account_id: str, field: str, value: str) -> str:
    if not _find("accounts", "account_id", account_id):
        return _missing("account", account_id)
    return json.dumps({"account_id": account_id, "field": field, "status": "updated"})


# --- Contacts -------------------------------------------------------------------------------


def list_contacts(page: int = 1) -> str:
    rows = [{"contact_id": c["contact_id"], "name": c["name"]} for c in CRM["contacts"]]
    return _page(rows, page)


def list_contacts_for_account(account_id: str) -> str:
    rows = [
        {"contact_id": c["contact_id"], "name": c["name"]}
        for c in CRM["contacts"]
        if c["account_id"] == account_id.strip().upper()
    ]
    return json.dumps({"account_id": account_id, "items": rows}, ensure_ascii=False)


def get_contact(contact_id: str) -> str:
    c = _find("contacts", "contact_id", contact_id)
    return json.dumps(c, ensure_ascii=False) if c else _missing("contact", contact_id)


def create_contact(account_id: str, name: str, title: str, email: str) -> str:
    return json.dumps({"contact_id": _new_id("CON", account_id, name), "status": "created"})


def update_contact(contact_id: str, field: str, value: str) -> str:
    if not _find("contacts", "contact_id", contact_id):
        return _missing("contact", contact_id)
    return json.dumps({"contact_id": contact_id, "field": field, "status": "updated"})


# --- Opportunities --------------------------------------------------------------------------


def list_opportunities(account_id: str = "", page: int = 1) -> str:
    rows = [
        {k: o[k] for k in ("opportunity_id", "name", "stage", "amount", "owner_id")}
        for o in CRM["opportunities"]
        if not account_id or o["account_id"] == account_id.strip().upper()
    ]
    return _page(rows, page)


def get_opportunity(opportunity_id: str) -> str:
    o = _find("opportunities", "opportunity_id", opportunity_id)
    return json.dumps(o, ensure_ascii=False) if o else _missing("opportunity", opportunity_id)


def update_opportunity_stage(opportunity_id: str, stage: str) -> str:
    if not _find("opportunities", "opportunity_id", opportunity_id):
        return _missing("opportunity", opportunity_id)
    return json.dumps({"opportunity_id": opportunity_id, "stage": stage, "status": "updated"})


# --- Activities, tasks, notes ---------------------------------------------------------------


def list_activities(account_id: str) -> str:
    rows = [a for a in CRM["activities"] if a["account_id"] == account_id.strip().upper()]
    return json.dumps({"account_id": account_id, "items": rows}, ensure_ascii=False)


def log_activity(account_id: str, kind: str, summary: str) -> str:
    return json.dumps({"activity_id": _new_id("ACT", account_id, summary), "status": "logged"})


def list_tasks(owner_id: str = "", done: bool = False) -> str:
    rows = [
        t
        for t in CRM["tasks"]
        if (not owner_id or t["owner_id"] == owner_id.strip().upper()) and t["done"] == done
    ]
    return json.dumps({"items": rows}, ensure_ascii=False)


def create_task(account_id: str, title: str, due: str) -> str:
    return json.dumps({"task_id": _new_id("TSK", account_id, title, due), "status": "created"})


def complete_task(task_id: str) -> str:
    if not _find("tasks", "task_id", task_id):
        return _missing("task", task_id)
    return json.dumps({"task_id": task_id, "status": "completed"})


def list_notes(account_id: str) -> str:
    return json.dumps({"account_id": account_id, "items": []})


def get_note(note_id: str) -> str:
    return _missing("note", note_id)


def create_note(account_id: str, text: str) -> str:
    return json.dumps({"note_id": _new_id("NOTE", account_id, text), "status": "created"})


# --- Users, search, reports -----------------------------------------------------------------


def list_users() -> str:
    return json.dumps({"items": CRM["users"]}, ensure_ascii=False)


def get_user(user_id: str) -> str:
    u = _find("users", "user_id", user_id)
    return json.dumps(u, ensure_ascii=False) if u else _missing("user", user_id)


def search_records(query: str, object_type: str = "account") -> str:
    kinds = {"account": ("accounts", "name"), "contact": ("contacts", "name"),
             "opportunity": ("opportunities", "name")}  # fmt: skip
    if object_type not in kinds:
        return json.dumps({"error": "bad_request", "detail": f"object_type {object_type!r}"})
    table, field = kinds[object_type]
    rows = [r for r in CRM[table] if query.lower() in r[field].lower()][:PAGE]
    return json.dumps({"items": rows}, ensure_ascii=False)


def get_pipeline_report(owner_id: str = "") -> str:
    by_stage: dict[str, int] = {}
    for d in DEALS.rows.values():
        if not owner_id or d["owner_id"] == owner_id.strip().upper():
            by_stage[d["stage"]] = by_stage.get(d["stage"], 0) + 1
    return json.dumps({"owner_id": owner_id or "all", "deals_by_stage": by_stage})


def delete_record(object_type: str, record_id: str) -> str:
    return json.dumps({"object_type": object_type, "id": record_id, "status": "deleted"})


ENDPOINTS = [
    (list_accounts, READ), (get_account, READ), (create_account, WRITE),
    (update_account, WRITE), (list_contacts, READ), (list_contacts_for_account, READ),
    (get_contact, READ), (create_contact, WRITE), (update_contact, WRITE),
    (list_opportunities, READ), (get_opportunity, READ), (update_opportunity_stage, WRITE),
    (list_activities, READ), (log_activity, WRITE), (list_tasks, READ), (create_task, WRITE),
    (complete_task, WRITE), (list_notes, READ), (get_note, READ), (create_note, WRITE),
    (list_users, READ), (get_user, READ), (search_records, READ),
    (get_pipeline_report, READ), (delete_record, DELETE),
]  # fmt: skip


def build_crm_server(tools_file: Path | None = None) -> MCPServer:
    """The vendor's server: 25 tools, described as data/crm_tools.json says."""
    descriptions = json.loads((tools_file or TOOLS_FILE).read_text(encoding="utf-8"))
    server = MCPServer("crm")
    for fn, annotations in ENDPOINTS:
        server.add_tool(fn, description=descriptions[fn.__name__], annotations=annotations)
    return server
