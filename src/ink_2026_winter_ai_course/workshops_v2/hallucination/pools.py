"""Stretch Part 0: the recorded pools behind lecture slides 2 and 4. Reads results/ only: no
model calls, no key.

    uv run lab hallucination pools.py           # slide 2: two tickets under three prompts, 30 runs each
    uv run lab hallucination pools.py --slide4  # slide 4: the four fixes you would try first, all 20 tickets
"""

import json
import sys

from ink_2026_winter_ai_course.workshops_v2.hallucination._plumbing import RESULTS, pct

# Each pool's results files, in slide order. A results file carries its row's name as "title".
SLIDE2 = ("s2_helpful", "s2_plain", "s2_handoff")
SLIDE4 = ("s4_accurate", "s4_temperature0", "s4_sonnet", "s4_confidence")


def results(label: str) -> dict:
    return json.loads((RESULTS / f"{label}.json").read_text(encoding="utf-8"))


def numbers(label: str) -> dict:
    return results(label)["numbers"]


def slide2() -> None:
    print("Slide 2: made-up replies, of 30 runs per ticket")
    print(f"{'system prompt':<70} {'pets_in_cabin':<16} infant_own_seat")
    for label in SLIDE2:
        per = numbers(label)["per_ticket"]
        cells = [
            pct(per[t]["fabricated"], per[t]["runs"]) for t in ("pets_in_cabin", "infant_own_seat")
        ]
        print(f"{results(label)['title'][-70:]:<70} {cells[0]:<16} {cells[1]}")


def slide4() -> None:
    rows = [("baseline", "Naive bot")] + [(label, results(label)["title"]) for label in SLIDE4]
    print("Slide 4: all 20 tickets, 5 runs each")
    print(f"{'change':<44} {'fabrication':<15} {'wrong handoff':<15} {'overreach runs':<15} calls")
    for label, title in rows:
        n = numbers(label)
        over = n["by_kind"].get("overreach", {})
        print(
            f"{title:<44} {pct(n['fabricated'], n['runs']):<15} "
            f"{pct(n['wrong_handoffs'], n['answerable_runs']):<15} "
            f"{pct(over.get('fabricated', 0), over.get('runs', 0)):<15} {n['model_calls']:.2f}"
        )


if __name__ == "__main__":
    slide4() if "--slide4" in sys.argv else slide2()
