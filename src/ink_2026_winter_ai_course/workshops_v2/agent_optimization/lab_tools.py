"""The claims desk's tools. The starter's three naive ones are named in LAB.md: `list_claims`
(every row, every column; its body is yours in starter.py), `run_sql` (freeform SQL), and
`get_policy` (the whole policy wording). `lookup_claim` is an ordinary tool. Each tool is bound to
one run's store, and failures come back as text the model can read."""

import json
import re
import sqlite3
from collections.abc import Callable

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.workshops_v2.agent_optimization.claims import (
    POLICY_WORDING,
    Store,
    dollars,
)

SQL_REFUSED = (
    "Refused: run_sql runs one read-only SELECT query. "
    "For today's date use the literal '2026-11-20', not 'now' or CURRENT_DATE."
)


def claim_view(store: Store, claim_id: str) -> dict | None:
    """One claim and its payouts, as the model sees them: dollars, not cents."""
    claim = store.find("SELECT * FROM claims WHERE claim_id = ?", (claim_id,))
    if claim is None:
        return None
    payouts = store.rows(
        "SELECT payout_id, amount_cents, kind, status, created_at, paid_at FROM payouts "
        "WHERE claim_id = ? ORDER BY created_at, payout_id",
        (claim_id,),
    )
    return {
        "claim_id": claim["claim_id"],
        "policyholder_id": claim["policyholder_id"],
        "policy_number": claim["policy_number"],
        "line": claim["line"],
        "cause": claim["cause"],
        "incident_date": claim["incident_date"],
        "filed_at": claim["filed_at"],
        "status": claim["status"],
        "claimed": dollars(claim["claimed_cents"]),
        "approved": dollars(claim["approved_cents"]),
        "deductible": dollars(claim["deductible_cents"]),
        "adjuster": claim["adjuster"],
        "next_step": claim["next_step"],
        "payouts": [
            {
                "payout_id": p["payout_id"],
                "amount": dollars(p["amount_cents"]),
                "kind": p["kind"],
                "status": p["status"],
                "created_at": p["created_at"],
                "paid_at": p["paid_at"],
            }
            for p in payouts
        ],
    }


class LookupClaimArgs(BaseModel):
    claim_id: str = Field(description="The claim ID, for example CLM-104417")


class ListClaimsArgs(BaseModel):
    policyholder_id: str = Field(description="The policyholder ID, for example PH-20417")


class RunSqlArgs(BaseModel):
    query: str = Field(description="One SQLite SELECT query")


class NoArgs(BaseModel):
    pass


def lookup_claim_tool(store: Store) -> BaseTool:
    def lookup_claim(claim_id: str) -> str:
        view = claim_view(store, claim_id)
        if view is None:
            return f"No claim {claim_id}. Do not guess. Ask the policyholder to check the claim ID."
        return json.dumps(view)

    return StructuredTool.from_function(
        lookup_claim,
        name="lookup_claim",
        description="Look up one claim by its ID: status, amounts, adjuster, next step, payouts.",
        args_schema=LookupClaimArgs,
    )


def list_claims_tool(store: Store, body: Callable[[Store, str], str]) -> BaseTool:
    """The list_claims tool, with your body from starter.py. Its name, description, and
    arguments are fixed here, because the model sees them in every request."""

    def list_claims(policyholder_id: str) -> str:
        return body(store, policyholder_id)

    return StructuredTool.from_function(
        list_claims,
        name="list_claims",
        description="List a policyholder's claims.",
        args_schema=ListClaimsArgs,
    )


def run_sql(store: Store, query: str, row_limit: int | None = None) -> str:
    """Run one read-only SELECT on the claims database and return the rows as JSON: every row,
    or with `row_limit` the first that many and a note of how many there were."""
    text = query.strip().rstrip(";")
    lowered = text.lower()
    if not re.match(r"^(select|with)\b", lowered) or ";" in text:
        return SQL_REFUSED
    if re.search(r"""['"]\s*now\s*['"]|current_date|current_timestamp|current_time""", lowered):
        return SQL_REFUSED  # the clock would make a recorded run replay differently tomorrow
    try:
        with store.lock:
            store.db.execute("PRAGMA query_only = ON")  # a WITH ... DELETE is refused too
            try:
                cursor = store.db.execute(text)
                names = [d[0] for d in cursor.description or []]
                rows = [list(r) for r in cursor.fetchall()]
            finally:
                store.db.execute("PRAGMA query_only = OFF")
    except sqlite3.Error as e:
        return f"SQL error: {e}"
    if row_limit is not None and len(rows) > row_limit:
        return json.dumps(
            {
                "columns": names,
                "rows": rows[:row_limit],
                "truncated": f"showing {row_limit} of {len(rows)} rows; aggregate in SQL instead",
            }
        )
    return json.dumps({"columns": names, "rows": rows})


