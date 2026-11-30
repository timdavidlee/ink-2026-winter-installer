"""Plumbing for starter.py and stretch.py: the model (live, or replayed from a recording), the
knowledge base, the 32 labeled questions, the measurement harness, the 25-call ceiling, and the
command line. You don't need to edit this file.

The harness, in two lines: a case file holds questions, each with the articles it needs and a
check its answer must pass. The harness runs every question 3 times and reports recall (did the
search find the articles?) and, for an agent, the pass rate, model calls, tokens, and latency.

A recording holds the model's replies from live runs, keyed on the exact request. Offline, the
same request gets the same reply back, so your own code runs for real and makes no network call.
A request that was never recorded (you changed a prompt, a tool, or a tool's output) stops with
a message: run it live to try your own change."""

import argparse
import json
import re
from collections.abc import Callable
from typing import Any, Literal

from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.language_models import BaseChatModel

from ink_2026_winter_ai_course.llm import get_chat_model
from ink_2026_winter_ai_course.workshops_v2.search_and_agents.kb import (
    BANK,
    HERE,
    Hit,
    KnowledgeBase,
)
from ink_2026_winter_ai_course.workshops_v2.shared.console import Tone, band_tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    CEILING,
    Case,
    NoRecording,
    load_cases,
    run_set,
)

MODEL_ID = "anthropic/claude-haiku-5.5"  # the model that answers: the pipeline and the agent
SMALL_MODEL_ID = "anthropic/claude-haiku-5.5"  # one narrow step: rerank, rewrite, a yes/no check
REASONING = {"effort": "none"}  # reasoning off: these steps are short lookups
RUNS = 3  # every question runs 3 times; the model's replies vary between runs
CASES = HERE / "data" / "cases.jsonl"
RECORDINGS = HERE / "recordings"
RESULTS = HERE / "results"
NOT_FOUND = "I could not find this in the knowledge base."
RULES = (
    "Cite the article id of every fact in square brackets, like [HC-101]. If the knowledge "
    f"base does not answer the question, reply: {NOT_FOUND}"
)
Mode = Literal["live", "record", "offline"]

# One knowledge base for the whole run. Its question embeddings replay offline and are called
# live otherwise; run_cli sets the mode from the command line.
KB = KnowledgeBase()


def set_mode(mode: Mode) -> None:
    """Point the knowledge base's embeddings at the mode the command line asked for."""
    KB.embeddings.mode = mode


def load_lab_cases(ids: list[str] | None = None) -> list[Case]:
    """Return the labeled questions, or only the ones with these ids."""
    cases = load_cases(CASES)
    return [c for c in cases if c.id in ids] if ids else cases


def query_of(case: Case) -> str:
    """The search query a fixed pipeline uses for a case: its last message, as typed."""
    return case.turns[-1]


def needed(case: Case) -> list[str]:
    return case.extra["relevant_article_ids"]


def live_model() -> BaseChatModel:
    """Return the live model: ChatOpenRouter(model=MODEL_ID), reasoning off."""
    return get_chat_model(MODEL_ID, reasoning=REASONING)


def small_live_model() -> BaseChatModel:
    return get_chat_model(SMALL_MODEL_ID, reasoning=REASONING)


def ceiling() -> ModelCallLimitMiddleware:
    """The plumbing's 25-call ceiling for one run. It protects the shared keys; don't raise it."""
    return ModelCallLimitMiddleware(run_limit=CEILING, exit_behavior="end")


# Colour: a score in its band, written after the text is padded to its column.


def scored(text: str, width: int) -> str:
    """`text` ("22 of 30 runs") right-aligned to `width`, in its band's colour on a terminal."""
    pad = " " * max(0, width - len(text))
    m = re.match(r"(\d+) of (\d+)", text)
    return pad + (paint(text, band_tone(int(m[1]), int(m[2]))) if m else text)


# Retrieval: recall at k, no model call.


def rank_of(hits: list[Hit], article_id: str) -> int | None:
    ids = [d.metadata["article_id"] for d, _ in hits]
    return ids.index(article_id) + 1 if article_id in ids else None


