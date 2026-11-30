"""Keyword search: BM25 in about 40 lines, with no library. Worth a read.

A chunk scores higher when it shares the query's words, more for rare words (a code like
E-4417 is in one article; "card" is in hundreds), with diminishing returns for repeats, and less
for long chunks. The index is built once; a query is a lookup, not a model call.
"""

import math
import re
from collections import Counter
from collections.abc import Callable

K1 = 1.5  # how fast repeats stop helping
B = 0.75  # how much a long chunk is penalized
# Words in nearly every question; dropping them keeps "the" and "how" from scoring.
STOP = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for", "from", "has",
    "have", "how", "i", "if", "in", "is", "it", "its", "me", "my", "of", "on", "or", "our",
    "that", "the", "their", "this", "to", "was", "what", "when", "which", "who", "will", "with",
    "you", "your",
}  # fmt: skip
WORD = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")  # keeps e-4417, cr-310 and 0.95 whole


def tokenize(text: str) -> list[str]:
    """Return the lowercase words of a text, codes kept whole, stop words dropped."""
    return [w for w in WORD.findall(text.lower()) if w not in STOP]


class Bm25Index:
    """BM25 scores for a fixed list of texts. `scores` returns (score, position), best first."""

    def __init__(self, texts: list[str], tokenizer: Callable[[str], list[str]] = tokenize):
        self.tokenize = tokenizer
        self.counts = [Counter(tokenizer(t)) for t in texts]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.avg_length = sum(self.lengths) / len(texts)
        docs_with_word: Counter[str] = Counter()
        for c in self.counts:
            docs_with_word.update(c.keys())
        n = len(texts)
        self.idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in docs_with_word.items()}

    def word_score(self, word: str, position: int) -> float:
        """Return one query word's share of one text's score: rarity times a capped count."""
        n = self.counts[position].get(word, 0)
        if not n:
            return 0.0
        length_norm = 1 - B + B * self.lengths[position] / self.avg_length
        return self.idf[word] * n * (K1 + 1) / (n + K1 * length_norm)

    def score(self, query: str, position: int) -> float:
        """Return the BM25 score of one text for a query: the sum over the query's words."""
        return sum(self.word_score(w, position) for w in set(self.tokenize(query)))

    def scores(self, query: str) -> list[tuple[float, int]]:
        """Return (score, position) for every text that shares a word with the query, best
        first. Scores are rounded so the order is the same on every machine."""
        scored = [(round(self.score(query, i), 4), i) for i in range(len(self.counts))]
        return sorted((s for s in scored if s[0] > 0), key=lambda s: (-s[0], s[1]))
