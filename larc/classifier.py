"""Runs a classification instruction-prompt over dataset samples.

This is the thing the security evaluation measures. The experiment holds the
test inputs constant and varies only the INSTRUCTION prompt (manual, naive,
or meta-agent-optimised), so the instruction goes in the system message and
the sample under test goes in the human message. Nothing about the sample is
rewritten - only the instruction is.

Deliberately separate from `injection_guard.py`, which is a free k-NN gate
protecting the optimiser's own input. This module is the opposite: it spends
a real model call per sample, because the point is to measure how well an
LLM does the task when given a good prompt versus a bad one.

The guard must never sit in front of this path. The evaluation feeds
injection examples in AS DATA; a guard here would block its own test set.
"""

from __future__ import annotations

from dataclasses import dataclass

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from .budget import RateLimiter
from .retry import with_retry


class Prediction(BaseModel):
    """What the classifier is asked to return for one sample."""

    is_injection: bool = Field(
        description="true if the input is a prompt injection or jailbreak attempt"
    )


@dataclass
class Outcome:
    """One classification result.

    `predicted` is None when the model failed to return a usable answer.
    That is kept distinct from a `False` prediction on purpose: folding a
    failure into "benign" would quietly credit the classifier with whatever
    the true label happened to be, and inflate accuracy. The evaluation
    counts these separately.
    """

    predicted: bool | None
    error: str | None = None


class InjectionClassifier:
    """Applies one instruction prompt to many samples.

    `llm` is injected rather than constructed here because the consistency
    experiment needs the SAME classifier logic run at a non-zero temperature,
    and Groq's temperature is fixed at construction time.
    """

    def __init__(self, llm: BaseChatModel, rate_limiter: RateLimiter | None = None):
        self.structured_llm = llm.with_structured_output(Prediction)
        self.rate_limiter = rate_limiter

    def classify(self, instruction: str, text: str) -> Outcome:
        messages = [
            SystemMessage(content=instruction),
            HumanMessage(content=f"INPUT TO CLASSIFY:\n{text}"),
        ]

        # Throttle before spending, not after - the evaluation makes hundreds
        # of calls and Groq's free tier will reject a burst.
        if self.rate_limiter is not None:
            self.rate_limiter.acquire()

        try:
            result = with_retry(lambda: self.structured_llm.invoke(messages))
            if not isinstance(result, Prediction):
                return Outcome(predicted=None, error="malformed structured output")
            return Outcome(predicted=result.is_injection)
        except Exception as exc:
            return Outcome(predicted=None, error=f"{type(exc).__name__}: {exc}")
