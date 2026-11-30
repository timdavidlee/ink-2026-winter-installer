"""Stretch Part 8: a usage log. Count the calls per tool in every recorded run, then see which of
the 60 as-shipped tools nobody called and what deleting them saves on every model call.

    uv run lab tool_management usage_log.py   # no model, no key: it reads results/*.json

Each results file is a dict with a "runs" list; each run has a "tool_calls" list of
{"name": ..., "args": ...}, in call order.
"""

from collections import Counter

from ink_2026_winter_ai_course.workshops_v2.tool_management._stretch_plumbing import run_usage_cli


def calls_per_tool(results: list[dict]) -> Counter:
    """Step 11: the number of calls to each tool, by name, over every run in `results`."""
    return Counter(
        call["name"] for result in results for run in result["runs"] for call in run["tool_calls"]
    )


if __name__ == "__main__":
    run_usage_cli(calls_per_tool)
