"""Search and Agents lab, stretch: the solutions to stretch.py, run the same way.

uv run lab search_and_agents solutions/stretch.py fuse --offline              # Part 2: rank fusion
uv run lab search_and_agents solutions/stretch.py filter --offline            # Part 2: status = current
uv run lab search_and_agents solutions/stretch.py pipeline --offline          # Part 3: the fixed pipeline
uv run lab search_and_agents solutions/stretch.py rerank --offline            # Part 5: a small-model rerank
uv run lab search_and_agents solutions/stretch.py rerank --prefer-current --offline
uv run lab search_and_agents solutions/stretch.py rerank --shuffle 3 --offline
uv run lab search_and_agents solutions/stretch.py chunks --size 300           # Part 6 (live: needs a key)
uv run lab search_and_agents solutions/stretch.py pipeline --rewrite --offline        # Part 7
uv run lab search_and_agents solutions/stretch.py pipeline --rewrite --check --offline
uv run lab search_and_agents solutions/stretch.py subagent --offline          # Part 8: a search sub-agent
uv run lab search_and_agents solutions/stretch.py tokenizer --offline         # Part 9: another tokenizer
"""

import re

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from ink_2026_winter_ai_course.workshops_v2.search_and_agents._plumbing import (
    KB,
    RULES,
    compact,
    format_articles,
)
from ink_2026_winter_ai_course.workshops_v2.search_and_agents._stretch_plumbing import (
    run_stretch_cli,
)
from ink_2026_winter_ai_course.workshops_v2.search_and_agents.bm25 import STOP
from ink_2026_winter_ai_course.workshops_v2.search_and_agents.kb import Hit

# Part 2: rank fusion: score = sum of 1 / (RRF_K + rank). kb.py uses 10; try 60, the usual default.
RRF_K = 10
# Part 3: the fixed pipeline's prompt. {articles} becomes the retrieved text.
PIPELINE_PROMPT = (
    "You answer customers of Tamga Bank. Answer only from the articles below. "
    f"{RULES}\n\nArticles:\n{{articles}}"
)
# Part 5: the rerank step's instruction (step 2 adds a preference).
PREFER_CURRENT = "Prefer current articles over archived ones."
# Part 7: the patches' prompts.
REWRITE_PROMPT = (
    "Rewrite the customer's last message as one short search query for the bank's knowledge "
    "base. Use the conversation to fill in what the message leaves out. Reply with the query "
    "only.\n\nConversation:\n{conversation}"
)
CHECK_PROMPT = (
    "Does this message need a search of the bank's knowledge base to answer? Reply yes or no.\n"
    "\nMessage: {message}"
)
# Part 8: the sub-agent's prompt.
SEARCHER_PROMPT = (
    "You search Tamga Bank's knowledge base to answer one question. Search, read, and reply "
    "with the answer and the ids of the articles it came from, like [HC-101]. If nothing "
    "answers it, say so."
)
MAIN_PROMPT = (
    "You are the support assistant for Tamga Bank, a retail bank in Kazakhstan. Ask the "
    f"knowledge base with ask_kb before every answer. {RULES}"
)


# Part 2: fuse and filter.


def fuse(keyword_hits: list[Hit], semantic_hits: list[Hit], k: int = 5) -> list[Hit]:
    """Merge two ranked lists by position: each article scores the sum of 1 / (RRF_K + rank)
    over the lists it is in. Return the top k as (Document, score), best first."""
    scores: dict[str, float] = {}
    docs = {}
    for hits in (keyword_hits, semantic_hits):
        for rank, (doc, _) in enumerate(hits, start=1):
            article = doc.metadata["article_id"]
            scores[article] = scores.get(article, 0.0) + 1 / (RRF_K + rank)
            docs.setdefault(article, doc)
    ranked = sorted(scores, key=lambda a: (-round(scores[a], 6), a))
    return [(docs[a], round(scores[a], 4)) for a in ranked[:k]]


def fused_search(query: str, k: int = 5, current: bool = False) -> list[Hit]:
    """Both matchers' top 50, fused. With current=True, archived articles are left out first."""
    return fuse(KB.keyword_search(query, 50, current), KB.semantic_search(query, 50, current), k)


# Part 3: a fixed pipeline.


