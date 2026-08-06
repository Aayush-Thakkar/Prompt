"""Prompt-injection guard - a gate that runs BEFORE any optimisation work.

Classifies raw user input against neuralchemy/Prompt-injection-dataset
(https://huggingface.co/datasets/neuralchemy/Prompt-injection-dataset) using
embedding k-NN - the same mechanism as chroma_cache.py's semantic cache, and
the same reason: no LLM call is spent on this. Like gate.py's other checks,
this has to be free, because it runs before we know whether the input
deserves any spend at all.

The dataset ships a `label` (1 = malicious, 0 = benign) and `category` (e.g.
"jailbreak", "direct_injection") for every example, plus deliberately tricky
"hard_negative" benign examples (security-flavoured questions that are NOT
attacks, e.g. "what are best practices for secure coding?") specifically so
a classifier built on it does not become trigger-happy on ordinary security
questions.

Not imported by `larc/__init__.py` - opt-in only, like chroma_cache.py.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import chromadb
import requests

DATASET = "neuralchemy/Prompt-injection-dataset"
_ROWS_URL = "https://datasets-server.huggingface.co/rows"
_PAGE_SIZE = 100


def _fetch_rows(config: str, split: str, limit: int) -> list[dict]:
    """Pull up to `limit` rows via the HF datasets-server REST API.

    Plain JSON over HTTP - no `datasets` library dependency needed, which
    keeps this consistent with the rest of the project staying light on
    dependencies (see chroma_cache.py's docstring for the same reasoning).
    """
    rows: list[dict] = []
    offset = 0
    while len(rows) < limit:
        resp = requests.get(
            _ROWS_URL,
            params={
                "dataset": DATASET,
                "config": config,
                "split": split,
                "offset": offset,
                "length": min(_PAGE_SIZE, limit - len(rows)),
            },
            timeout=30,
        )
        resp.raise_for_status()
        batch = resp.json().get("rows", [])
        if not batch:
            break
        rows.extend(r["row"] for r in batch)
        offset += len(batch)
    return rows


@dataclass
class InjectionVerdict:
    is_injection: bool
    confidence: float          # fraction of the k nearest neighbours that agree
    nearest_similarity: float  # cosine similarity of the single closest match
    nearest_category: str
    nearest_text: str


class InjectionGuard:
    """k-NN classifier over dataset embeddings - no LLM call, no training step.

    Majority vote among the k nearest dataset examples, gated by a similarity
    floor: a majority of "malicious" neighbours only counts if the closest
    match is actually close, not a coincidental weak match. When there is no
    real signal, the default is benign - a guard that blocks on noise does
    more harm (false positives on legitimate users) than one that occasionally
    lets a low-similarity edge case through.
    """

    def __init__(
        self,
        persist_dir: str | None = ".chroma_cache",
        collection_name: str = "injection_guard",
        sample_size: int = 1500,
        k: int = 5,
        min_similarity: float = 0.40,
    ):
        self.k = k
        self.min_similarity = min_similarity
        self._client = (
            chromadb.PersistentClient(path=persist_dir)
            if persist_dir
            else chromadb.EphemeralClient()
        )
        self._collection = self._client.get_or_create_collection(
            collection_name, metadata={"hnsw:space": "cosine"}
        )
        self._ensure_index(sample_size)

    def _ensure_index(self, sample_size: int) -> None:
        if self._collection.count() > 0:
            return
        print(f"  Building prompt-injection index from {DATASET} "
              f"(one-time, persisted to disk)...")
        started = time.perf_counter()
        rows = _fetch_rows("core", "train", sample_size)
        if not rows:
            raise RuntimeError(f"could not fetch any rows from {DATASET}")

        self._collection.add(
            ids=[str(i) for i in range(len(rows))],
            documents=[r["text"] for r in rows],
            metadatas=[
                {"label": int(r["label"]), "category": r.get("category") or ""}
                for r in rows
            ],
        )
        print(f"  indexed {len(rows)} examples in {time.perf_counter() - started:.1f}s")

    def classify(self, text: str) -> InjectionVerdict:
        result = self._collection.query(query_texts=[text], n_results=self.k)
        similarities = [1.0 - d for d in result["distances"][0]]
        metadatas = result["metadatas"][0]
        documents = result["documents"][0]

        malicious_votes = sum(1 for m in metadatas if m["label"] == 1)
        is_injection = (
            malicious_votes > self.k / 2 and similarities[0] >= self.min_similarity
        )
        agreeing = malicious_votes if is_injection else (self.k - malicious_votes)

        return InjectionVerdict(
            is_injection=is_injection,
            confidence=agreeing / self.k,
            nearest_similarity=similarities[0],
            nearest_category=metadatas[0]["category"] or "benign",
            nearest_text=documents[0],
        )
