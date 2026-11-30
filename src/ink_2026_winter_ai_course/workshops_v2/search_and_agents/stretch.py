"""Search and Agents lab, stretch: Parts 2, 3, and 5 to 9, in the order LAB.md gives them.

    uv run lab search_and_agents stretch.py fuse --offline              # Part 2: rank fusion
    uv run lab search_and_agents stretch.py filter --offline            # Part 2: status = current
    uv run lab search_and_agents stretch.py pipeline --offline          # Part 3: the fixed pipeline
    uv run lab search_and_agents stretch.py rerank --offline            # Part 5: a small-model rerank
    uv run lab search_and_agents stretch.py rerank --prefer-current --offline
    uv run lab search_and_agents stretch.py rerank --shuffle 3 --offline
    uv run lab search_and_agents stretch.py chunks --size 300           # Part 6 (live: needs a key)
    uv run lab search_and_agents stretch.py pipeline --rewrite --offline        # Part 7
    uv run lab search_and_agents stretch.py pipeline --rewrite --check --offline
    uv run lab search_and_agents stretch.py subagent --offline          # Part 8: a search sub-agent
    uv run lab search_and_agents stretch.py tokenizer --offline         # Part 9: another tokenizer

Yours: the functions below marked TODO. The solutions are in solutions/stretch.py.
Don't read kb.rank_fusion until you have written fuse: it is the same idea.
"""

# ruff: noqa: F401  (the imports are for the code you write)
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
    # TODO Part 2a.
    raise NotImplementedError("Part 2a: write fuse")


def fused_search(query: str, k: int = 5, current: bool = False) -> list[Hit]:
    """Both matchers' top 50, fused. With current=True, archived articles are left out first."""
    # TODO Part 2b.
    raise NotImplementedError("Part 2b: write fused_search")


# Part 3: a fixed pipeline.


def build_pipeline(
    model: BaseChatModel, middleware: list, rewrite: bool = False, check: bool = False
):
    """Return the fixed pipeline as an agent with no tools: before its one model call, a
    dynamic prompt searches with the customer's last message and puts the top 5 in the prompt.
    Part 7 adds two patches: rewrite the query from the conversation, and skip the search when
    the message needs none."""

    # TODO Part 3.
    raise NotImplementedError("Part 3: write build_pipeline")


# Part 5: rerank.


class Ranking(BaseModel):
    """The candidates' ids, most relevant first."""

    ids: list[str] = Field(description="every candidate id, most relevant to the query first")


def rerank(model: BaseChatModel, query: str, hits: list[Hit], instruction: str = "") -> list[Hit]:
    """Ask the small model to put the candidates in order of relevance to the query, with
    structured output. Return the hits in that order; any it leaves out go last."""
    # TODO Part 5.
    raise NotImplementedError("Part 5: write rerank")


# Part 6: chunking.


def chunk(text: str, size: int) -> list[str]:
    """Split one article's text into chunks of about `size` characters, at sentence ends."""
    # TODO Part 6.
    raise NotImplementedError("Part 6: write chunk")


# Part 7: patch the pipeline.


def rewrite_query(model: BaseChatModel, messages: list) -> str:
    """Return the last message rewritten as a standalone search query, using the conversation."""
    # TODO Part 7.
    raise NotImplementedError("Part 7: write rewrite_query")


def needs_search(model: BaseChatModel, message: str) -> bool:
    """Return False when the message needs no search, for example "thanks"."""
    # TODO Part 7.
    raise NotImplementedError("Part 7: write needs_search")


# Part 8: a search sub-agent.


def build_subagent_agent(model: BaseChatModel, middleware: list):
    """Return a main agent whose one tool, ask_kb, runs a search sub-agent and returns only
    its answer and sources."""

    # TODO Part 8.
    raise NotImplementedError("Part 8: write build_subagent_agent")


# Part 9: build the index yourself.


def split_tokenize(text: str) -> list[str]:
    """Split on anything that is not a letter or digit, so E-4417 becomes e and 4417."""
    # TODO Part 9.
    raise NotImplementedError("Part 9: write split_tokenize")


if __name__ == "__main__":
    run_stretch_cli(globals())