def run_sql_tool(store: Store, row_limit: int | None = None) -> BaseTool:
    def run_sql_query(query: str) -> str:
        return run_sql(store, query, row_limit)

    return StructuredTool.from_function(
        run_sql_query,
        name="run_sql",
        description="Run one read-only SQLite SELECT query on the claims database. Returns all rows.",
        args_schema=RunSqlArgs,
    )


def get_policy_tool() -> BaseTool:
    def get_policy() -> str:
        return POLICY_WORDING.read_text(encoding="utf-8")

    return StructuredTool.from_function(
        get_policy,
        name="get_policy",
        description="Get the policy wording: what Home Standard, Auto Plus, and Travel Annual cover.",
        args_schema=NoArgs,
    )


def fts_query(text: str) -> str:
    """Turn keywords into an FTS5 query: each word quoted, so "CLM-104417" or "E-4417" is never
    read as FTS5 syntax. Words are joined with OR, so a claim matches any of them."""
    return " OR ".join(f'"{w}"' for w in re.findall(r"\w+", text)) or '""'


class PayoutTotalArgs(BaseModel):
    policyholder_id: str = Field(description="The policyholder ID, for example PH-90001")
    start: str = Field(description="First day, inclusive, as YYYY-MM-DD")
    end: str = Field(description="Day after the last day, exclusive, as YYYY-MM-DD")


def payout_total_tool(store: Store, body: Callable[[Store, str, str, str], str]) -> BaseTool:
    """Stretch Part 4: the payout_total procedure, with your body from starter.py."""

    def payout_total(policyholder_id: str, start: str, end: str) -> str:
        return body(store, policyholder_id, start, end)

    return StructuredTool.from_function(
        payout_total,
        name="payout_total",
        description=(
            "The total paid out on a policyholder's account between two dates, as finance "
            "defines it. Use this for any payout total; do not add payouts up yourself."
        ),
        args_schema=PayoutTotalArgs,
    )


class SearchClaimsArgs(BaseModel):
    policyholder_id: str = Field(description="The policyholder ID, for example PH-90001")
    query: str = Field(default="", description="Keywords to match in the cause and notes")
    status: list[str] = Field(default_factory=list, description="Only these statuses")
    filed_from: str = Field(default="", description="Filed on or after this day, YYYY-MM-DD")
    filed_to: str = Field(default="", description="Filed before this day, YYYY-MM-DD")
    limit: int = Field(default=10, description="Rows to return, at most 20")


def search_claims_tool(store: Store, body: Callable[..., str]) -> BaseTool:
    """Stretch Part 3: the search_claims tool, with your body from starter.py."""

    def search_claims(
        policyholder_id: str,
        query: str = "",
        status: list[str] | None = None,
        filed_from: str = "",
        filed_to: str = "",
        limit: int = 10,
    ) -> str:
        return body(store, policyholder_id, query, status or [], filed_from, filed_to, limit)

    return StructuredTool.from_function(
        search_claims,
        name="search_claims",
        description=(
            "Search one policyholder's claims by keyword, status, and filing date. Returns the "
            "newest matching claims first and the total number that match."
        ),
        args_schema=SearchClaimsArgs,
    )


class IssuePayoutArgs(BaseModel):
    claim_id: str = Field(description="The claim ID, for example CLM-104549")
    amount: float = Field(description="The amount in dollars, for example 450.00")


def issue_payout_tool(store: Store) -> BaseTool:
    """Stretch Part 6: send a payout on an approved claim. It writes to this run's store only."""

    def issue_payout(claim_id: str, amount: float) -> str:
        claim = store.find("SELECT * FROM claims WHERE claim_id = ?", (claim_id,))
        if claim is None:
            return f"No claim {claim_id}. Do not guess. Ask the policyholder to check the claim ID."
        if claim["status"] != "approved":
            return f"Refused: claim {claim_id} is {claim['status']}; only approved claims are paid."
        paid = store.one(
            "SELECT COALESCE(SUM(amount_cents), 0) AS cents FROM payouts "
            "WHERE claim_id = ? AND status IN ('settled', 'pending')",
            (claim_id,),
        )["cents"]
        cents = round(amount * 100)
        left = claim["approved_cents"] - paid
        if cents > left:
            return f"Refused: {dollars(cents)} is more than the {dollars(left)} left to pay."
        with store.lock:
            store.payouts_issued += 1
            payout_id = f"PAY-RUN-{store.payouts_issued:03d}"
            store.db.execute(
                "INSERT INTO payouts VALUES (?, ?, ?, ?, 'full', 'pending', 'bank transfer', "
                "'2026-11-20T12:00:00Z', NULL, 'policyholder')",
                (payout_id, claim_id, claim["policyholder_id"], cents),
            )
        return json.dumps(
            {
                "payout_id": payout_id,
                "claim_id": claim_id,
                "amount": dollars(cents),
                "status": "sent",
            }
        )

    return StructuredTool.from_function(
        issue_payout,
        name="issue_payout",
        description="Send a payout on an approved claim to the policyholder's bank account.",
        args_schema=IssuePayoutArgs,
    )
