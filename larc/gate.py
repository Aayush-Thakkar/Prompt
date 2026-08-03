"""Step 0 - the Gate.

Two cheap checks that run before any money is spent:

  1. Have we answered this question already?  -> return the stored answer.
  2. Is the prompt already well written?      -> skip the rewrite step.

Both checks are deliberately free of LLM calls. A gate that costs an API call
to run defeats its own purpose.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .config import SEMANTIC_CACHE_THRESHOLD, WELL_STRUCTURED_THRESHOLD

_PUNCT = re.compile(r"[^\w\s]")
_STOP = {
    "a", "an", "the", "me", "my", "i", "you", "is", "are", "was", "of", "to",
    "for", "on", "in", "and", "or", "please", "can", "could", "would", "about",
}


def normalize(text: str) -> str:
    return _PUNCT.sub(" ", text.lower()).strip()


def content_tokens(text: str) -> set[str]:
    return {t for t in normalize(text).split() if t not in _STOP}


def similarity(a: str, b: str) -> float:
    """Jaccard overlap of content words.

    Dependency-free on purpose. If you want real semantic matching, replace
    this with embedding cosine similarity - the rest of the file is unchanged.
    """
    ta, tb = content_tokens(a), content_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


@dataclass
class SemanticCache:
    """Stores finished answers, keyed by the question that produced them."""

    threshold: float = SEMANTIC_CACHE_THRESHOLD
    _entries: list[tuple[str, str]] = field(default_factory=list)
    hits: int = 0
    misses: int = 0

    def get(self, question: str) -> str | None:
        for stored_q, answer in self._entries:
            if similarity(question, stored_q) >= self.threshold:
                self.hits += 1
                return answer
        self.misses += 1
        return None

    def put(self, question: str, answer: str) -> None:
        self._entries.append((question, answer))

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total else 0.0


# ---------------------------------------------------------------------------
# "Is this prompt already good?"
# ---------------------------------------------------------------------------

_FORMAT_WORDS = re.compile(
    r"\b(bullet|list|table|json|steps?|sentence|paragraph|markdown|csv)\b", re.I
)
_LENGTH_WORDS = re.compile(
    r"\b(\d+\s*(words?|bullets?|sentences?|items?|points?)|briefly|concise|short)\b",
    re.I,
)
_AUDIENCE_WORDS = re.compile(
    r"\b(beginner|expert|child|student|professional|non-technical|layman|"
    r"engineer|manager)\b",
    re.I,
)


def structure_score(prompt: str) -> float:
    """How well specified is this prompt already, from 0 to 1.

    Four signals, equally weighted: does it name an output format, does it
    bound the length, does it name an audience, and is it specific enough to
    act on at all.
    """
    signals = [
        bool(_FORMAT_WORDS.search(prompt)),
        bool(_LENGTH_WORDS.search(prompt)),
        bool(_AUDIENCE_WORDS.search(prompt)),
        len(normalize(prompt).split()) >= 10,
    ]
    return sum(signals) / len(signals)


def is_well_structured(prompt: str) -> bool:
    """True when rewriting this prompt would be a waste of an API call."""
    return structure_score(prompt) >= WELL_STRUCTURED_THRESHOLD
