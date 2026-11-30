"""Stretch Part 6: catch a silent change in a server you did not write.

    uv run lab mcp snapshot.py save    # save Sauda CRM's tool list to snapshots/crm_snapshot.json
    uv run lab mcp snapshot.py check   # compare the live list with it; exit code 1 on a change

Run `save` once, then `check` at startup or in CI. vendor_update.py plays the vendor.

Yours: snapshot and diff.
"""

from typing import Any

from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import run_snapshot_cli


def snapshot(tools: list[BaseTool]) -> dict[str, Any]:
    """What to keep of each tool, to compare later: name -> {"description": ..., "args": ...}."""
    return {}


def diff(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """One line per tool added, removed, or changed between two snapshots."""
    return []


if __name__ == "__main__":
    run_snapshot_cli(snapshot, diff)