def recall_table(
    searches: dict[str, Callable[[str, int], list[Hit]]],
    k: int = 5,
    depth: int = 50,
    also_k: int | None = None,
) -> dict[str, Any]:
    """Run every answerable question through each search; print where each needed article
    ranked, and recall at k: the questions whose needed articles are all in the top k."""
    cases = [c for c in load_lab_cases() if needed(c)]
    names = list(searches)
    print(paint(f"{'':4} {'question':<58}" + "".join(f"{n:>16}" for n in names), "head"))
    found = {n: 0 for n in names}
    found_also = {n: 0 for n in names}
    rows = []
    for c in cases:
        cells = []
        row: dict[str, Any] = {"id": c.id}
        for n in names:
            hits = searches[n](query_of(c), depth)
            ranks = [rank_of(hits, a) for a in needed(c)]
            ok = all(r is not None and r <= k for r in ranks)
            found[n] += ok
            if also_k:
                found_also[n] += all(r is not None and r <= also_k for r in ranks)
            row[n] = ranks
            text = ", ".join("-" if r is None else str(r) for r in ranks)
            cell = f"{text + ('' if ok else ' miss'):>16}"
            cells.append(cell if ok else paint(cell, "fail"))
        rows.append(row)
        question = query_of(c) if len(c.turns) == 1 else f"(turn {len(c.turns)}) {query_of(c)}"
        print(f"{c.id:4} {question[:58]:<58}" + "".join(cells))
    total = len(cases)
    print(
        f"{'':4} {f'recall at {k}':<58}"
        + "".join(scored(f"{found[n]} of {total}", 16) for n in names)
    )
    if also_k:
        print(
            f"{'':4} {f'recall at {also_k}':<58}"
            + "".join(scored(f"{found_also[n]} of {total}", 16) for n in names)
        )
    note = f"A number is the article's rank (1 is best); - means not in the top {depth}."
    print("\n" + paint(note, "dim"))
    return {"k": k, "questions": total, "found": found, "found_also": found_also, "rows": rows}


def print_hits(title: str, hits: list[Hit]) -> None:
    print(paint(title, "head"))
    if not hits:
        print("  (nothing: no chunk shares a word with the query)")
    for rank, (doc, score) in enumerate(hits, start=1):
        m = doc.metadata
        print(f"  {rank}. {score:>8.4f}  {m['chunk_id']:<9} {m['status']:<8} {m['title'][:60]}")


def format_articles(hits: list[Hit]) -> str:
    """The retrieved text a fixed pipeline puts in the prompt: id, title, and chunk."""
    return "\n\n".join(
        f"[{d.metadata['article_id']}] {d.metadata['title']}\n{d.page_content}" for d, _ in hits
    )


def compact(hits: list[Hit], snippet: int = 200) -> list[dict[str, str]]:
    """A short ranked page of results for a search tool: id, title, and a snippet each."""
    return [
        {
            "id": d.metadata["article_id"],
            "title": d.metadata["title"],
            "snippet": d.page_content[:snippet],
        }
        for d, _ in hits
    ]


# End to end: the harness's run_set, with this lab's recordings and results.


def run_agents(
    build_agent: Callable[[BaseChatModel, list], Any],
    recording: str,
    mode: Mode,
    case_ids: list[str] | None = None,
    runs: int = RUNS,
    label: str | None = None,
    extra: list | None = None,
) -> dict[str, Any]:
    """Run the questions through the agent build_agent(model, middleware) returns, `runs` times
    each, and return the harness's results. In record mode the results file is written too."""
    set_mode(mode)
    out = run_set(
        lambda model: build_agent(model, [ceiling(), *(extra or [])]),
        load_lab_cases(case_ids),
        label=label or recording,
        recording=RECORDINGS / f"{recording}.json",
        mode=mode,
        runs=runs,
        live_model=live_model if mode != "offline" else None,
        model_name=MODEL_ID,
        results=RESULTS / f"{label or recording}.json" if mode == "record" else None,
    )
    if mode == "record":
        KB.save_query_vectors()
    return out


def no_recording(out: dict[str, Any]) -> str | None:
    """The NoRecording message of the first run that hit one, if any."""
    for r in out["runs"]:
        if r["error"] and NoRecording.__name__ in r["error"]:
            return r["error"].split(": ", 1)[1]
    return None


def searches_of(run: dict[str, Any]) -> int:
    return sum(c["name"] == "search_kb" for c in run["tool_calls"])