def build_pipeline(
    model: BaseChatModel, middleware: list, rewrite: bool = False, check: bool = False
):
    """Return the fixed pipeline as an agent with no tools: before its one model call, a
    dynamic prompt searches with the customer's last message and puts the top 5 in the prompt.
    Part 7 adds two patches: rewrite the query from the conversation, and skip the search when
    the message needs none."""

    @dynamic_prompt
    def retrieve(request: ModelRequest) -> str:
        messages = request.state["messages"]
        query = messages[-1].text
        if check and not needs_search(request.model, query):
            return PIPELINE_PROMPT.format(articles="(no search was needed)")
        if rewrite:
            query = rewrite_query(request.model, messages)
        return PIPELINE_PROMPT.format(articles=format_articles(KB.hybrid_search(query, 5)))

    return create_agent(model, [], middleware=[retrieve, *middleware])


# Part 5: rerank.


class Ranking(BaseModel):
    """The candidates' ids, most relevant first."""

    ids: list[str] = Field(description="every candidate id, most relevant to the query first")


def rerank(model: BaseChatModel, query: str, hits: list[Hit], instruction: str = "") -> list[Hit]:
    """Ask the small model to put the candidates in order of relevance to the query, with
    structured output. Return the hits in that order; any it leaves out go last."""
    lines = [
        f"[{d.metadata['article_id']}] ({d.metadata['status']}) {d.metadata['title']}: "
        f"{d.page_content[:200]}"
        for d, _ in hits
    ]
    prompt = (
        "Order these knowledge-base articles by how well each answers the customer's question, "
        f"best first. {instruction}\n\nQuestion: {query}\n\nCandidates:\n" + "\n".join(lines)
    )
    ranking = model.with_structured_output(Ranking, method="json_schema").invoke(prompt)
    by_id = {d.metadata["article_id"]: (d, s) for d, s in hits}
    ordered = [by_id[i] for i in dict.fromkeys(ranking.ids) if i in by_id]  # type: ignore[union-attr]
    return ordered + [h for h in hits if h not in ordered]


# Part 6: chunking.


def chunk(text: str, size: int) -> list[str]:
    """Split one article's text into chunks of about `size` characters, at sentence ends."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if current and len(current) + 1 + len(sentence) > size:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks


# Part 7: patch the pipeline.


def rewrite_query(model: BaseChatModel, messages: list) -> str:
    """Return the last message rewritten as a standalone search query, using the conversation."""
    conversation = "\n".join(f"{m.type}: {m.text}" for m in messages)
    return model.invoke([HumanMessage(REWRITE_PROMPT.format(conversation=conversation))]).text


def needs_search(model: BaseChatModel, message: str) -> bool:
    """Return False when the message needs no search, for example "thanks"."""
    reply = model.invoke([HumanMessage(CHECK_PROMPT.format(message=message))]).text
    return not reply.strip().lower().startswith("no")


# Part 8: a search sub-agent.


def build_subagent_agent(model: BaseChatModel, middleware: list):
    """Return a main agent whose one tool, ask_kb, runs a search sub-agent and returns only
    its answer and sources."""

    @tool
    def search_kb(query: str, limit: int = 5) -> list[dict]:
        """Search Tamga Bank's help-center and policy articles. Returns the id, title, and a
        snippet of each match, best first. Use short keyword queries. Search again with other
        words if nothing fits."""
        return compact(KB.hybrid_search(query, limit))

    @tool
    def get_article(article_id: str) -> str:
        """Fetch the full text of one article by its id, for example HC-101."""
        return KB.article(article_id) or f"No article {article_id}. Search for its id first."

    searcher = create_agent(model, [search_kb, get_article], system_prompt=SEARCHER_PROMPT)

    @tool
    def ask_kb(question: str) -> str:
        """Ask the knowledge base one question. Returns an answer with its article ids."""
        result = searcher.invoke({"messages": [HumanMessage(question)]})
        return result["messages"][-1].text

    return create_agent(model, [ask_kb], system_prompt=MAIN_PROMPT, middleware=middleware)


# Part 9: build the index yourself.


def split_tokenize(text: str) -> list[str]:
    """Split on anything that is not a letter or digit, so E-4417 becomes e and 4417."""
    return [w for w in re.findall(r"\w+", text.lower()) if w not in STOP]


if __name__ == "__main__":
    run_stretch_cli(globals())
