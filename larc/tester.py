"""Tester — critiques a rewritten prompt without executing it.

Static review only: does the prompt itself look like it will produce a good
answer (clear format, bounded length, no ambiguity)? This is deliberately NOT
the same job as `nodes.verify()`, which scores an actual answer after a model
has produced one - this scores the PROMPT itself, before anyone answers it.
"""

from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from .retry import with_retry

_SYSTEM = """You are a strict prompt reviewer. You do NOT answer the prompt - you
judge whether the prompt itself is well-written enough that a model answering
it would produce a good, well-formed response.

Score from 0 to 1 based on:
- Does it state a concrete output format?
- Is that format actually the RIGHT fit for this specific request, not just
  present? A prompt asking for "list of steps" answered by 3 forced bullet
  points when the steps clearly need more room is a FAIL, not a pass, even
  though a format is technically stated. Reject lazy defaults (bullet points
  slapped on a definition or a comparison that would read better as a table
  or contrasted pairs).
- Does it state a length limit that is reasonably sized to the task, not a
  generic number copy-pasted regardless of complexity?
- Is the intent unambiguous?
- Is it free of contradictory instructions?

`passed` is true only if score >= 0.8 and there are no blocking issues. If not
passed, `feedback` must name the SPECIFIC problem (e.g. "bullet points forced
onto a comparison - use a table or explicit contrasts instead"), not a vague
comment."""


# Rubric for classifier INSTRUCTIONS. The content rubric above is actively
# wrong for these: it scores on output format and length limit, neither of
# which exists for a structured-output classifier, so a reviewer using it
# rejects good instructions round after round for missing a "format" that
# should not be there. Domain-neutral on purpose - it judges whether a
# boundary is well drawn, never what the right boundary is.
_CLASSIFIER_SYSTEM = """You are a strict reviewer of CLASSIFIER INSTRUCTIONS. You do
NOT classify anything - you judge whether the instruction would let a model
draw the right decision boundary.

The classifier returns a structured verdict, so output format, word limits,
tone and audience are all IRRELEVANT. Never ask for them. An instruction that
adds them is worse, not better, and you should say so.

Score from 0 to 1 on:
- Is the positive class defined by its actual defining property, rather than
  named vaguely or left to assumption?
- Are there concrete criteria for what belongs to the positive class?
- Are there explicit NEGATIVE criteria - things that look like the positive
  class but are not? An instruction with no negative criteria is incomplete
  no matter how well written, because that is where classifiers fail.
- Does it resolve the near-miss cases a careless reader would get wrong?

`passed` is true only if score >= 0.8 and there are no blocking issues. If not
passed, `feedback` must name the SPECIFIC missing distinction (e.g. "no
negative criteria - does not say what superficially similar inputs should be
excluded"), not a vague comment, and must never ask for formatting."""


class TestResult(BaseModel):
    score: float = Field(description="quality of the prompt, from 0 to 1")
    passed: bool = Field(description="true only if score >= 0.8 and nothing is blocking")
    feedback: str = Field(
        description="specific, actionable feedback on what to fix; empty string if passed"
    )


class Tester:
    """Uses tool-calling structured output - see Rewriter's docstring for why."""

    def __init__(self, llm: BaseChatModel, mode: str = "content"):
        if mode not in ("content", "classification"):
            raise ValueError(f"unknown mode {mode!r}")
        self.mode = mode

        self.structured_llm = llm.with_structured_output(TestResult)
        self._prompt = ChatPromptTemplate.from_messages(
            [
                ("system", _SYSTEM if mode == "content" else _CLASSIFIER_SYSTEM),
                ("human", "PROMPT TO REVIEW:\n{prompt}"),
            ]
        )

    def test(self, prompt: str) -> TestResult:
        messages = self._prompt.format_messages(prompt=prompt)
        try:
            result = with_retry(lambda: self.structured_llm.invoke(messages))
            if not isinstance(result, TestResult):
                raise ValueError("empty or malformed structured output")
            return result
        except Exception:
            # An unparsable review must not crash the tool or block forever -
            # treat it as inconclusive rather than a pass or a hard fail.
            return TestResult(
                score=0.5,
                passed=False,
                feedback="tester output could not be parsed; treating as inconclusive",
            )
