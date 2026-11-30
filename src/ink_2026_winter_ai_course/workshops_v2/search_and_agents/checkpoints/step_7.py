"""Search and Agents lab: Tamga Bank's support agent, and the two matchers it searches with.

    uv run lab search_and_agents starter.py questions --offline                 # Part 1: the 30 questions
    uv run lab search_and_agents starter.py recall --offline                    # Part 1: recall at 5
    uv run lab search_and_agents starter.py search "E-4417" --offline           # Part 1: top 5, with scores
    uv run lab search_and_agents starter.py explain "E-4417" HC-101#1 --offline # Part 1: one score, word by word
    uv run lab search_and_agents starter.py baseline --offline                  # Part 4: the fixed pipeline
    uv run lab search_and_agents starter.py agent --offline                     # Part 4: your agent, 32 questions
    uv run lab search_and_agents starter.py agent --offline --case q25          # Part 4: one question's runs

Given to you (in _plumbing.py and kb.py):
    KB: the knowledge base, with keyword_search, semantic_search, hybrid_search, article
    the model: ChatOpenRouter(model=MODEL_ID); offline it replays
    the harness: 32 labeled questions, each run 3 times, graded, and measured
    the ceiling: the plumbing stops any run at CEILING (25) model calls. Do not raise it
"""

from langchain.agents import create_agent  # noqa: F401
from langchain.agents.middleware import ToolCallLimitMiddleware  # noqa: F401
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool

from ink_2026_winter_ai_course.workshops_v2.search_and_agents._plumbing import (
    KB,  # noqa: F401
    RULES,
    compact,  # noqa: F401
    run_cli,
)
from ink_2026_winter_ai_course.workshops_v2.search_and_agents.bm25 import tokenize  # noqa: F401

MAX_SEARCHES = 4
SYSTEM_PROMPT = (
    "You are the support assistant for Tamga Bank, a retail bank in Kazakhstan. You have tools "
    f"to search the bank's knowledge base. {RULES} Search the knowledge base before every "
    "answer, follow-up questions included. Never answer a question about the Bank from memory."
)


def explain_keyword(query: str, chunk_id: str) -> None:
    """Print each query word's share of one chunk's BM25 score, then the total."""
    index = KB.keyword_index
    position = KB.position[chunk_id]
    total = 0.0
    for word in tokenize(query):
        share = index.word_score(word, position)
        total += share
        rarity = index.idf.get(word, 0.0)
        count = index.counts[position].get(word, 0)
        print(f"{word:<16} rarity {rarity:5.2f}   in the chunk {count}x   share {share:6.2f}")
    print(f"{'total':<16} {total:.2f}")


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


def build_agent(model: BaseChatModel, middleware: list):
    """Return the agent: create_agent with the two tools, SYSTEM_PROMPT, and `middleware`
    (the plumbing passes its 25-call ceiling in it)."""
    cap = ToolCallLimitMiddleware(tool_name="search_kb", run_limit=MAX_SEARCHES)
    return create_agent(
        model,
        [search_kb, get_article],
        system_prompt=SYSTEM_PROMPT,
        middleware=[*middleware, cap],
    )


if __name__ == "__main__":
    run_cli(explain_keyword, build_agent)
