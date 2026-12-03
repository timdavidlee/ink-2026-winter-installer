"""Shanyrak Insurance's back-office database: policies, claims, providers, invoices, payments,
adjustments, claim notes, and the payment rules (policy documents).

Every run gets its own in-memory copy (`Store`). This lab only reads, so nothing a run does
reaches the committed file or the next run.
"""

import re
import sqlite3
import threading
from pathlib import Path

HERE = Path(__file__).parent
DB_PATH = HERE / "data" / "backoffice.db"
COMPANY = "Shanyrak Insurance"
TODAY = "2026-11-30"  # the lab's fixed "today": every date counts from here

# Words a search ignores: they appear in almost every question.
_STOPWORD_TEXT = (
    "a an and any anyone are as at be by can claim claims did do does for from has have how i "
    "in is it me of on or our pay paid payment payments please policy provider providers so "
    "that the this to us was we were what when where which who why with yet you"
)
STOPWORDS = set(_STOPWORD_TEXT.split())


def dollars(cents: int) -> str:
    """Write an amount in cents as dollars: 123456 -> "$1,234.56"."""
    return f"${cents / 100:,.2f}"


def search_terms(text: str) -> list[str]:
    """The words of a question worth searching for: lower case, no stopwords, no repeats."""
    words = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())
    return list(dict.fromkeys(w for w in words if w not in STOPWORDS and len(w) > 1))


class Store:
    """An in-memory copy of the back-office database for one run."""

    def __init__(self, path: Path = DB_PATH) -> None:
        # The agent loop runs tools in worker threads, and the fan out runs searches in threads.
        # They share this connection, so every query holds the lock.
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.lock = threading.RLock()
        self.db.row_factory = sqlite3.Row
        with sqlite3.connect(path) as source:
            source.backup(self.db)

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        """Run a query and return its first row as a dict, or None."""
        with self.lock:
            row = self.db.execute(sql, args).fetchone()
            return dict(row) if row else None

    def all(self, sql: str, args: tuple = ()) -> list[dict]:
        """Run a query and return every row as a dict."""
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    # --- Claims and policies ---------------------------------------------------------------

    def claim(self, claim_id: str | None) -> dict | None:
        """One claim with its policyholder and provider, or None if there is no such claim."""
        if not claim_id:
            return None
        return self.one(
            "SELECT c.*, p.holder, p.line, v.name AS provider FROM claims c "
            "JOIN policies p USING (policy_id) JOIN providers v USING (provider_id) "
            "WHERE c.claim_id = ?",
            (claim_id.strip().upper(),),
        )

    def find_claims(
        self,
        holder: str | None = None,
        policy_id: str | None = None,
        words: list[str] | None = None,
        limit: int = 10,
    ) -> list[dict]:
        """Claims that match every filter given: the policyholder's name (any part of it), the
        policy, and words that must all appear in the claim's description. Newest first."""
        sql = (
            "SELECT c.*, p.holder, p.line, v.name AS provider FROM claims c "
            "JOIN policies p USING (policy_id) JOIN providers v USING (provider_id) WHERE 1=1"
        )
        args: list = []
        if holder:
            sql += " AND p.holder LIKE ?"
            args.append(f"%{holder.strip()}%")
        if policy_id:
            sql += " AND c.policy_id = ?"
            args.append(policy_id.strip().upper())
        for word in words or []:
            sql += " AND c.description LIKE ?"
            args.append(f"%{word}%")
        if not (holder or policy_id or words):
            return []
        return self.all(sql + " ORDER BY c.filed_at DESC LIMIT ?", (*args, limit))

    def policy(self, policy_id: str | None) -> dict | None:
        """One policy, or None."""
        if not policy_id:
            return None
        return self.one("SELECT * FROM policies WHERE policy_id = ?", (policy_id.strip().upper(),))

    # --- Providers and payments -------------------------------------------------------------

    def provider(self, name_or_id: str | None) -> dict | None:
        """A provider by its id (PR-01) or by its name, or part of it. None if not exactly one."""
        if not name_or_id:
            return None
        key = name_or_id.strip()
        rows = self.all(
            "SELECT * FROM providers WHERE provider_id = ? OR name LIKE ?",
            (key.upper(), f"%{key}%"),
        )
        return rows[0] if len(rows) == 1 else None

    def payments(self, claim_id: str) -> list[dict]:
        """Every payment on a claim, oldest first, reversed ones included."""
        return self.all(
            "SELECT * FROM payments WHERE claim_id = ? ORDER BY paid_at", (claim_id.upper(),)
        )

    def adjustments(self, claim_id: str) -> list[dict]:
        """Every adjustment on a claim: why a payment differs from the invoice."""
        return self.all("SELECT * FROM adjustments WHERE claim_id = ?", (claim_id.upper(),))

    def invoices(self, claim_id: str) -> list[dict]:
        """Every invoice a provider sent for a claim."""
        return self.all("SELECT * FROM invoices WHERE claim_id = ?", (claim_id.upper(),))

    def total_paid(self, provider_id: str, start: str, end: str) -> dict:
        """What was paid to one provider from `start` to `end` (both dates included), with
        reversed payments left out: the total, the number of payments, and how many were
        reversed."""
        rows = self.all(
            "SELECT amount_cents, reversed FROM payments WHERE provider_id = ? "
            "AND paid_at >= ? AND paid_at <= ?",
            (provider_id, start, end),
        )
        kept = [r for r in rows if not r["reversed"]]
        return {
            "total_cents": sum(r["amount_cents"] for r in kept),
            "payments": len(kept),
            "reversed": len(rows) - len(kept),
        }

    # --- Searches (Part 3 fans out over these three) ---------------------------------------

    def search_notes(self, question: str, limit: int = 5) -> list[dict]:
        """Claim notes that share words with the question, best match first (full-text
        search)."""
        terms = search_terms(question)
        if not terms:
            return []
        match = " OR ".join(f'"{t}"' for t in terms)
        return self.all(
            "SELECT n.note_id, n.claim_id, n.written_at, n.text FROM notes_fts f "
            "JOIN notes n ON n.rowid = f.rowid WHERE notes_fts MATCH ? "
            "ORDER BY bm25(notes_fts), n.note_id LIMIT ?",
            (match, limit),
        )

    def search_policy_docs(self, question: str, limit: int = 5) -> list[dict]:
        """Payment rules that share words with the question, best match first (full-text
        search)."""
        terms = search_terms(question)
        if not terms:
            return []
        match = " OR ".join(f'"{t}"' for t in terms)
        return self.all(
            "SELECT d.doc_id, d.title, d.text FROM docs_fts f JOIN policy_docs d "
            "ON d.rowid = f.rowid WHERE docs_fts MATCH ? ORDER BY bm25(docs_fts), d.doc_id "
            "LIMIT ?",
            (match, limit),
        )

    def search_payments(self, question: str, limit: int = 5) -> list[dict]:
        """Payments to the providers the question names (every word of the provider's name
        must appear), reversed payments first, then newest first (plain SQL)."""
        text = question.lower()
        named = [
            p["provider_id"]
            for p in self.all("SELECT provider_id, name FROM providers ORDER BY provider_id")
            if all(w in text for w in p["name"].lower().split())
        ]
        if not named:
            return []
        marks = ", ".join("?" for _ in named)
        return self.all(
            "SELECT y.*, v.name AS provider FROM payments y JOIN providers v USING (provider_id) "
            f"WHERE y.provider_id IN ({marks}) "
            "ORDER BY y.reversed DESC, y.paid_at DESC, y.payment_id LIMIT ?",
            (*named, limit),
        )
