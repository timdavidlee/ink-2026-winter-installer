"""Semantic search: an embedding model turns a text into a list of 1,536 numbers, a point in
space, and texts that mean similar things land near each other. Every chunk's point ships in
data/chunk_vectors.npy, so only the question needs embedding.

Question embeddings are recorded like model replies: offline, a question that was embedded in a
recorded run gets the same numbers back; any other question needs a live call (about
$0.000001 each)."""

import base64
import hashlib
import json
from pathlib import Path
from typing import Literal

import httpx
import numpy as np
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

from ink_2026_winter_ai_course.llm import get_api_key
from ink_2026_winter_ai_course.workshops_v2.shared.harness import NoRecording

EMBEDDING_MODEL = "openai/text-embedding-3-small"  # served by OpenAI only, so vectors match
URL = "https://openrouter.ai/api/v1/embeddings"
BATCH = 100
Mode = Literal["live", "record", "offline"]


def _key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def embed_live(texts: list[str]) -> list[list[float]]:
    """Return one embedding per text from the OpenRouter embeddings endpoint (needs a key)."""
    key = get_api_key().get_secret_value()
    out: list[list[float]] = []
    for start in range(0, len(texts), BATCH):
        reply = httpx.post(
            URL,
            headers={"Authorization": f"Bearer {key}"},
            json={"model": EMBEDDING_MODEL, "input": texts[start : start + BATCH]},
            timeout=120,
        )
        reply.raise_for_status()
        out += [row["embedding"] for row in reply.json()["data"]]
    return out


class RecordedEmbeddings(Embeddings):
    """The embedding model, replayed from a file of recorded vectors when offline.

    offline: a text with no recorded vector raises NoRecording. live: calls the model.
    record (maintainers): calls the model for new texts and saves them with save()."""

    def __init__(self, path: Path, mode: Mode = "offline") -> None:
        self.path = path
        self.mode = mode
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.vectors: dict[str, str] = data.get("vectors", {})
        self.texts: dict[str, str] = data.get("texts", {})  # key: the text, for maintainers

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        missing = [t for t in dict.fromkeys(texts) if _key(t) not in self.vectors]
        if missing and self.mode == "offline":
            raise NoRecording(
                f"No recorded embedding for {missing[0][:60]!r} in {self.path.name}. Offline "
                "replays the shipped questions only; run live to try your own."
            )
        if missing:
            for text, vector in zip(missing, embed_live(missing), strict=True):
                raw = np.asarray(vector, dtype=np.float32).tobytes()
                self.vectors[_key(text)] = base64.b64encode(raw).decode("ascii")
                self.texts[_key(text)] = text
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def _vector(self, text: str) -> list[float]:
        raw = base64.b64decode(self.vectors[_key(text)])
        return np.frombuffer(raw, dtype=np.float32).tolist()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "model": EMBEDDING_MODEL,
            "vectors": dict(sorted(self.vectors.items())),
            "texts": dict(sorted(self.texts.items())),
        }
        self.path.write_text(json.dumps(data, indent=0) + "\n", encoding="utf-8")


def load_vector_store(
    chunks: list[Document], vectors: np.ndarray, embeddings: Embeddings
) -> InMemoryVectorStore:
    """Return an InMemoryVectorStore holding the chunks with their shipped vectors. It is what
    InMemoryVectorStore.from_documents(chunks, embeddings) builds, without re-embedding."""
    store = InMemoryVectorStore(embeddings)
    for doc, vector in zip(chunks, vectors.astype(np.float32), strict=True):
        assert doc.id is not None
        store.store[doc.id] = {
            "id": doc.id,
            "vector": vector,
            "text": doc.page_content,
            "metadata": doc.metadata,
        }
    return store
