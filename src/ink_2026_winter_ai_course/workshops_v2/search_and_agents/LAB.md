# Search and Agents: lab

Tamga Bank is a retail bank in Kazakhstan. Its support assistant answers customers from the bank's knowledge base: 404 articles in 1,449 chunks (help-center articles, term sheets, branch FAQs, procedures, client letters). In this lab you find out which questions each of two matchers loses, then give the model the search tool and compare its bill with a fixed pipeline's.

You work with Claude Code, one small change at a time, and check each change yourself. Before each part, write down your prediction first, then run it.

**Prerequisite:** Agent Anatomy 101 (the loop, tools, tool results, the ceiling, `create_agent`, middleware).

## Before you start

1. From the repository root, run `uv sync`.
2. Put your OpenRouter key in `.env` at the repository root: `OPENROUTER_API_KEY=sk-or-...`. Only live runs need it.
3. Open this folder in a terminal:

   ```bash
   cd src/ink_2026_winter_ai_course/workshops_v2/search_and_agents
   ```

4. Check that the plumbing works:

   ```bash
   uv run lab search_and_agents starter.py questions --offline
   ```

   You should see 32 questions, `q01` to `q30`, then `n01` and `n02`.

## How a step works

- **Each step** has a goal, something to look at first, and a prediction to write down.
- **You write the prompts.** Each edit is a short task in plain words, such as "tell Claude to write the body of `get_article`". Write your own prompt for Claude Code from it, then read the code it wrote against the check under the task. Stuck? The blockquote under each task is a prompt that works: compare it with yours.
- **A bigger edit comes in small sub-steps** (a, b, c), one task each. Each check is about reading the code, not running it. A step with one small change has one task; a step that only measures has none.
- **Short of time?** The solution prompt under "Short of time?" does the whole step at once. `/lab-forward` fills in a core step of `starter.py` with no Claude Code. The stretch parts are written in `stretch.py`, and their solution is in `solutions/stretch.py`.
- **Run the command once, at the end of the step.** A half-finished step can't be replayed `--offline`.

## How the lab runs

- **`--offline`** replays recorded live runs: the model's replies, and the embeddings of every recorded question. Your own code still runs, with no network call and no key. A recording covers only the shipped code paths: if you change a prompt, a tool's docstring, or a tool's output, offline stops with `No recorded reply for this request`. Drop `--offline` to run it live.
- **Live** (no flag) calls the model through OpenRouter. All 32 questions through the agent, 3 runs each, cost about $0.06. One question costs well under a cent.
- **Claude Code** spends on the same key. Doing this whole lab with Claude Code on Sonnet 5.5, core and stretch, cost about $0.51 when measured on 2026-11-29 (about $0.40 for the core, estimated).
- **The models:** `anthropic/claude-haiku-5.5` (`MODEL_ID`) answers, with reasoning off. The stretch rerank, rewrite and check steps use `SMALL_MODEL_ID`, also Haiku in this lab. The embedding model is `openai/text-embedding-3-small`; every chunk's vector ships in `data/chunk_vectors.npy`.
- **The ceiling:** the plumbing stops any run at 25 model calls (`CEILING`). It protects the shared keys, so don't raise it. It is not your guardrail. In Part 4 you write your own.
- **Stuck?** In Claude Code, `/lab-status` shows your step. `/lab-forward` fills in the current step and moves you to the next one. `/lab-back` undoes your edits on this step. `/lab-restore` puts back the file you had before your last `/lab-forward` or `/lab-back`. Your file is saved to `.lab_backups/` first, so nothing is lost. If Claude Code runs from the repository root, add `--lab search_and_agents` to any of the four, e.g. `/lab-status --lab search_and_agents`.

## What's here

| File | What |
|---|---|
| `starter.py` | Your file for the core: `explain_keyword` (Part 1), `search_kb`, `get_article`, `build_agent` (Part 4). The `TODO`s are yours |
| `stretch.py` | Your file for the stretch parts, with `solutions/stretch.py` beside it |
| `kb.py` | The knowledge base: `keyword_search`, `semantic_search`, `hybrid_search` (both, fused by rank, current articles only), `article` |
| `bm25.py` | Keyword search in about 40 lines. Worth a read |
| `semantic.py` | Search by meaning: question embeddings, and the vector store with the shipped vectors |
| `_plumbing.py`, `_stretch_plumbing.py` | The model, the harness, the ceiling, the command lines. No need to edit them |
| `data/` | `articles.jsonl`, `chunks.jsonl`, `chunk_vectors.npy`, and `cases.jsonl` (the 32 labeled questions) |
| `recordings/` | The recorded live runs and question embeddings that `--offline` replays |
| `results/` | What each recorded run measured. `pipeline.json` is the fixed pipeline's baseline |
| `checkpoints/` | The start of every step, for `/lab-forward` |

