"""Keruen Customs, a made-up customs broker at the Khorgos dry port: its tariff notes, rate card,
fee table, and the examples every version of the system is scored on.

Every rate, fee, and document rule here is Keruen's own invented fixture. None of it follows the
real EAEU tariff.

    NOTES          the 60 tariff notes (data/tariff_notes.jsonl), by HS code
    RATE_CARD      Keruen's duty rate per HS code, in percent (data/rate_card.json)
    VAT_RATE       Keruen's VAT, in percent, on (customs value + duty)
    FEE_BANDS      the processing fee, by customs value (data/fees.json)
    BASE_DOCUMENTS the documents every declaration needs
    load_examples  the golden set (data/golden.jsonl) or the held-out set (data/holdout.jsonl)
    search_notes   a simple keyword search over the tariff notes
    parse_card     read the JSON card out of a reply, or None
"""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
CARD_FIELDS = ("hs_code", "duty_rate", "payable_kzt", "documents", "question")
BASE_DOCUMENTS = ["invoice", "packing_list"]


@dataclass(frozen=True)
class Note:
    """One tariff note: the goods an HS code covers, Keruen's rate, and the extra documents."""

    hs_code: str
    title: str
    text: str
    duty_rate: float
    documents: list[str]

    def as_text(self) -> str:
        """The note as the model reads it."""
        docs = ", ".join(BASE_DOCUMENTS + self.documents)
        return (
            f"[{self.hs_code}] {self.title}\n{self.text}\n"
            f"Keruen duty rate: {self.duty_rate:g}%. Documents: {docs}."
        )


@dataclass(frozen=True)
class Example:
    """One request from an importer, and the card a senior broker says is right."""

    id: str
    input: str
    expect: dict[str, Any]
    tags: dict[str, str] = field(default_factory=dict)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def load_notes() -> dict[str, Note]:
    """Return the tariff notes, by HS code."""
    return {row["hs_code"]: Note(**row) for row in _read_jsonl(DATA / "tariff_notes.jsonl")}


def load_examples(name: str = "golden") -> list[Example]:
    """Return the golden set ("golden") or the held-out set ("holdout")."""
    return [Example(**row) for row in _read_jsonl(DATA / f"{name}.jsonl")]


NOTES = load_notes()
RATE_CARD: dict[str, float] = json.loads((DATA / "rate_card.json").read_text(encoding="utf-8"))
_FEES = json.loads((DATA / "fees.json").read_text(encoding="utf-8"))
VAT_RATE: float = _FEES["vat_percent"]
FEE_BANDS: list[tuple[int | None, int]] = [(b["up_to_kzt"], b["fee_kzt"]) for b in _FEES["bands"]]


def processing_fee(customs_value_kzt: int) -> int:
    """Keruen's processing fee for one declaration, from the fee table (each band includes its
    upper limit)."""
    for up_to, fee in FEE_BANDS:
        if up_to is None or customs_value_kzt <= up_to:
            return fee
    raise ValueError("the fee table has no open top band")


def fee_table_text() -> str:
    """The fee table as one line of text."""
    parts, low = [], 0
    for up_to, fee in FEE_BANDS:
        band = f"over {low:,}" if up_to is None else f"up to {up_to:,}"
        parts.append(f"{band} KZT: {fee:,} KZT")
        low = up_to or low
    return "; ".join(parts)


_WORD = re.compile(r"[a-z]+")
_STOP = {
    "a", "an", "and", "are", "at", "be", "by", "can", "do", "for", "from", "i", "in", "is", "it",
    "kzt", "me", "my", "of", "on", "or", "our", "pay", "please", "the", "to", "value", "we",
    "what", "with", "you", "invoice", "duty", "not", "one", "yet", "all", "how", "much",
}  # fmt: skip


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in _WORD.findall(text.lower()) if w not in _STOP and len(w) > 2}


def search_notes(text: str, k: int = 3) -> list[Note]:
    """Return the k tariff notes that share the most words with the text, best first (ties by
    HS code)."""
    query = _words(text)
    scored = [(len(query & _words(f"{n.title} {n.text}")), code) for code, n in NOTES.items()]
    best = sorted((s for s in scored if s[0] > 0), key=lambda s: (-s[0], s[1]))[:k]
    return [NOTES[code] for _, code in best]


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def parse_card(reply: str) -> dict[str, Any] | None:
    """Return the JSON object in a reply (inside a code fence, or the outermost braces), or
    None if there is none. Lenient on purpose: the other checks grade what the card says, and
    format_ok grades whether the reply is a clean card."""
    for candidate in (*_FENCE.findall(reply), reply):
        start, end = candidate.find("{"), candidate.rfind("}")
        if start == -1 or end < start:
            continue
        try:
            card = json.loads(candidate[start : end + 1])
        except json.JSONDecodeError:
            continue
        if isinstance(card, dict):
            return card
    return None
