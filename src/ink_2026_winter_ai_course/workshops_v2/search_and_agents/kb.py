"""Tamga Bank's knowledge base: 404 articles in 1,449 chunks, with both indexes built.

    kb = KnowledgeBase()                      # offline: replays recorded question embeddings
    kb.keyword_search("E-4417", k=5)          # BM25 (bm25.py)
    kb.semantic_search("The money I sent to my brother never arrived.")  # semantic.py
    kb.hybrid_search("...", k=5)              # both, fused by rank, current articles only
    kb.article("HC-101")                      # the full text of one article

Every search returns articles, best first, as (Document, score): the Document is the article's
best-scoring chunk, with metadata article_id, title, status, product, chunk_id. An article has
one or more chunks (one per section); a search scores chunks and keeps each article's best.
"""

import json
import threading
from collections.abc import Callable
from pathlib import Path

import numpy as np
from langchain_core.documents import Document

from ink_2026_winter_ai_course.workshops_v2.search_and_agents.bm25 import Bm25Index, tokenize
from ink_2026_winter_ai_course.workshops_v2.search_and_agents.semantic import (
    Mode,
    RecordedEmbeddings,
    load_vector_store,
)

HERE = Path(__file__).parent
DATA = HERE / "data"
QUERY_VECTORS = HERE / "recordings" / "query_vectors.json"
BANK = "Tamga Bank"
RRF_K = 10  # rank fusion: score = sum of 1 / (RRF_K + rank) over the lists
FUSE_DEPTH = 50  # how many articles of each list go into the fusion
Hit = tuple[Document, float]


def current_only(doc: Document) -> bool:
    """The metadata filter: keep current articles, drop archived ones. A WHERE clause."""
    return doc.metadata["status"] == "current"


def best_per_article(hits: list[Hit], k: int) -> list[Hit]:
    """Keep each article's best chunk, in order, and return the first k articles."""
    seen: set[str] = set()
    out: list[Hit] = []
    for doc, score in hits:
        if doc.metadata["article_id"] not in seen:
            seen.add(doc.metadata["article_id"])
            out.append((doc, score))
            if len(out) == k:
                break
    return out


def rank_fusion(lists: list[list[Hit]], k: int = 5, rrf_k: int = RRF_K) -> list[Hit]:
    """Merge ranked lists by position, not by raw score: each article gets the sum of
    1 / (rrf_k + rank) over the lists it is in (rank 1 is the best). Reciprocal rank fusion."""
    scores: dict[str, float] = {}
    docs: dict[str, Document] = {}
    for hits in lists:
        for rank, (doc, _) in enumerate(hits, start=1):
            article = doc.metadata["article_id"]
            scores[article] = scores.get(article, 0.0) + 1 / (rrf_k + rank)
            docs.setdefault(article, doc)
    ranked = sorted(scores, key=lambda a: (-round(scores[a], 6), a))
    return [(docs[a], round(scores[a], 4)) for a in ranked[:k]]


class KnowledgeBase:
    """The articles, their chunks, a BM25 index, and a vector store with the shipped vectors."""

    def __init__(
        self,
        mode: Mode = "offline",
        tokenizer: Callable[[str], list[str]] = tokenize,
        query_vectors: Path = QUERY_VECTORS,
    ) -> None:
        self.articles = {a["id"]: a for a in _read_jsonl(DATA / "articles.jsonl")}
        rows = _read_jsonl(DATA / "chunks.jsonl")
        self.chunks = [
            Document(
                id=r["chunk_id"],
                page_content=f"{r['heading']}\n{r['text']}",
                metadata={
                    "article_id": r["article_id"],
                    "chunk_id": r["chunk_id"],
                    "title": self.articles[r["article_id"]]["title"],
                    "status": self.articles[r["article_id"]]["status"],
                    "product": self.articles[r["article_id"]]["product"],
                },
            )
            for r in rows
        ]
        self.position = {d.id: i for i, d in enumerate(self.chunks)}  # chunk id: list position
        self.keyword_index = Bm25Index([d.page_content for d in self.chunks], tokenizer)
        self.embeddings = RecordedEmbeddings(query_vectors, mode)
        vectors = np.load(DATA / "chunk_vectors.npy")
        self.vector_store = load_vector_store(self.chunks, vectors, self.embeddings)
        self.lock = threading.RLock()  # the agent may run two searches at once

    def keyword_search(self, query: str, k: int = 5, current: bool = False) -> list[Hit]:
        """BM25: the k articles whose best chunk shares the most (rare) words with the query.
        An article with no word in common is not returned, so this can return fewer than k."""
        hits = [(self.chunks[i], s) for s, i in self.keyword_index.scores(query)]
        if current:
            hits = [h for h in hits if current_only(h[0])]
        return best_per_article(hits, k)

    def semantic_search(self, query: str, k: int = 5, current: bool = False) -> list[Hit]:
        """Embeddings: the k articles whose best chunk is closest in meaning to the query.
        Always returns k articles; the score is a cosine similarity, not a confidence."""
        with self.lock:
            hits = self.vector_store.similarity_search_with_score(
                query, k=len(self.chunks), filter=current_only if current else None
            )
        hits = sorted(((d, round(s, 4)) for d, s in hits), key=lambda h: (-h[1], h[0].id))
        return best_per_article(hits, k)

    def hybrid_search(self, query: str, k: int = 5, current: bool = True) -> list[Hit]:
        """Both matchers, fused by rank, current articles only: the search the fixed pipeline
        and the agent use."""
        return rank_fusion(
            [
                self.keyword_search(query, FUSE_DEPTH, current),
                self.semantic_search(query, FUSE_DEPTH, current),
            ],
            k,
        )

    def article(self, article_id: str) -> str | None:
        """Return the full text of one article: title, status, then every section."""
        meta = self.articles.get(article_id)
        if meta is None:
            return None
        parts = [d.page_content for d in self.chunks if d.metadata["article_id"] == article_id]
        head = f"{article_id}: {meta['title']} ({meta['status']}, from {meta['effective_date']})"
        return "\n\n".join([head, *parts])

    def save_query_vectors(self) -> None:
        """Maintainers: save the question embeddings a recorded run made."""
        self.embeddings.save()


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