**The harness, in two lines.** `data/cases.jsonl` holds 32 questions: 30 with the ids of the articles that answer them, and 2 that no article answers. Each has a check its answer must pass (the right fact and a citation of the article, or "I could not find this in the knowledge base"); the harness runs each question 3 times and reports the pass rate, model calls, input tokens, and latency.

**Recall at 5,** in plain words: for how many of the 30 questions were all the articles it needs among the top 5 results? No model call is needed, so it runs in seconds and costs nothing. A two-part question needs both of its articles in the top 5.

## Core (25 minutes)

### Part 1: two matchers, head to head (about 10 minutes)

The two matchers, in one line each (slides 4 and 6): **keyword search (BM25)** ranks chunks by the words they share with the question, counting rare words for more. **Semantic search** ranks chunks by how close their meaning is to the question, using an embedding: a list of 1,536 numbers per text.

**Step 1: predict, then measure recall** (lecture slide 3).

**Goal:** measure retrieval on its own, with no model call (slide 3: measure retrieval separately from the answer). Recall at 5 counts, for each matcher, the questions whose articles are all in its top 5.

**Look first:** list the questions again:

```bash
uv run lab search_and_agents starter.py questions --offline
```

**Predict first.** Next to each of the 30 answerable questions (`q01` to `q30`), write **K** (keyword will find it), **S** (semantic will find it), or **B** (both). Do this yourself, not with Claude Code. Each matcher's recall at 5 is somewhere between 0 and 30 of 30.

**Nothing to match:** this step changes no code, and `recall` makes no model call.

Check: run

```bash
uv run lab search_and_agents starter.py recall --offline
```

The last line says `recall at 5   16 of 30   24 of 30`. A number is the article's rank; `miss` means it was not in the top 5. Compare the ranks with your marks. Find one question that keyword loses and semantic wins, and one the other way round.

**Step 2: one keyword score, word by word** (lecture slide 4).

**Goal:** print each query word's share of one chunk's BM25 score, to see why keyword search tells E-4417 from E-4471 (slide 4: a word found in few documents counts for more).

**Look first:** open `starter.py` and read `explain_keyword`: a stub that raises `Not written yet`. The values it prints come from `KB.keyword_index` (see `bm25.py`): `word_score`, `idf` (the rarity), and `counts`.

**Predict first.** On slide 4, `e-4417` was in one toy article of five and `error` in two, so the rare word did most of the work. The question is "What does error E-4417 mean?". For the E-4417 article (`HC-101#1`) and the E-4471 article (`HC-102#1`), which word gives the largest share, and which chunk totals more?

One task does this step:

**Your turn: write the prompt.** Tell Claude to write `explain_keyword(query, chunk_id)` in `starter.py`: for each word of `tokenize(query)`, print the word, its rarity (`idf`), how often it is in the chunk (`counts`), and its share of the score (`word_score`), all from `KB.keyword_index` at `KB.position[chunk_id]`; then print the total of the shares. Print the numbers with two decimals, so your totals compare with the ones below. The layout of the line is yours.

> In `starter.py`, write `explain_keyword(query, chunk_id)`. Use `index = KB.keyword_index` and `position = KB.position[chunk_id]`. For each `word` in `tokenize(query)`, set `share = index.word_score(word, position)`, `rarity = index.idf.get(word, 0.0)`, and `count = index.counts[position].get(word, 0)`, and print one line: `f"{word:<16} rarity {rarity:5.2f}   in the chunk {count}x   share {share:6.2f}"`. Add up the shares and print `f"{'total':<16} {total:.2f}"` at the end. Change nothing else.

Check: read `explain_keyword`: one printed line per word with rarity, count, and share, then the total of the shares.

