"""Colour for lab output in the terminal: green for good, amber for fair, red for poor.

`paint(text, "ok")` returns the text with colour codes when it goes to a terminal, and the plain
text otherwise (a pipe, a file, a test). Set NO_COLOR=1 to turn colour off everywhere.
Pad a value to its column width *before* painting it: colour codes have no width on screen but
still count in len().
"""

import os
import sys
from typing import Literal, TextIO

from rich.color import ColorSystem
from rich.style import Style

Tone = Literal["ok", "warn", "fail", "todo", "head", "dim"]

STYLES: dict[Tone, Style] = {
    "ok": Style(color="green"),  # a good score, a check that passes
    "warn": Style(color="yellow"),  # a fair score, something worth a look
    "fail": Style(color="red"),  # a poor score, a check that fails
    "todo": Style(color="yellow", bold=True),  # "Not written yet": your next step
    "head": Style(bold=True),  # the title line of a block of output
    "dim": Style(dim=True),  # how to read the block, in small print
}

BAND_TONE: dict[str, Tone] = {"good": "ok", "fair": "warn", "poor": "fail"}


def band_tone(n: int, total: int) -> Tone:
    """The colour of a score of `n` out of `total`: green at 90% or more, amber at 70%, red below."""
    share = n / total if total else 0
    return BAND_TONE["good" if share >= 0.9 else "fair" if share >= 0.7 else "poor"]


def paint(text: str, tone: Tone, file: TextIO | None = None) -> str:
    """Return `text` in the tone's colour if `file` (stdout by default) is a terminal."""
    out = file or sys.stdout
    if os.environ.get("NO_COLOR") or not out.isatty():
        return text
    return STYLES[tone].render(text, color_system=ColorSystem.STANDARD)
