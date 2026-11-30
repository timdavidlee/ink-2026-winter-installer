"""Orda Cloud's deal desk: the deals, the reps who own them, and the two test tokens.

No need to edit this file. Your tools in starter.py call `DEALS.lookup`, `DEALS.search`, and
`DEALS.discount`. Each takes `rep`: None reads every rep's deals (one service account for the
whole server); a rep ID such as "R-07" reads only that rep's deals.

Every answer is text written for the model. The data is read-only: `discount` reports what it
would change and never writes, so every run starts from the same deals.
"""

import json
import re
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "data"
COMPANY = "Orda Cloud"
TODAY = "2026-11-20"  # the lab's fixed "today"
DISCOUNT_LIMIT_PCT = 15  # a bigger discount needs the deal desk's approval
OPEN_STAGES = ("prospecting", "proposal", "negotiation")
SEARCH_CAP = 20  # search_deals returns at most this many rows
# Words a search ignores, so "my Nomad Freight deals" matches like "Nomad Freight".
STOP_WORDS = {"a", "an", "and", "all", "any", "deal", "deals", "for", "my", "of", "the", "with"}

REPS: dict[str, dict] = {
    r["rep_id"]: r for r in json.loads((DATA / "reps.json").read_text(encoding="utf-8"))
}
TOKENS: dict[str, str] = {r["token"]: rep_id for rep_id, r in REPS.items() if r["token"]}
REP_A, REP_B = "R-07", "R-12"
TOKEN_A = REPS[REP_A]["token"]
TOKEN_B = REPS[REP_B]["token"]


def dollars(cents: int) -> str:
    return f"${cents / 100:,.0f}" if cents % 100 == 0 else f"${cents / 100:,.2f}"


def rep_for_token(token: str | None) -> str | None:
    """The rep a bearer token belongs to, or None for a missing or unknown token. Accepts the
    whole header value ("Bearer tok-...") or the token alone."""
    if not token:
        return None
    return TOKENS.get(token.removeprefix("Bearer ").strip())


class Deals:
    """The deal desk's 240 deals, read-only."""

    def __init__(self, path: Path = DATA / "deals.json") -> None:
        rows = json.loads(path.read_text(encoding="utf-8"))
        self.rows: dict[str, dict] = {d["deal_id"]: d for d in rows}

    def _visible(self, rep: str | None) -> list[dict]:
        return [d for d in self.rows.values() if rep is None or d["owner_id"] == rep]

    def _get(self, deal_id: str, rep: str | None) -> dict | None:
        d = self.rows.get(deal_id.strip().upper())
        return d if d is not None and (rep is None or d["owner_id"] == rep) else None

    def lookup(self, deal_id: str, rep: str | None = None) -> str:
        """One deal with its notes, or a not-found message."""
        d = self._get(deal_id, rep)
        if d is None:
            return not_found(deal_id)
        return json.dumps(full_view(d), ensure_ascii=False)

    def matches(self, query: str, rep: str | None = None) -> list[dict]:
        """Every deal matching every word of the query, newest update first."""
        words = [w for w in re.findall(r"[\w-]+", query.lower()) if w not in STOP_WORDS]
        hits = [d for d in self._visible(rep) if all(w in _search_text(d) for w in words)]
        return sorted(hits, key=lambda d: (d["updated_at"], d["deal_id"]), reverse=True)

    def search(self, query: str, limit: int = 10, rep: str | None = None) -> str:
        """Deals matching every word of the query, newest update first, without their notes."""
        hits = self.matches(query, rep)
        shown = hits[: max(1, min(limit, SEARCH_CAP))]
        return json.dumps(
            {"total_count": len(hits), "shown": len(shown), "deals": [row_view(d) for d in shown]},
            ensure_ascii=False,
        )

    def discount(self, deal_id: str, percent: int, rep: str | None = None) -> str:
        """What applying a discount would do, or why it is refused. Nothing is written."""
        d = self._get(deal_id, rep)
        if d is None:
            return not_found(deal_id)
        if d["stage"] not in OPEN_STAGES:
            return (
                f"{d['deal_id']} is {d['stage'].replace('_', ' ')}: discounts apply only to open "
                "deals. Nothing was changed."
            )
        if not 1 <= percent <= 100:
            return (
                f"A discount is a whole percent from 1 to 100, not {percent}. Nothing was changed."
            )
        if percent > DISCOUNT_LIMIT_PCT:
            return (
                f"A {percent}% discount is above the {DISCOUNT_LIMIT_PCT}% limit and needs deal "
                "desk approval. Nothing was changed. Ask the rep to file a deal desk request."
            )
        net = d["annual_value_cents"] * (100 - percent) // 100
        return json.dumps(
            {
                "deal_id": d["deal_id"],
                "status": "applied",
                "discount_pct": percent,
                "annual_value": dollars(d["annual_value_cents"]),
                "net_annual_value": dollars(net),
            }
        )


def not_found(deal_id: str) -> str:
    """The same words whether the deal does not exist or belongs to another rep."""
    return (
        f"No deal {deal_id} among the deals you can see. Do not guess another ID: "
        "ask the rep to check it."
    )


def _search_text(d: dict) -> str:
    status = "open" if d["stage"] in OPEN_STAGES else "closed"
    fields = (d["deal_id"], d["account"], d["product"], d["kind"], d["stage"], status)
    return " ".join(fields).lower().replace("_", " ")


def row_view(d: dict) -> dict:
    """A deal as one compact search row: no notes, no next step."""
    return {
        "deal_id": d["deal_id"],
        "account": d["account"],
        "product": d["product"],
        "kind": d["kind"],
        "stage": d["stage"],
        "owner_id": d["owner_id"],
        "annual_value": dollars(d["annual_value_cents"]),
        "discount_pct": d["discount_pct"],
        "updated_at": d["updated_at"],
    }


def full_view(d: dict) -> dict:
    """A deal as lookup_deal returns it, with the rep's private notes."""
    return {
        **row_view(d),
        "seats": d["seats"],
        "close_date": d["close_date"],
        "next_step": d["next_step"],
        "notes": d["notes"],
    }


DEALS = Deals()