**Nothing has to match exactly:** `explain` makes no model call and replays nothing. Print the numbers with two decimals, so your totals compare with the ones below.

Check: run

```bash
uv run lab search_and_agents starter.py explain "What does error E-4417 mean?" "HC-101#1" --offline
uv run lab search_and_agents starter.py explain "What does error E-4417 mean?" "HC-102#1" --offline
```

The first chunk (the E-4417 article) totals 17.14, and `e-4417` gives 11.17 of it. The second (the E-4471 article) totals 14.92, all from `error` and `mean`. Which word is rarest? Why does the code decide the race?

**Step 3: a question with no answer** (lecture slide 7).

**Goal:** see what each matcher returns for a question the knowledge base cannot answer (slide 7: a question with no answer still returns 5 results; a similarity score is not a confidence).

**Look first:** no article covers safe deposit boxes. `n01` in the question list asks "Can I rent a safe deposit box at a branch?"

**Predict first.** A semantic score is a cosine similarity: the closer to 1, the closer in meaning. Will semantic search return fewer than 5 results for `n01`? What top score do you expect?

**Must match exactly:** the two questions, as typed below. `--offline` replays the embeddings of the shipped questions only; any other question stops with `No recorded embedding`: drop `--offline` to run it live.

Check: run

```bash
uv run lab search_and_agents starter.py search "Can I rent a safe deposit box at a branch?" --offline
uv run lab search_and_agents starter.py search "What does error E-4417 mean?" --offline
```

Compare the scores. The keyword results share only common words with the question (run `explain` on the top one to see which words). Semantic still returns 5 results, all about savings deposits, with scores near 0.50. For E-4417, semantic's top result is the wrong article (E-4147) at 0.67, higher than anything on the no-answer list. **A similarity score is not a confidence:** it does not tell you whether the result answers the question.

### Part 4: agentic search (about 15 minutes)

Two terms first (slides 9 and 11). A **fixed pipeline** (RAG) runs one search in code with the customer's message, puts the top 5 results in the prompt, and makes one model call per customer message (`q29` and `q30` have two messages, so two calls). An **agent** gets the search as a tool and decides itself whether to search, what to search for, and when to stop. The fixed pipeline's runs on all 32 questions are recorded in `results/pipeline.json`; you build it yourself in stretch Part 3.

**Step 4: predict, then build the agent** (lecture slide 11).

**Goal:** give the model the search as a tool and let the loop run (slide 11: search is a tool in the loop). The fixed pipeline makes one search and one model call per customer message, so it breaks on follow-ups, two-part questions, and misses (slide 10).

**Look first:** run the recorded pipeline, then open `starter.py` and read the stubs `search_kb`, `get_article`, and `build_agent`. Keep their decorators and docstrings: the model reads each tool's docstring.

```bash
uv run lab search_and_agents starter.py baseline --offline
```

You see the pipeline's result per question, with `retrieved?`: were the needed articles in its top 5? It passed 73 of 96 runs, and made 1 model call on `q25`.

**Predict first.** Write down which of the pipeline's failures the agent will fix. The pipeline made 1 model call on `q25`: how many will the agent make?

**a. The search tool:** a short ranked page of compact results, with ids and snippets.

**Your turn: write the prompt.** Tell Claude to write the body of the search tool `search_kb` in `starter.py`: a short ranked page of results from the knowledge base. The model reads it, so for `--offline` it must return exactly `compact(KB.hybrid_search(query, limit))`, and the decorator and docstring stay exactly as they are.

> In `starter.py`, write the body of `search_kb`: return `compact(KB.hybrid_search(query, limit))`. Keep the decorator and docstring exactly as they are. Change nothing else.

Check: read `search_kb`: one line, `return compact(KB.hybrid_search(query, limit))`, under the unchanged decorator and docstring.

**b. The article tool:** one full article by id, and a hint when the id is wrong.

**Your turn: write the prompt.** Tell Claude to write the body of the article tool `get_article` in `starter.py`: return the full article from `KB.article(article_id)`, and a hint when the id is wrong. The model reads the hint, so it must be exactly `f"No article {article_id}. Search for its id first."`, and the decorator and docstring stay exactly as they are.

> In `starter.py`, write the body of `get_article`: return `KB.article(article_id) or f"No article {article_id}. Search for its id first."`. Keep the decorator and docstring exactly as they are. Change nothing else.

