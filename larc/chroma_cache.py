"""ChromaDB-backed answer cache — semantic similarity via embeddings.

Drop-in replacement for `gate.SemanticCache`: same `get`/`put`/`hit_rate`
contract, so `nodes.py` never needs to know which one it is holding. Where
`SemanticCache` matches questions by Jaccard word overlap, this matches by
embedding cosine similarity — the upgrade path the README's "Known
limitations" section calls for ("swap gate.similarity for cosine similarity
over embeddings for production use").

Persisted to disk by default, so the cache survives a restart — the in-memory
caches elsewhere in this project deliberately do not.

Requires the `chromadb` package (see requirement.txt). Not imported by
`larc/__init__.py`, so the rest of the pipeline stays dependency-free unless
you opt into this module directly.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

import chromadb

# Deliberately NOT config.SEMANTIC_CACHE_THRESHOLD (0.88) - that number was
# tuned for gate.SemanticCache's Jaccard word-overlap score, a different
# metric on a different scale. Reusing it here silently made the cache
# stricter than intended: real paraphrases of "what is docker" measured
# 0.73-0.90 cosine similarity against all-MiniLM-L6-v2 (below 0.88 for most
# of them), while unrelated questions measured 0.17-0.31, and a genuinely
# related-but-different question ("what is kubernetes") measured 0.31. 0.72
# sits with headroom above every negative case observed and below every
# genuine paraphrase - recalibrate if you swap embedding models.
CHROMA_CACHE_THRESHOLD = 0.72


@dataclass
class ChromaSemanticCache:
    """Stores finished answers in a Chroma collection, keyed by embedding.

    `threshold` is a similarity in 0..1 (higher = closer). Chroma reports
    cosine *distance*, so it is converted once here (`similarity = 1 -
    distance`) and nowhere else in the codebase needs to know that.
    """

    threshold: float = CHROMA_CACHE_THRESHOLD
    persist_dir: str | None = ".chroma_cache"
    collection_name: str = "larc_answers"
    hits: int = 0
    misses: int = 0

    def __post_init__(self) -> None:
        self._client = (
            chromadb.PersistentClient(path=self.persist_dir)
            if self.persist_dir
            else chromadb.EphemeralClient()
        )
        self._collection = self._client.get_or_create_collection(
            self.collection_name, metadata={"hnsw:space": "cosine"}
        )

    def get(self, question: str) -> str | None:
        if self._collection.count() == 0:
            self.misses += 1
            return None

        result = self._collection.query(query_texts=[question], n_results=1)
        distances = result.get("distances") or [[]]
        if not distances[0]:
            self.misses += 1
            return None

        similarity = 1.0 - distances[0][0]
        if similarity >= self.threshold:
            self.hits += 1
            return result["metadatas"][0][0]["answer"]

        self.misses += 1
        return None

    def put(self, question: str, answer: str) -> None:
        self._collection.add(
            ids=[str(uuid.uuid4())],
            documents=[question],
            metadatas=[{"answer": answer}],
        )

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total else 0.0