def per_case(out: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per case: passes, mean model calls, input tokens, searches, and the first run's reply."""
    rows: dict[str, dict[str, Any]] = {}
    for r in out["runs"]:
        row = rows.setdefault(
            r["case_id"],
            {"passed": 0, "runs": 0, "calls": 0, "input": 0, "searches": 0, "reply": r["reply"]},
        )
        row["passed"] += r["passed"]
        row["runs"] += 1
        row["calls"] += r["model_calls"]
        row["input"] += r["input_tokens"]
        row["searches"] += searches_of(r)
    for row in rows.values():
        for k in ("calls", "input", "searches"):
            row[k] = round(row[k] / row["runs"], 1)
    return rows


def write_json(label: str, data: dict[str, Any]) -> None:
    """Write results/<label>.json, which the deck and the lesson page read numbers from."""
    RESULTS.mkdir(exist_ok=True)
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    (RESULTS / f"{label}.json").write_text(text, encoding="utf-8")


def recorded(label: str) -> dict[str, Any] | None:
    """A shipped results file, or None if it has not been recorded."""
    path = RESULTS / f"{label}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def bill(out: dict[str, Any], case_ids: list[str] | None = None) -> dict[str, Any]:
    """The numbers slide 12 compares: pass rate, model calls, input tokens, cost, latency. With
    case_ids, only those questions' runs count."""
    runs = [r for r in out["runs"] if not case_ids or r["case_id"] in case_ids]
    n = len(runs) or 1
    latencies = sorted(r["latency_s"] for r in runs)
    p95 = latencies[min(len(latencies) - 1, -(-95 * len(latencies) // 100) - 1)] if runs else 0
    return {
        "passed": f"{sum(r['passed'] for r in runs)} of {len(runs)} runs",
        "model calls": f"{sum(r['model_calls'] for r in runs) / n:.2f} a question",
        "input tokens": f"{sum(r['input_tokens'] for r in runs) / n:,.0f} a question",
        "cost": f"${sum(r['cost'] for r in runs) / n:.6f} a question",
        "mean latency": f"{sum(r['latency_s'] for r in runs) / n:.1f} s",
        "p95 latency": f"{p95:.1f} s",
    }


def print_compare(columns: dict[str, dict[str, Any]], case_ids: list[str] | None = None) -> None:
    """Print each question's result under each driver, then the bill for each. With case_ids,
    only those questions, in the rows and in the bill."""
    rows = {name: per_case(out) for name, out in columns.items()}
    names = list(columns)
    ids = list(next(iter(rows.values())))
    if case_ids:
        ids = [i for i in ids if i in case_ids]
    width = 38
    print(paint(f"{'':5}" + "".join(f"{n:>{width}}" for n in names), "head"))
    sub = f"{'passed':>12}{'calls':>8}{'in tokens':>11}{'searches':>10}"
    print(paint(f"{'':5}" + "".join(f"{sub:>{width}}" for _ in names), "head"))
    for i in ids:
        cells = []
        for n in names:
            row = rows[n].get(i)
            if row is None:
                cells.append(f"{'':>{width}}")
                continue
            passed = f"{row['passed']} of {row['runs']}"
            rest = f"{row['calls']:>8}{row['input']:>11,.0f}{row['searches']:>10}"
            pad = max(0, width - max(12, len(passed)) - len(rest)) + max(0, 12 - len(passed))
            tone = band_tone(row["passed"], row["runs"])
            cells.append(" " * pad + paint(passed, tone) + rest)
        print(f"{i:5}" + "".join(cells))
    note = (
        "calls, in tokens and searches are means over a question's runs. searches counts\n"
        "search_kb calls; one model call can ask for two searches at once. A question with two\n"
        "turns makes one model call per turn even in the fixed pipeline."
    )
    print("\n" + paint(note, "dim") + "\n")
    scope = f"the {len(ids)} questions above" if case_ids else "all questions"
    print(paint(f"The bill, over {scope}:", "head"))
    bills = {n: bill(out, case_ids) for n, out in columns.items()}
    for key in next(iter(bills.values())):
        cells = [scored(bills[n][key], width) for n in names]
        print(f"  {key:<14}" + "".join(cells))


def print_runs(out: dict[str, Any]) -> None:
    """Print every run of every case: tool calls in order, then the reply."""
    for r in out["runs"]:
        status = paint("PASS", "ok") if r["passed"] else paint("fail", "fail")
        print(f"\n{r['case_id']} run {r['run']}: {status}, {r['model_calls']} model calls")
        for c in r["tool_calls"]:
            print(f"  {c['name']}({json.dumps(c['args'], ensure_ascii=False)})")
        if r["reasons"]:
            print(paint(f"  why it failed: {'; '.join(r['reasons'])}", "fail"))
        print("  reply: " + r["reply"][:600].replace("\n", " "))


# The command line.


def modes() -> argparse.ArgumentParser:
    """The flags every command takes: --offline, or --record (maintainers); live otherwise."""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--offline", action="store_true", help="replay the recordings, no key")
    common.add_argument("--record", action="store_true", help="maintainers: save this live run")
    return common


def mode_of(args: argparse.Namespace) -> Mode:
    return "offline" if args.offline else "record" if args.record else "live"


def run_cli(
    explain_keyword: Callable[[str, str], None],
    build_agent: Callable[[BaseChatModel, list], Any],
) -> None:
    """Command line for starter.py and the solutions."""
    parser = argparse.ArgumentParser(description=f"{BANK}'s knowledge base and its agent.")
    sub = parser.add_subparsers(dest="command", required=True)
    common = modes()
    sub.add_parser("questions", parents=[common], help="Part 1: the 30 labeled questions")
    recall = sub.add_parser("recall", parents=[common], help="Part 1: recall at k")
    recall.add_argument("--k", type=int, default=5)
    search = sub.add_parser("search", parents=[common], help="Part 1: each matcher's top k")
    search.add_argument("query")
    search.add_argument("--k", type=int, default=5)
    explain = sub.add_parser("explain", parents=[common], help="Part 1: one score, by word")
    explain.add_argument("query")
    explain.add_argument("chunk_id")
    sub.add_parser("baseline", parents=[common], help="Part 4: the fixed pipeline's results")
    agent = sub.add_parser("agent", parents=[common], help="Part 4: the questions, your agent")
    agent.add_argument("--case", action="append", help="one case id (repeatable): show runs")
    args = parser.parse_args()
    mode = mode_of(args)
    set_mode(mode)
    try:
        if args.command == "questions":
            for c in load_lab_cases():
                turns = " / ".join(c.turns)
                print(f"{c.id:4} {turns}")
        elif args.command == "recall":
            recall_table(
                {
                    "keyword": lambda q, n: KB.keyword_search(q, n),
                    "semantic": lambda q, n: KB.semantic_search(q, n),
                },
                k=args.k,
            )
        elif args.command == "search":
            print_hits(f"keyword (BM25) for {args.query!r}:", KB.keyword_search(args.query, args.k))
            print_hits(
                f"\nsemantic (cosine similarity) for {args.query!r}:",
                KB.semantic_search(args.query, args.k),
            )
        elif args.command == "explain":
            explain_keyword(args.query, args.chunk_id)
        elif args.command == "baseline":
            show_baseline()
        elif args.command == "agent":
            out = run_agents(build_agent, "agent", mode, args.case)
            if message := no_recording(out):
                print(message)
                return
            columns = {"your agent": out}
            if baseline := recorded("pipeline"):
                columns = {"fixed pipeline (recorded)": baseline, **columns}
            print_compare(columns, args.case)
            if args.case:
                print_runs(out)
    except NoRecording as e:
        print(e)
    except NotImplementedError as e:
        print(f"{paint('Not written yet', 'todo')}: {e}")


def show_baseline() -> None:
    """Print the fixed pipeline's recorded results and, per question, whether its search found
    the needed articles (yes / no / no answer)."""
    out = recorded("pipeline")
    if out is None:
        print("results/pipeline.json has not been recorded yet.")
        return
    rows = per_case(out)
    cases = {c.id: c for c in load_lab_cases()}
    print(paint(f"{'':5}{'passed':>8}  {'retrieved?':<12} question", "head"))
    for case_id, row in rows.items():
        case = cases[case_id]
        if needed(case):
            hits = KB.hybrid_search(query_of(case), 5)
            got = all(rank_of(hits, a) for a in needed(case))
            retrieved = "yes" if got else "no"
        else:
            retrieved = "(no answer)"
        tones: dict[str, Tone] = {"yes": "ok", "no": "fail"}
        tone = tones.get(retrieved)
        shown = (
            retrieved.ljust(12)
            if tone is None
            else paint(retrieved, tone) + " " * (12 - len(retrieved))
        )
        passed = f"{row['passed']} of {row['runs']}"
        print(f"{case_id:5}{scored(passed, 8)}  {shown} {' / '.join(case.turns)[:70]}")
    print()
    for key, value in bill(out).items():
        print(f"{key:<14}{scored(value, 0)}")
    note = "(q29 and q30 have two turns, so the pipeline makes one model call per turn.)"
    print(paint(note, "dim"))
