"""The automatic hillclimb: measure, let the proposer read the failing traces, apply what it
suggests, measure again, and keep a change only if it helped. Up to MAX_ROUNDS rounds.

Each round:
1. Pick the cluster with the most failing cases (cases already handed to a person don't count).
2. Show the proposer that cluster's failing traces and the whole system (proposer.py).
3. Go through its suggestions in order:
   - a lever that needs a person (tool_code, database, policy, fix_eval) is skipped and logged,
     and the cases it cites are handed to a person;
   - a prompt or tool_edit change is rejected if its target doesn't exist, it cites no case, it
     changes nothing, or it copies a case ID or a guest's wording;
   - otherwise it is applied and every case is measured again. It is kept only if more runs
     pass than before and no case regressed (passed every run before, passes none now).
     Otherwise it is reverted.

    uv run python -m ink_2026_winter_ai_course.workshops_v2.auto_hillclimb.loop --offline
    uv run python -m ink_2026_winter_ai_course.workshops_v2.auto_hillclimb.loop --record

--offline replays recordings/loop.json and prints the rounds; it needs no key. --record
(maintainers) runs live with the OpenRouter key, then saves the recording and results/rounds.json,
which apps/lessons_v2/auto_hillclimb.html shows. After a change to how the results are written
(not to anything the models see), `--offline --save-results` rewrites rounds.json from the replay.
Rerun `uv run python apps/lessons_v2/stamp.py` after either.
"""

import argparse
import difflib
import json
import re
from collections import Counter
from typing import Any

from ink_2026_winter_ai_course.workshops_v2.auto_hillclimb import agent as ag
from ink_2026_winter_ai_course.workshops_v2.auto_hillclimb import proposer as pr
from ink_2026_winter_ai_course.workshops_v2.shared.console import band_tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import Case, Recording

MAX_ROUNDS = 4
RECORDING = ag.HERE / "recordings" / "loop.json"
RESULTS = ag.HERE / "results" / "rounds.json"
# USD per million tokens (input, output), from shared/verified.md
PRICES = {ag.MODEL_ID: (0.10, 0.50), pr.PROPOSER_ID: (2.00, 10.00)}


# --- Small helpers ---------------------------------------------------------------------------------


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def leaks(text: str, cases: list[Case]) -> str:
    """The eval text a change copies, or "" if none: a case ID, or five words in a row from a
    guest's message."""
    lowered = " ".join(words(text))
    for case in cases:
        if case.id.lower() in text.lower():
            return f"copies the case ID {case.id}"
        w = words(str(case.input))
        for i in range(len(w) - 4):
            run = " ".join(w[i : i + 5])
            if run in lowered:
                return f'copies "{run}" from {case.id}'
    return ""


def sentences(text: str) -> list[str]:
    """The text one sentence per line, so a diff shows the sentences that changed. A line break
    inside a sentence doesn't count; a list item ("- ...") starts a new line."""
    joined = re.sub(r"\n(?!\s*(?:-|\d+\.)\s)", " ", text.strip())
    out = []
    for line in joined.splitlines():
        out += [s for s in re.split(r"(?<=[.!?:])\s+(?=[A-Z(-])", " ".join(line.split())) if s]
    return out


def diff(old: str, new: str) -> list[str]:
    """A sentence-by-sentence diff of one target's text, with two sentences of context."""
    return list(difflib.unified_diff(sentences(old), sentences(new), lineterm="", n=2))[2:]


def score_line(summary: dict[str, Any]) -> str:
    n, total = summary["cases_passing"], summary["cases"]
    return paint(
        f"{n} of {total} cases pass ({summary['passed_runs']} of {summary['runs']} runs)",
        band_tone(n, total),
    )


def pick_cluster(cases: list[Case], summary: dict[str, Any], with_person: set[str]) -> str | None:
    """The cluster with the most failing cases, leaving out cases handed to a person. Ties go to
    the cluster that comes first in the case file."""
    order = list(dict.fromkeys(c.extra["cluster"] for c in cases))
    counts = Counter(
        c.extra["cluster"]
        for c in cases
        if summary["per_case"][c.id]["status"] != "pass" and c.id not in with_person
    )
    if not counts:
        return None
    return max(order, key=lambda name: (counts[name], -order.index(name)))


