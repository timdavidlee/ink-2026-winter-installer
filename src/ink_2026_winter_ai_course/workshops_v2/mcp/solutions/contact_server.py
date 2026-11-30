"""Stretch Part 5, solution: one task-level tool in front of three CRM endpoints.

uv run lab mcp solutions/contact_server.py --offline
"""

import json

from mcp.server.mcpserver import MCPServer

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import (
    READ_ONLY,
    call_tool,
    run_contact_cli,
)


def build_contact_server(crm_url: str) -> MCPServer | None:
    """Return an MCP server named "contacts" with one tool, find_contact(company, role), that
    makes the CRM calls inside. None: not written yet."""
    server = MCPServer("contacts")

    @server.tool(annotations=READ_ONLY)
    async def find_contact(company: str, role: str = "primary") -> str:
        """Find a contact at a company: the main (primary) contact by default, or the first one
        whose title contains role (for example "CFO"). Returns name, title, email, and phone."""
        accounts = (await call_tool(crm_url, "list_accounts", {"name": company}))["items"]
        if not accounts:
            return f"No account named {company!r} in the CRM. Check the name with the rep."
        exact = [a for a in accounts if a["name"].lower() == company.strip().lower()]
        if not exact and len(accounts) > 1:
            names = ", ".join(a["name"] for a in accounts)
            return f"More than one account matches {company!r}: {names}. Ask the rep which one."
        account = (exact or accounts)[0]
        listed = await call_tool(
            crm_url, "list_contacts_for_account", {"account_id": account["account_id"]}
        )
        people = [
            await call_tool(crm_url, "get_contact", {"contact_id": p["contact_id"]})
            for p in listed["items"]
        ]
        if role == "primary":
            found = [p for p in people if p["is_primary"]]
        else:
            found = [p for p in people if role.lower() in p["title"].lower()]
        if not found:
            titles = ", ".join(p["title"] for p in people)
            return f"No {role} contact at {account['name']}. Its contacts' titles: {titles}."
        best = found[0]
        fields = ("name", "title", "email", "phone")
        return json.dumps({"company": account["name"], **{k: best[k] for k in fields}})

    return server


if __name__ == "__main__":
    run_contact_cli(build_contact_server)
