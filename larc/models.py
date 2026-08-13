"""Data models and the shape-based rewrite cache.

`Spec` is a pydantic model so it can be handed straight to LangChain's output
parsers (and to `.with_structured_output()` once you wire a real provider).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from .gate import normalize

DIFFICULTY_SCORE = {"easy": 0.25, "medium": 0.55, "hard": 0.85}


class Spec(BaseModel):
    """The structured reading of what the user actually wants."""

    task_type: str = Field(
        description=(
            "one of: lookup, explanation, reasoning, generation, "
            "classification, summarization, code"
        )
    )
    difficulty: str = Field(description="one of: easy, medium, hard")
    audience: str = Field(description='short phrase, e.g. "beginner"')
    output_format: str = Field(
        description='concrete structure, e.g. "3 bullet points", "single sentence"'
    )
    length_cap: int = Field(
        description="maximum number of words the answer may use"
    )
    prompt: str = Field(
        description=(
            "the rewritten prompt; it must state the output format and the "
            'word limit, and must end with "No preamble."'
        )
    )

    @property
    def difficulty_score(self) -> float:
        return DIFFICULTY_SCORE.get(self.difficulty.lower().strip(), 0.55)


def fallback_spec(question: str) -> Spec:
    """Used when the rewriter's output cannot be parsed.

    Degrades to something safe: easy difficulty for concise queries (< 25 words)
    so small tiers get used, medium difficulty otherwise.
    """
    words = len(question.strip().split())
    diff = "easy" if words < 25 else "medium"
    return Spec(
        task_type="explanation",
        difficulty=diff,
        audience="general",
        output_format="short prose",
        length_cap=120,
        prompt=f"{question.strip()} Answer in under 120 word. No preamble.",
    )


# ---------------------------------------------------------------------------
# Shape-based caching
# ---------------------------------------------------------------------------

_LENGTH_BUCKETS = (6, 15, 40)


def template_signature(question: str) -> str:
    """A key describing the *shape* of a question, ignoring its subject.

    "tell me about python"   and  "tell me about java"    -> same signature
    "how do i sort a list"   and  "how do i parse a date" -> same signature

    Questions sharing a shape can share a rewrite. That is what produces the
    cache hit rate the economic argument depends on - see telemetry.py.
    """
    words = normalize(question).split()
    frame = " ".join(words[:2]) if words else ""
    bucket = sum(1 for b in _LENGTH_BUCKETS if len(words) > b)
    return f"{frame}|{bucket}|{int('?' in question)}"


@dataclass
class PatternCache:
    """Maps question shapes to reusable rewrites."""

    _entries: dict[str, Spec] = field(default_factory=dict)
    hits: int = 0
    misses: int = 0

    def get(self, question: str) -> Spec | None:
        spec = self._entries.get(template_signature(question))
        if spec is None:
            self.misses += 1
            return None
        self.hits += 1
        return self._retarget(spec, question)

    def put(self, question: str, spec: Spec) -> None:
        self._entries.setdefault(template_signature(question), spec)

    @staticmethod
    def _retarget(spec: Spec, question: str) -> Spec:
        """Reuse a cached rewrite's structure for a new subject.

        The cached prompt was written about a different topic, so keep its
        format and limits and swap in the new request.
        """
        if spec.output_format.lower() == "media":
            new_prompt = f"{question.strip()} No preamble."
        else:
            new_prompt = (
                f"{question.strip()} "
                f"Answer as {spec.output_format}, under {spec.length_cap} words. "
                f"Audience: {spec.audience}. No preamble."
            )
            
        return Spec(
            task_type=spec.task_type,
            difficulty=spec.difficulty,
            audience=spec.audience,
            output_format=spec.output_format,
            length_cap=spec.length_cap,
            prompt=new_prompt,
        )

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total else 0.0
