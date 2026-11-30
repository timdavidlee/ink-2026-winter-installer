"""Plumbing for stretch.py: one command per stretch part. You don't need to edit this file.

Each command runs your function from stretch.py (or the solution's), measures it, and prints the
numbers the part asks for."""

import argparse
import random
from collections.abc import Callable
from typing import Any

import numpy as np

from ink_2026_winter_ai_course.workshops_v2.search_and_agents import _plumbing as p
from ink_2026_winter_ai_course.workshops_v2.search_and_agents.kb import (
    KnowledgeBase,
    best_per_article,
)
from ink_2026_winter_ai_course.workshops_v2.search_and_agents.semantic import embed_live
from ink_2026_winter_ai_course.workshops_v2.shared.console import band_tone, paint
from ink_2026_winter_ai_course.workshops_v2.shared.harness import (
    NoRecording,
    Recording,
    RecordingModel,
)

RERANK_POOL = 30  # Part 5: the fused results the small model reorders
SUBSET = 200  # Part 6: articles re-chunked (every help-center article, then library articles)
SHUFFLE_SEED = 7
SHOW_ORDER = ("q22", "q18")  # Part 5: print these questions' top 10, before and after


def small_model(mode: p.Mode, recording: Recording, run: int = 0) -> RecordingModel:
    """The small model for one step outside an agent (Part 5): replays offline, live otherwise."""
    live = p.small_live_model() if mode != "offline" else None
    return RecordingModel(recording=recording, live=live, run=run)


def cmd_fuse(fns: dict[str, Any], mode: p.Mode) -> None:
    p.recall_table(
        {
            "keyword": lambda q, n: p.KB.keyword_search(q, n),
            "semantic": lambda q, n: p.KB.semantic_search(q, n),
            "your fused": lambda q, n: fns["fused_search"](q, n),
        },
        k=5,
        also_k=50,
    )


def cmd_filter(fns: dict[str, Any], mode: p.Mode) -> None:
    changed = 0
    head = f"{'':4} {'top result, no filter':<40} {'top result, current only':<40}"
    print(paint(head, "head"))
    for c in p.load_lab_cases():
        q = p.query_of(c)
        before = fns["fused_search"](q, 1, current=False)
        after = fns["fused_search"](q, 1, current=True)
        a = _label(before[0][0]) if before else "-"
        b = _label(after[0][0]) if after else "-"
        mark = paint("  <- changed", "warn") if a != b else ""
        changed += a != b
        print(f"{c.id:4} {a:<40} {b:<40}{mark}")
    print(f"\nThe filter changed the top result of {changed} questions.")


def _label(doc) -> str:
    m = doc.metadata
    return f"{m['article_id']} ({m['status']}) {m['title']}"[:40]


def cmd_pipeline(fns: dict[str, Any], mode: p.Mode, rewrite: bool, check: bool) -> None:
    name = "pipeline" + ("-rewrite" if rewrite else "") + ("-check" if check else "")

    def build(model, middleware):
        if rewrite or check:
            return fns["build_pipeline"](model, middleware, rewrite=rewrite, check=check)
        return fns["build_pipeline"](model, middleware)

    out = p.run_agents(build, name, mode)
    if message := p.no_recording(out):
        print(message)
        return
    columns = {name: out}
    if not (rewrite or check):
        print_slide3(out)
    elif baseline := p.recorded("pipeline"):
        columns = {"pipeline (recorded)": baseline, **columns}
    if agent := p.recorded("agent-capped"):
        columns["agent (recorded)"] = agent
    print()
    p.print_compare(columns)


def print_slide3(out: dict[str, Any]) -> None:
    """The slide 3 table: for each question, was the article retrieved, and was the answer
    right? Retrieved and wrong is a prompt problem; not retrieved and wrong, a search problem."""
    rows = p.per_case(out)
    cases = {c.id: c for c in p.load_lab_cases()}
    cells = {(r, a): [] for r in ("yes", "no") for a in ("right", "wrong")}
    for case_id, row in rows.items():
        case = cases[case_id]
        if not p.needed(case):
            continue
        hits = p.KB.hybrid_search(p.query_of(case), 5)
        retrieved = "yes" if all(p.rank_of(hits, a) for a in p.needed(case)) else "no"
        right = "right" if row["passed"] * 2 > row["runs"] else "wrong"
        cells[(retrieved, right)].append(case_id)
    print(paint("Slide 3 table (a question is right when most of its runs pass):", "head") + "\n")
    print(paint(f"{'':16}{'answered right':<40}answered wrong", "head"))
    for r in ("yes", "no"):
        right = ", ".join(cells[(r, "right")]) or "-"
        wrong = ", ".join(cells[(r, "wrong")]) or "-"
        print(f"{'retrieved ' + r:<16}{right[:38]:<40}{wrong}")


