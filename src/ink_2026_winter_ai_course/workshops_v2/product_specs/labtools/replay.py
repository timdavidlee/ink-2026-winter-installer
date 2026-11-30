"""Replay mode: a recorded build, chosen by what the spec contains, in place of a live one.

Used with `./lab build SPEC --replay`, and on its own when `./lab check` found no working key.
The pair's own scenarios still run against the recorded build when it is scored.
"""

import re
import shutil
from pathlib import Path

from . import scenarios
from .build import RECORDINGS

# What the facilitator records, and how (also in recordings/README.md).
HOW_TO_RECORD = {
    "one-line": './lab build <a spec whose only line is "Support partial credits.">, then ./lab record one-line',
    "checkpoint": "./lab build specs/checkpoint.md, then ./lab record checkpoint",
    "no-total-limit": "./lab build <specs/checkpoint.md without R2 and S3>, then ./lab record no-total-limit",
}
_TOTAL = re.compile(r"per invoice|in total|\btotal\b", re.I)
_LIMIT = re.compile(r"\$\s?(500|750)\b")  # the approval limit, or its $750 change request
_JUNK = {"__pycache__", ".pytest_cache", ".hypothesis"}


def choose(spec_text: str) -> tuple[str, str]:
    """(recording name, the reason) for a spec."""
    rules = scenarios.rules(spec_text)
    if not rules:
        return "one-line", "your spec has no Rules"
    # A per-invoice total is one rule with the approval limit ($500, or $750) and "per invoice",
    # "in total" or "total". A rule about some other total ("the line's total of $400.00") is not.
    if any(_LIMIT.search(r) and _TOTAL.search(r) for r in rules):
        return "checkpoint", "your Rules set a limit on the total per invoice"
    return "no-total-limit", "your Rules set no limit on the total per invoice"


def recording(name: str) -> Path | None:
    """The recorded run folder, or None if the facilitator hasn't recorded it yet."""
    folder = RECORDINGS / name
    return folder if (folder / "app.py").exists() else None


def missing_message(name: str) -> str:
    return (
        f'FAIL no recorded build "{name}" yet, so replay mode cannot run. '
        f"The facilitator records it: {HOW_TO_RECORD[name]}"
    )


def copy_into(source: Path, folder: Path) -> None:
    """Make `folder` (a fresh copy of service/ with the pair's SPEC.md) match the recorded build.
    The pair's SPEC.md and the folder's git history stay."""
    keep = {".git", "SPEC.md"}
    for path in sorted(folder.rglob("*"), reverse=True):
        rel = path.relative_to(folder)
        if rel.parts[0] in keep:
            continue
        if not (source / rel).exists():
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    for path in source.rglob("*"):
        rel = path.relative_to(source)
        if rel.parts[0] in keep or _JUNK & set(rel.parts) or path.suffix == ".pyc":
            continue
        if path.is_dir():
            (folder / rel).mkdir(parents=True, exist_ok=True)
        else:
            (folder / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, folder / rel)