def flips(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[str]]:
    """Cases that changed status: fixed (now pass), broke (regressed), and any other move."""
    out: dict[str, list[str]] = {"fixed": [], "broke": [], "moved": []}
    for cid, b in before["per_case"].items():
        a = after["per_case"][cid]
        if b["status"] == a["status"]:
            continue
        if a["status"] == "pass":
            out["fixed"].append(cid)
        elif b["status"] == "pass" and a["status"] == "fail":
            out["broke"].append(cid)
        else:
            out["moved"].append(cid)
    return out


# --- The loop --------------------------------------------------------------------------------------


class Tally:
    """Tokens per model, for the cost line."""

    def __init__(self) -> None:
        self.tokens: dict[str, list[int]] = {m: [0, 0] for m in PRICES}

    def add(self, model: str, used: tuple[int, int]) -> None:
        self.tokens[model][0] += used[0]
        self.tokens[model][1] += used[1]

    def as_dict(self) -> dict[str, Any]:
        out = {}
        for model, (tin, tout) in self.tokens.items():
            pin, pout = PRICES[model]
            out[model] = {
                "input_tokens": tin,
                "output_tokens": tout,
                "usd": round(tin * pin / 1e6 + tout * pout / 1e6, 4),
            }
        return out


def run_loop(
    rec: Recording,
    live: Any = None,
    proposer_live: Any = None,
    rounds: int = MAX_ROUNDS,
    echo: bool = True,
) -> dict[str, Any]:
    """Run the hillclimb and return everything it did, as results/rounds.json holds it."""
    say = print if echo else (lambda *a, **k: None)
    cases = ag.load_eval()
    by_id = {c.id: c for c in cases}
    tally = Tally()
    config = ag.Config()
    summary, runs, used = ag.measure(config, cases, rec, live)
    tally.add(ag.MODEL_ID, used)
    baseline = summary
    say(f"Baseline: {score_line(summary)}")
    with_person: dict[str, str] = {}  # case ID -> the lever a person owns
    reverted: list[str] = []
    out_rounds = []
    for n in range(1, rounds + 1):
        cluster = pick_cluster(cases, summary, set(with_person))
        if cluster is None:
            say("Nothing left the loop can work on.")
            break
        shown = [
            c.id
            for c in cases
            if c.extra["cluster"] == cluster
            and summary["per_case"][c.id]["status"] != "pass"
            and c.id not in with_person
        ]
        traces, shown_traces = [], {}
        for cid in shown:
            bad = next(r for r in runs[cid] if not r.ok)
            lines = ag.trace_lines(bad)
            st = summary["per_case"][cid]
            shown_traces[cid] = {"lines": lines, "why": bad.reasons, "status": st["status"]}
            traces += [
                f"### case {cid}: {st['status']}, {st['passed']} of {ag.RUNS} runs passed",
                f"check failed: {'; '.join(bad.reasons)}",
                *lines,
                "",
            ]
        say(f"\nRound {n}: cluster {cluster!r}, {len(shown)} failing cases: {', '.join(shown)}")
        start = summary
        suggestions, used = pr.propose(config, cluster, traces, reverted, rec, proposer_live)
        tally.add(pr.PROPOSER_ID, used)
        tried = []
        for s in suggestions:
            item: dict[str, Any] = s.model_dump()
            head = f"  {s.lever} -> {s.target}"
            if s.needs_human or s.lever in pr.HUMAN_LEVERS:
                item["outcome"] = "skipped"
                item["reason"] = "needs a person"
                for cid in s.evidence:
                    if cid in by_id:
                        with_person.setdefault(cid, s.lever)
                say(f"{head}: {paint('skipped, needs a person', 'warn')}")
                tried.append(item)
                continue
            problem = ""
            if s.target not in config.targets():
                problem = f"no target {s.target!r}"
            elif not [cid for cid in s.evidence if cid in by_id]:
                problem = "cites no case"
            elif not s.new_text.strip() or s.new_text.strip() == config.text_of(s.target).strip():
                problem = "changes nothing"
            else:
                problem = leaks(s.new_text, cases)
            if problem:
                item["outcome"] = "rejected"
                item["reason"] = problem
                say(f"{head}: {paint('rejected, ' + problem, 'fail')}")
                tried.append(item)
                continue
            old = config.text_of(s.target)
            item["old_text"] = old
            item["diff"] = diff(old, s.new_text)
            candidate = config.with_text(s.target, s.new_text)
            after, after_runs, used = ag.measure(candidate, cases, rec, live)
            tally.add(ag.MODEL_ID, used)
            moved = flips(summary, after)
            item["measured"] = after
            item["flips"] = moved
            better = after["passed_runs"] > summary["passed_runs"]
            if better and not moved["broke"]:
                item["outcome"] = "kept"
                item["reason"] = (
                    f"{summary['passed_runs']} -> {after['passed_runs']} runs pass, nothing regressed"
                )
                config, summary, runs = candidate, after, after_runs
                say(f"{head}: {paint('kept', 'ok')}, {score_line(after)}")
            else:
                item["outcome"] = "reverted"
                why = []
                if not better:
                    why.append(f"{summary['passed_runs']} -> {after['passed_runs']} runs pass")
                if moved["broke"]:
                    why.append(f"regressed {', '.join(moved['broke'])}")
                item["reason"] = "; ".join(why)
                reverted.append(f"- {s.lever} -> {s.target}: {' '.join(s.new_text.split())}")
                say(f"{head}: {paint('reverted, ' + item['reason'], 'fail')}")
            tried.append(item)
        # A case a kept change fixed is no longer a person's, even if a skipped suggestion named it.
        for cid in [c for c in with_person if summary["per_case"][c]["status"] == "pass"]:
            del with_person[cid]
        say(f"  end of round {n}: {score_line(summary)}")
        out_rounds.append(
            {
                "n": n,
                "cluster": cluster,
                "shown": shown,
                "traces": shown_traces,
                "start": start,
                "suggestions": tried,
                "end": summary,
            }
        )
    return {
        "scenario": {
            "name": "Kokzhal Ski Resort guest services",
            "now": ag.resort.TODAY,
            "agent_model": ag.MODEL_ID,
            "proposer_model": pr.PROPOSER_ID,
            "runs": ag.RUNS,
            "max_rounds": rounds,
            "auto_levers": sorted(pr.AUTO_LEVERS),
            "human_levers": sorted(pr.HUMAN_LEVERS),
        },
        "cases": [
            {"id": c.id, "cluster": c.extra["cluster"], "message": c.input, "check": c.check}
            for c in cases
        ],
        "baseline": baseline,
        "baseline_config": ag.Config().as_dict(),
        "rounds": out_rounds,
        "final_config": config.as_dict(),
        "with_person": with_person,
        "usage": tally.as_dict(),
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Run the automatic hillclimb.")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="replay recordings/loop.json")
    mode.add_argument("--record", action="store_true", help="maintainers: live, then save")
    p.add_argument("--rounds", type=int, default=MAX_ROUNDS)
    p.add_argument(
        "--save-results",
        action="store_true",
        help="maintainers: with --offline, rewrite results/rounds.json from the replay",
    )
    args = p.parse_args()
    if not (args.offline or args.record):
        raise SystemExit("Pick --offline (replay, no key) or --record (live, maintainers).")
    rec = Recording(RECORDING, model=ag.MODEL_ID)
    if args.record:
        rec.replies = {}
        live, proposer_live = ag.live_agent_model(), pr.proposer_model()
    else:
        live = proposer_live = None
    out = run_loop(rec, live, proposer_live, rounds=args.rounds)
    usd = sum(m["usd"] for m in out["usage"].values())
    print(f"\nCost of the run: ${usd:.2f}")
    if args.record:
        rec.save()
    if args.record or args.save_results:
        RESULTS.parent.mkdir(parents=True, exist_ok=True)
        RESULTS.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Saved {RESULTS.name}. Now run: uv run python apps/lessons_v2/stamp.py")


if __name__ == "__main__":
    main()