Check: read `get_article`: the article, or the text `No article ... Search for its id first.`, under the unchanged decorator and docstring.

**c. The agent:** `create_agent` with the two tools, so the loop from 101 runs the search.

**Your turn: write the prompt.** Tell Claude to write the body of `build_agent` in `starter.py` with LangChain's `create_agent`: the model, the tools in the order `search_kb`, `get_article`, `SYSTEM_PROMPT` as the system prompt, and the plumbing's `middleware` as it is. Add nothing else.

> In `starter.py`, write the body of `build_agent`: return `create_agent(model, [search_kb, get_article], system_prompt=SYSTEM_PROMPT, middleware=middleware)`. Change nothing else.

Check: read `build_agent`: the tools in the order `search_kb`, `get_article`, with `SYSTEM_PROMPT` and the plumbing's `middleware`.

**Short of time?** This one prompt does a to c:

```text
In `starter.py`, write the bodies of `search_kb`, `get_article`, and `build_agent`. Keep the decorators and docstrings exactly as they are. `search_kb` returns `compact(KB.hybrid_search(query, limit))`. `get_article` returns `KB.article(article_id) or f"No article {article_id}. Search for its id first."`. `build_agent` returns `create_agent(model, [search_kb, get_article], system_prompt=SYSTEM_PROMPT, middleware=middleware)`. Change nothing else.
```

