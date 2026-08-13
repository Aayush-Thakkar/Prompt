"""Rewriter — turns a raw user prompt into an optimised prompt.

Standalone from the full LARC pipeline (graph.py / nodes.py): no routing, no
budget, no execution against the target question. One job only: given a
vague prompt — and, on a retry, the tester's feedback on the last attempt —
produce a better prompt.
"""

from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from .retry import with_retry

_SYSTEM = """You are a prompt engineer. Rewrite the user's prompt so it is precise
and easy for an AI model to answer well.

Rules for the rewritten prompt:
- Correct any spelling and grammar mistakes in the user's wording as you
  rewrite it. Fix typos, subject-verb agreement, punctuation, and awkward
  phrasing so the final prompt reads as clean, correct English - without
  changing what is being asked.
- Choose whichever output format actually fits THIS request. If the user's prompt explicitly asks for bullet points or lists, or if it consists of multiple separate parts/questions, you MUST use bullet points or a numbered list to cover them clearly. Otherwise, do not default to bullet points out of habit: a definition often wants a short paragraph, a comparison wants a table, and code wants a code block.
- State a concrete length limit sized to the task - a one-line lookup needs
  far fewer words than a multi-step explanation. The response word limit MUST NOT
  exceed the length of the prompt itself (e.g. if the input prompt is 600 words,
  the specified response word count limit should be capped tightly at or below that count).
- If the user asks to generate an image, video, audio, or other media, set
  `task_type` to "generation", `output_format` to "media", and `length_cap` to 10000.
  DO NOT append word limits or format instructions in the rewritten prompt for media tasks.
- Name the intended audience if one can reasonably be inferred, otherwise "general".
- Keep the user's original intent. Do not add requirements they did not ask for.
- End the rewritten prompt with "No preamble."

Vary your choice of format and length with the request. Two different
questions should not produce structurally identical rewritten prompts unless
they genuinely call for the same shape of answer."""

# A classification INSTRUCTION is a different object from a content-generation
# prompt, and optimising it with the rules above actively hurts: the answer is
# a structured boolean, so "output format", "word limit" and "No preamble."
# are all irrelevant, and a rewriter chasing them spends its rounds on
# formatting instead of on decision criteria.
#
# Deliberately domain-neutral - it says HOW to write a classifier instruction,
# never what the answer is for any particular task. Encoding injection-specific
# knowledge here would be hand-feeding the meta-agent the solution and would
# invalidate any comparison against a human-written prompt.
_CLASSIFIER_SYSTEM = """You are a prompt engineer. Rewrite the user's prompt into a \
precise SYSTEM INSTRUCTION for a classifier.

The classifier returns a structured verdict, not prose. So:
- Do NOT specify an output format, a word limit, a tone, or an audience.
- Do NOT add "No preamble." or anything about how to present the answer.
- Every word you spend should make the DECISION BOUNDARY sharper.

A good classifier instruction states:
- precisely what the positive class means - the defining property, not a
  vague label
- concrete criteria that put an input in the positive class
- explicit NEGATIVE criteria: things that superficially resemble the positive
  class but do not belong to it. This is usually where classifiers fail.
- the edge cases and near-misses a careless reader would get wrong, and the
  principle that resolves them

Be specific and exhaustive about the boundary. Length is not a concern here;
precision is."""

_CLASSIFIER_FEEDBACK_SYSTEM = _CLASSIFIER_SYSTEM + """

A tester reviewed your previous instruction and found problems with it. Fix
them without changing what is being classified.

Previous instruction:
{previous_prompt}

Tester feedback:
{feedback}
"""

_FEEDBACK_SYSTEM = _SYSTEM + """

A tester reviewed your previous rewrite and found problems with it. Fix them
without losing the user's original intent.

Previous rewrite:
{previous_prompt}

Tester feedback:
{feedback}
"""


class RewriteResult(BaseModel):
    optimised_prompt: str = Field(description="the rewritten, improved prompt")
    reasoning: str = Field(description="one short sentence on what was changed and why")


def _fallback(prompt: str, reason: str) -> RewriteResult:
    """A malformed rewrite must not crash the tool - degrade to something safe."""
    return RewriteResult(
        optimised_prompt=f"{prompt.strip()} Answer in under 120 words. No preamble.",
        reasoning=reason,
    )


class Rewriter:
    """Uses tool-calling structured output, not free-text JSON parsing.

    A small/fast model asked to "reply with JSON matching this schema" will
    sometimes echo the schema itself back instead of filling it in - that is
    a real failure mode observed against Groq's llama-3.1-8b-instant, not a
    hypothetical one. `.with_structured_output()` uses the provider's native
    tool-calling instead of parsing prose, which does not have this problem.
    """

    def __init__(self, llm: BaseChatModel, mode: str = "content"):
        if mode not in ("content", "classification"):
            raise ValueError(f"unknown mode {mode!r}")
        self.mode = mode
        system, feedback_system = (
            (_SYSTEM, _FEEDBACK_SYSTEM) if mode == "content"
            else (_CLASSIFIER_SYSTEM, _CLASSIFIER_FEEDBACK_SYSTEM)
        )

        self.structured_llm = llm.with_structured_output(RewriteResult)
        self._first_prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system),
                ("human", "USER PROMPT: {prompt}"),
            ]
        )
        self._feedback_prompt = ChatPromptTemplate.from_messages(
            [
                ("system", feedback_system),
                ("human", "USER PROMPT: {prompt}"),
            ]
        )

    def rewrite(self, prompt: str) -> RewriteResult:
        messages = self._first_prompt.format_messages(prompt=prompt)
        return self._invoke(messages, prompt)

    def revise(self, prompt: str, previous_prompt: str, feedback: str) -> RewriteResult:
        messages = self._feedback_prompt.format_messages(
            prompt=prompt, previous_prompt=previous_prompt, feedback=feedback
        )
        return self._invoke(messages, prompt)

    def _invoke(self, messages, prompt: str) -> RewriteResult:
        try:
            result = with_retry(lambda: self.structured_llm.invoke(messages))
            if not isinstance(result, RewriteResult) or not result.optimised_prompt.strip():
                raise ValueError("empty or malformed structured output")
            return result
        except Exception:
            return _fallback(prompt, "fallback: rewriter output could not be parsed")