def cmd_rerank(
    fns: dict[str, Any], mode: p.Mode, prefer_current: bool, shuffle: int
) -> dict[str, Any]:
    current = not prefer_current
    instruction = fns["PREFER_CURRENT"] if prefer_current else ""
    name = "rerank" + ("-prefer-current" if prefer_current else "")
    if shuffle:
        name += "-shuffle"
    recording = Recording(p.RECORDINGS / f"{name}.json", p.SMALL_MODEL_ID)
    cases = [c for c in p.load_lab_cases() if p.needed(c)]
    runs = shuffle or 1
    found_before = 0
    found_after = [0] * runs
    top5s: dict[str, list[frozenset[str]]] = {}
    orders: dict[str, dict[str, list[str]]] = {}
    for c in cases:
        q = p.query_of(c)
        pool = p.KB.hybrid_search(q, RERANK_POOL, current=current)
        found_before += _found(pool[:5], c)
        for run in range(runs):
            candidates = list(pool)
            if shuffle:
                random.Random(SHUFFLE_SEED * 100 + run).shuffle(candidates)
            model = small_model(mode, recording, run)
            ranked = fns["rerank"](model, q, candidates, instruction)
            found_after[run] += _found(ranked[:5], c)
            top5 = frozenset(d.metadata["article_id"] for d, _ in ranked[:5])
            top5s.setdefault(c.id, []).append(top5)
            if not shuffle and c.id in SHOW_ORDER:
                _print_order(c.id, q, pool, ranked)
                orders[c.id] = {
                    "before": [_label(d) for d, _ in pool[:10]],
                    "after": [_label(d) for d, _ in ranked[:10]],
                }
    if mode == "record":
        recording.save()
    total = len(cases)
    pool_name = "no filter" if prefer_current else "current only"
    score = paint(f"{found_before} of {total}", band_tone(found_before, total))
    print(f"\nrecall at 5, fused, {pool_name}: {score}")
    for run in range(runs):
        label = f" (run {run + 1})" if shuffle else ""
        score = paint(f"{found_after[run]} of {total}", band_tone(found_after[run], total))
        print(f"recall at 5, reranked{label}: {score}")
    moved = [i for i, tops in top5s.items() if len(set(tops)) > 1]
    if shuffle:
        print(
            f"\nThe set of top 5 articles changed between runs for {len(moved)} of {total} questions: "
            f"{', '.join(moved) or '-'}"
        )
    out = {
        "label": name,
        "model": p.SMALL_MODEL_ID,
        "questions": total,
        "found_before": found_before,
        "found_after": found_after,
        "top5_changed": moved,
        "orders": orders,
    }
    if mode == "record":
        p.write_json(name, out)
    return out


def _found(hits, case) -> bool:
    return all(p.rank_of(hits, a) for a in p.needed(case))


def _print_order(case_id: str, query: str, before, after) -> None:
    print(paint(f"\n{case_id} {query}", "head"))
    print(paint(f"  {'rank':<5}{'before the rerank':<44}after the rerank", "head"))
    for rank in range(10):
        a = _label(before[rank][0]) if rank < len(before) else ""
        b = _label(after[rank][0]) if rank < len(after) else ""
        print(f"  {rank + 1:<5}{a:<44}{b}")