**Must match exactly:** the decorators and docstrings, the tools in the order `search_kb`, `get_article`, `compact(...)` around the search results, and the `get_article` text for a wrong id. `--offline` replays only a model request that matches the recording. If the run stops with `No recorded reply for this request`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab search_and_agents starter.py agent --offline`. You see each question's result under the fixed pipeline and under your agent, then the bill for each: pass rate, model calls, input tokens, cost, and latency.

**Step 5: two questions, two bills** (lecture slide 12).

**Goal:** compare the two drivers on one simple question and one that needs two articles (slide 12: the loop buys recall and judgment with steps).

**Look first:** in the step 4 table, find `q24` ("Can I open an account in euros?", a simple question) and `q25` (it needs two articles).

**Predict first.** You predicted the agent's model calls on `q25` in step 4. The pipeline made 1 model call on `q24`: how many will the agent make, and will it cost more input tokens than the pipeline?

**Nothing new to match:** this step changes no code.

Check: run

```bash
uv run lab search_and_agents starter.py agent --offline --case q24 --case q25
```

Fill in the slide 12 table in your hand-in. For each question, under each driver: model calls, input tokens, and whether it passed. Then read the agent's `q25` runs: which searches did it make, and which article did it open? (One model call can ask for two searches at once, so searches and model calls can differ.) Name the questions only the agent got right, and one the pipeline answered at a fraction of the cost.

**Step 6: cap the searches, and say when a search is required** (lecture slide 12).

**Goal:** stop the agent searching too much and searching too little (slide 12): cap searches per request, and say in the system prompt when a search is required.

**Look first:** look at `q29` in the step 4 table: it passed 1 of 3. In the failed runs, on the second turn ("And to my son's bank account in Germany?"), the agent answered from the first turn's results without searching again (`--case q29` shows each run). That is **searching too little**. Its opposite, **searching too much**, is rewording the same query in a circle.

**Predict first.** Today the agent passes 87 of 96 runs at 2.98 model calls a question, and `q29` 1 of 3. Write down what you expect for both after the cap and the rule.

**a. Cap the searches:** at most 4 `search_kb` calls per request, so the agent can't search in a circle.

**Your turn: write the prompt.** Tell Claude to cap the agent at 4 `search_kb` calls per request in `starter.py`. Add the constant `MAX_SEARCHES = 4` (/lab-status looks for this name), and in `build_agent` add `ToolCallLimitMiddleware(tool_name="search_kb", run_limit=MAX_SEARCHES)` after the plumbing's `middleware`. The cap counts per request, so use `run_limit`, not `thread_limit`, and leave its other settings at their defaults.

> In `starter.py`, add `MAX_SEARCHES = 4` above `SYSTEM_PROMPT`. In `build_agent`, make `cap = ToolCallLimitMiddleware(tool_name="search_kb", run_limit=MAX_SEARCHES)` and pass `middleware=[*middleware, cap]`. Change nothing else.

Check: read `build_agent`: the `cap` on `search_kb` with `run_limit=MAX_SEARCHES`, added after the plumbing's `middleware`.

**b. Say when a search is required:** before every answer, follow-ups included.

**Your turn: write the prompt.** Tell Claude to add a rule to the end of `SYSTEM_PROMPT` in `starter.py`, after `{RULES}`, in the same string: search before every answer. The model reads it, so for `--offline` the text must be exactly, with one space after `{RULES}`: "Search the knowledge base before every answer, follow-up questions included. Never answer a question about the Bank from memory."

> In `starter.py`, add this text to the end of `SYSTEM_PROMPT`, after `{RULES}`, as part of the same string: ` Search the knowledge base before every answer, follow-up questions included. Never answer a question about the Bank from memory.` Change nothing else.

Check: read `SYSTEM_PROMPT`: the two sentences at the end, after `{RULES}`, in the same string.

**Short of time?** This one prompt does a and b:

```text
In `starter.py`, add `MAX_SEARCHES = 4` above `SYSTEM_PROMPT`. Add this text to the end of `SYSTEM_PROMPT`, after `{RULES}`, as part of the same string: ` Search the knowledge base before every answer, follow-up questions included. Never answer a question about the Bank from memory.` In `build_agent`, make `cap = ToolCallLimitMiddleware(tool_name="search_kb", run_limit=MAX_SEARCHES)` and pass `middleware=[*middleware, cap]`.
```

**Must match exactly:** the two sentences of the rule, word for word, with one space after `{RULES}`. Any other wording of the rule runs live only. If the run stops with `No recorded reply for this request`, compare your code with the solution prompt, drop `--offline` to run it live, or run `/lab-forward`.

Check: run `uv run lab search_and_agents starter.py agent --offline` again. The bill with the cap and the rule: pass 88 of 96, 3.06 model calls a question. Compare `q29` and the bill with step 4.

### What you hand in

One row per part. The pipeline row is the recorded baseline from step 4. Write pass rates as runs passed, like `72 of 96`. A dash means the cell does not apply: recall belongs to a search, latency to a model run.

| Part | Row | Recall at 5 | Pass rate | Model calls per question | Input tokens per question | p95 latency | What it still gets wrong (one sentence) |
|---|---|---|---|---|---|---|---|
| 1 | Keyword | | – | 0 | 0 | – | |
| 1 | Semantic | | – | 0 | 0 | – | |
| 4 | Fixed pipeline (recorded) | (count `yes` in `baseline`'s `retrieved?`) | | | | | |
| 4 | Agent | – | | | | | |
| 4 | Agent with the cap and the rule | – | | | | | |

Also hand in: your K/S/B marks and how many matched; the two `explain` totals; the slide 12 table (step 5).

## Stretch

Do these in order, in `stretch.py`. Each part's solution is in `solutions/stretch.py`. `/lab-forward` from step 6 gives you the finished core.

### Part 2: fuse and filter (short)

**Goal:** merge the two matchers' lists by rank, and leave archived articles out first (slide 8: the two matchers fail on opposite queries, so run both and merge).

**Look first:** open `stretch.py` and read the stubs `fuse` and `fused_search`, and `RRF_K = 10` at the top. Don't read `kb.rank_fusion` until you have written `fuse`: it is the same idea.

**Predict first.** Will merging the two lists by rank beat semantic's 24 of 30?

**a. Fuse by rank:** score each article by its position in each list, not by the raw scores.

**Your turn: write the prompt.** Tell Claude to write `fuse` in `stretch.py`, as its docstring says. Score each article by its id (`doc.metadata["article_id"]`), not by chunk: in each list, add `1 / (RRF_K + rank)`, with rank counted from 1. Keep the article's first chunk as its `Document`, sort by score, highest first, ties by article id, and return the top k as `(Document, score)`.

> In `stretch.py`, write `fuse` as its docstring says: score each article (`doc.metadata["article_id"]`, not the chunk) `1 / (RRF_K + rank)` per list it is in, summed, and keep its first chunk as its `Document`; sort by score, ties by article id, and return the top k as `(Document, score)`. Change nothing else.

Check: read `fuse`: a sum of `1 / (RRF_K + rank)` per article id (`doc.metadata["article_id"]`), sorted by score then article id, the top k returned.

**b. Search both, filter first:** each matcher's top 50, with archived articles left out when `current` is set.

**Your turn: write the prompt.** Tell Claude to write `fused_search` in `stretch.py`, as its docstring says: the query as it is to both `KB.keyword_search` and `KB.semantic_search`, each with 50 results and `current`, then `fuse` the two lists with `k`.

> In `stretch.py`, write `fused_search` as its docstring says: fuse `KB.keyword_search(query, 50, current)` and `KB.semantic_search(query, 50, current)`. Change nothing else.

Check: read `fused_search`: both searches with 50 and `current`, passed to `fuse` with `k`.

**Short of time?** This one prompt does a and b:

```text
In `stretch.py`, write `fuse` and `fused_search` as their docstrings say. `fuse` scores each article (`doc.metadata["article_id"]`, not the chunk) `1 / (RRF_K + rank)` per list it is in, summed, and keeps its first chunk as its `Document`; sort by score, ties by article id, and return the top k as `(Document, score)`. `fused_search` fuses `KB.keyword_search(query, 50, current)` and `KB.semantic_search(query, 50, current)`.
```

**Must match exactly:** score by article id (`doc.metadata["article_id"]`), not by chunk: recall counts articles. Fusion makes no model call, and the question embeddings are recorded, so nothing else is replayed. If your fused recall at 5 is lower than 26 of 30 with `RRF_K = 10`, compare your code with `solutions/stretch.py`.

Check: run `uv run lab search_and_agents stretch.py fuse --offline`: record recall at 5 and at 50 for your fused column. Then run `uv run lab search_and_agents stretch.py filter --offline`: each question's top result with no filter and with current articles only, then how many changed. Find a question whose top result changes when archived articles are left out. Then set `RRF_K = 60` (the common default) at the top of `stretch.py` and run `fuse` again.

### Part 3: a fixed pipeline

**Goal:** build the fixed pipeline yourself: one search in code, the top 5 in the prompt, one model call that cites article ids (slides 9 and 10).

**Look first:** in `stretch.py`, read the stub `build_pipeline` and `PIPELINE_PROMPT` above it.

**Predict first.** The agent in Part 4, with the cap, made 3.06 model calls a question. How many will the fixed pipeline make?

Build `build_pipeline` (Part 3 in `stretch.py`): an agent with no tools whose `@dynamic_prompt` searches with the last message, `KB.hybrid_search(query, 5)`, and returns `PIPELINE_PROMPT.format(articles=format_articles(hits))`.

**Must match exactly:** `PIPELINE_PROMPT` as it is, and the search on the last message with `KB.hybrid_search(query, 5)`. If the run stops with `No recorded reply for this request`, compare your code with `solutions/stretch.py`, or drop `--offline` to run it live.

Check: run `uv run lab search_and_agents stretch.py pipeline --offline`: it replays the recorded baseline, prints the slide 3 table (retrieved or not, against answered right or wrong), and compares the bill with the recorded agent.

### Part 5: rerank

**Goal:** reorder the 30 fused candidates with the small model (slide 13: ranking reorders what was retrieved and cannot add what was missed).

**Look first:** in `stretch.py`, read the stub `rerank`, the `Ranking` schema above it, and `PREFER_CURRENT` at the top.

**Predict first.** Fused search finds 26 of 30 in the top 5 and 30 of 30 in the top 50. Can a reranker find an article that fusion missed?

Write `rerank`: ask the small model to order the 30 fused candidates, with `model.with_structured_output(Ranking, method="json_schema")`.

**Must match exactly:** the `Ranking` schema and `PREFER_CURRENT` as they are, and the prompt `rerank` sends, word for word as in `solutions/stretch.py` (the instruction, the question, and one line per candidate). Your own wording runs live only. If a run stops with `No recorded reply for this request`, compare your code with `solutions/stretch.py`, or drop `--offline` to run it live.

Check: run `uv run lab search_and_agents stretch.py rerank --offline` and record recall at 5. Then `--prefer-current` (no filter; the instruction `PREFER_CURRENT` instead) and look at `q18` and `q22`. Then `--shuffle 3`: how often does the top 5 change when only the order of the candidates changes?

### Part 6: chunking (live: needs a key, about $0.002)

**Goal:** re-chunk a 200-article subset at two other sizes, then with each article's title in front of each chunk, and compare semantic recall (slide 6: too large and the meaning blurs; too small and the context is gone).

**Look first:** in `stretch.py`, read the stub `chunk(text, size)`. Today each chunk is one section of an article.

**Predict first.** Will smaller chunks raise semantic recall or lower it?

Write `chunk(text, size)`.

**Nothing has to match:** this part runs live, so nothing is replayed.

Check: run `uv run lab search_and_agents stretch.py chunks --size 300`, then `--size 1500`, then `--size 300 --title`, and compare semantic recall on the 200-article subset.

### Part 7: patch the pipeline

**Goal:** patch the fixed pipeline with a query rewrite for follow-ups, then a "does this need a search?" check, and count what each adds (slide 10: each adds a model decision at a fixed place and cost).

**Look first:** in `stretch.py`, read the stubs `rewrite_query` and `needs_search`, and `REWRITE_PROMPT` and `CHECK_PROMPT` at the top.

**Predict first.** The pipeline passed `q29` 0 of 3, at 1.06 model calls a question. Will rewriting the follow-up fix `q29`?

**Must match exactly:** `REWRITE_PROMPT` and `CHECK_PROMPT` as they are, and what your code fills into them, as in `solutions/stretch.py` (the conversation as one `type: text` line per message). Your own wording runs live only. If a run stops with `No recorded reply for this request`, compare your code with `solutions/stretch.py`, or drop `--offline` to run it live.

Write `rewrite_query`. Check: run `uv run lab search_and_agents stretch.py pipeline --rewrite --offline`: what does it fix (look at `q29`), and what does it cost? The table shows only scores. In the recording, `q29`'s second message becomes a query such as `daily limit mobile app transfer to foreign bank account Germany`: it carries the subject, so why does the search still miss the international transfers article?

Then write `needs_search`. Check: run `uv run lab search_and_agents stretch.py pipeline --rewrite --check --offline`. Count the model calls you have added, and compare the design with Part 4.

### Part 8: a search sub-agent

**Goal:** move the search loop behind one `ask_kb(question)` tool that returns only an answer and its sources (slide 12: for heavy research, a search sub-agent).

**Look first:** in `stretch.py`, read the stub `build_subagent_agent`, and `SEARCHER_PROMPT` and `MAIN_PROMPT` at the top.

**Predict first.** The Part 4 agent, with the cap, sent 4,526 input tokens a question. Will the main agent send more or fewer?

Write `build_subagent_agent`: the main agent's one tool, `ask_kb(question)`, runs a search agent and returns only its answer and sources.

**Must match exactly:** `SEARCHER_PROMPT` and `MAIN_PROMPT` as they are, and the `ask_kb` tool's name, docstring, and output, as in `solutions/stretch.py`: the model reads them. Your own wording runs live only. If the run stops with `No recorded reply for this request`, compare your code with `solutions/stretch.py`, or drop `--offline` to run it live.

Check: run `uv run lab search_and_agents stretch.py subagent --offline` and compare the main agent's input tokens with the recorded agent's.

### Part 9: build the index yourself

**Goal:** rebuild the keyword index with a different tokenizer, and see what happens to the error-code questions (slides 4 and 5: the lab's tokenizer keeps codes whole, so `E-4417` stays `e-4417`).

**Look first:** in `stretch.py`, read the stub `split_tokenize`, and `tokenize` in `bm25.py`.

**Predict first.** Keyword recall at 5 is 16 of 30 today, and keyword search ranks the E-4417 article first (exhibit 1). Will it still win exhibit 1?

Write `split_tokenize`, which splits on anything that is not a letter or a digit.

**Nothing has to match exactly:** keyword search makes no model call and replays nothing.

Check: run `uv run lab search_and_agents stretch.py tokenizer --offline`: what happens to `E-4417`, and to the error-code questions?

## Open challenge (no solution)

Slide 15's last two rows point in opposite directions: the agent is right more often, and the fixed pipeline is cheaper on simple questions. Build a router that sends each question to one of the two, and beat both on the pass rate per dollar across the 32 questions. Your own code paths run live, so they cost real money: keep the plumbing's ceiling in place.
