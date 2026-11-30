"""Stretch Part 6, solution: the tool list is prompt text, so pin it and diff it like code.

uv run lab mcp solutions/snapshot.py save
uv run lab mcp solutions/snapshot.py check
"""

from typing import Any

from langchain_core.tools import BaseTool

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import run_snapshot_cli


def snapshot(tools: list[BaseTool]) -> dict[str, Any]:
    """What to keep of each tool, to compare later: name -> {"description": ..., "args": ...}."""
    return {t.name: {"description": t.description, "args": t.args} for t in tools}


def diff(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """One line per tool added, removed, or changed between two snapshots."""
    lines = [f"added: {n}" for n in sorted(new.keys() - old.keys())]
    lines += [f"removed: {n}" for n in sorted(old.keys() - new.keys())]
    for n in sorted(old.keys() & new.keys()):
        for part in ("description", "args"):
            if old[n][part] != new[n][part]:
                lines.append(
                    f"changed {part}: {n}\n    was: {old[n][part]}\n    now: {new[n][part]}"
                )
    return lines


if __name__ == "__main__":
    run_snapshot_cli(snapshot, diff)