def cmd_chunks(fns: dict[str, Any], mode: p.Mode, size: int, title: bool) -> dict[str, Any]:
    """Part 6: re-chunk a subset of articles, embed the chunks live, and compare recall."""
    kb = p.KB
    help_center = [a for a, m in kb.articles.items() if m["source"] == "help_center"]
    library = [a for a, m in kb.articles.items() if m["source"] == "library"]
    subset = help_center + library[: SUBSET - len(help_center)]
    cases = [c for c in p.load_lab_cases() if p.needed(c)]
    if mode == "offline":
        print("Part 6 embeds new chunks, so it runs live only (about $0.002). Drop --offline.")
        return {}
    chunks: list[tuple[str, str]] = []
    for article_id in subset:
        body = "\n".join(
            d.page_content for d in kb.chunks if d.metadata["article_id"] == article_id
        )
        for text in fns["chunk"](body, size):
            prefix = f"{kb.articles[article_id]['title']}\n" if title else ""
            chunks.append((article_id, prefix + text))
    vectors = np.asarray(embed_live([t for _, t in chunks]), dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    found = 0
    for c in cases:
        query = np.asarray(kb.embeddings.embed_query(p.query_of(c)), dtype=np.float32)
        sims = vectors @ (query / np.linalg.norm(query))
        order = sorted(range(len(chunks)), key=lambda i: (-round(float(sims[i]), 4), i))
        top: list[str] = []
        for i in order:
            if chunks[i][0] not in top:
                top.append(chunks[i][0])
            if len(top) == 5:
                break
        found += all(a in top for a in p.needed(c))
    shipped = sum(
        _found(
            best_per_article(
                [
                    h
                    for h in kb.vector_store.similarity_search_with_score(
                        p.query_of(c), k=len(kb.chunks)
                    )
                    if h[0].metadata["article_id"] in subset
                ],
                5,
            ),
            c,
        )
        for c in cases
    )
    print(
        f"{len(subset)} articles, {len(chunks)} chunks of about {size} characters"
        + (", each with its article title" if title else "")
    )
    mine = paint(f"{found} of {len(cases)}", band_tone(found, len(cases)))
    theirs = paint(f"{shipped} of {len(cases)}", band_tone(shipped, len(cases)))
    print(f"semantic recall at 5, your chunks:   {mine}")
    print(f"semantic recall at 5, shipped chunks (one per section): {theirs}")
    return {
        "size": size,
        "title": title,
        "articles": len(subset),
        "chunks": len(chunks),
        "found": found,
        "shipped_found": shipped,
        "questions": len(cases),
    }


def cmd_subagent(fns: dict[str, Any], mode: p.Mode) -> None:
    out = p.run_agents(fns["build_subagent_agent"], "subagent", mode)
    if message := p.no_recording(out):
        print(message)
        return
    columns = {"sub-agent": out}
    if agent := p.recorded("agent-capped"):
        columns = {"agent (recorded)": agent, **columns}
    p.print_compare(columns)
    note = "The sub-agent's own calls run inside ask_kb; the numbers above count every call."
    print("\n" + paint(note, "dim"))


def cmd_tokenizer(fns: dict[str, Any], mode: p.Mode) -> None:
    split_kb = KnowledgeBase(mode=mode, tokenizer=fns["split_tokenize"])
    p.recall_table(
        {
            "shipped tokenizer": lambda q, n: p.KB.keyword_search(q, n),
            "your tokenizer": lambda q, n: split_kb.keyword_search(q, n),
        }
    )
    for q in ("What does error E-4417 mean?", "E-4417"):
        print()
        p.print_hits(f"shipped tokenizer, {q!r}:", p.KB.keyword_search(q, 5))
        p.print_hits(f"your tokenizer, {q!r}:", split_kb.keyword_search(q, 5))


def run_stretch_cli(fns: dict[str, Any]) -> None:
    """Command line for stretch.py and solutions/stretch.py."""
    parser = argparse.ArgumentParser(description="Search and Agents lab, stretch parts.")
    sub = parser.add_subparsers(dest="command", required=True)
    common = p.modes()
    sub.add_parser("fuse", parents=[common], help="Part 2: rank fusion, recall at 5 and 50")
    sub.add_parser("filter", parents=[common], help="Part 2: the status = current filter")
    pipeline = sub.add_parser("pipeline", parents=[common], help="Part 3: the fixed pipeline")
    pipeline.add_argument("--rewrite", action="store_true", help="Part 7: rewrite the query")
    pipeline.add_argument("--check", action="store_true", help="Part 7: needs-search check")
    rerank = sub.add_parser("rerank", parents=[common], help="Part 5: a small-model rerank")
    rerank.add_argument("--prefer-current", action="store_true", help="no filter; instruct")
    rerank.add_argument("--shuffle", type=int, default=0, help="shuffle and rerank N times")
    chunks = sub.add_parser("chunks", parents=[common], help="Part 6: re-chunk and re-embed")
    chunks.add_argument("--size", type=int, default=300)
    chunks.add_argument("--title", action="store_true", help="prefix the article title")
    sub.add_parser("subagent", parents=[common], help="Part 8: search behind one tool")
    sub.add_parser("tokenizer", parents=[common], help="Part 9: another tokenizer")
    args = parser.parse_args()
    mode = p.mode_of(args)
    p.set_mode(mode)
    commands: dict[str, Callable[[], Any]] = {
        "fuse": lambda: cmd_fuse(fns, mode),
        "filter": lambda: cmd_filter(fns, mode),
        "pipeline": lambda: cmd_pipeline(fns, mode, args.rewrite, args.check),
        "rerank": lambda: cmd_rerank(fns, mode, args.prefer_current, args.shuffle),
        "chunks": lambda: cmd_chunks(fns, mode, args.size, args.title),
        "subagent": lambda: cmd_subagent(fns, mode),
        "tokenizer": lambda: cmd_tokenizer(fns, mode),
    }
    try:
        commands[args.command]()
    except NoRecording as e:
        print(e)
    except NotImplementedError as e:
        print(f"{paint('Not written yet', 'todo')}: {e}")
