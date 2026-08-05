"""A LangChain chat model that talks to nothing.

This exists so the whole graph runs end to end with no API key and no provider,
while you develop the pipeline. It is a real `BaseChatModel`, so swapping it for
`ChatAnthropic`, `ChatOpenAI` or anything else is a one-line change.

It simulates the two behaviours the design depends on:

  1. Answer length follows the cap stated in the prompt. Uncapped prompts
     produce long answers.
  2. Latency is dominated by the answer, not the question:
         latency = ttft + output_tokens / tokens_per_second

WARNING: numbers produced against this stub are SIMULATED, not measured. They
show that the harness works. They are not evidence about real models and must
never be reported as experimental results.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from .config import UNCAPPED_ANSWER_TOKENS


def count_tokens(text: str) -> int:
    """Approximate token count.

    Deliberately crude and dependency-free. Once a real provider is wired, use
    the exact counts the API returns instead - cost accuracy depends on it.
    """
    return max(1, int(len(text.split()) * 1.3))


_CAP_PATTERNS = [
    re.compile(r"under (\d+) words", re.I),
    re.compile(r"at most (\d+) words", re.I),
    re.compile(r"maximum (?:of )?(\d+) words", re.I),
    re.compile(r"(\d+) words or fewer", re.I),
    re.compile(r"in (\d+) words", re.I),
]
_BULLET_PATTERN = re.compile(r"(\d+)\s+bullet", re.I)

_HARD_WORDS = ("prove", "derive", "design", "architect", "optimi")


def _looks_hard(text: str) -> bool:
    """Whether a request is beyond a small model, judged from its wording."""
    return any(w in text.lower() for w in _HARD_WORDS)


def declared_length_cap(prompt: str) -> int | None:
    """Read an answer-length cap out of the prompt text, if one is stated.

    This is the mechanism the design rests on: a prompt that states a cap
    produces a short answer, and answer length is what costs time and money.
    """
    for pat in _CAP_PATTERNS:
        m = pat.search(prompt)
        if m:
            return int(m.group(1))
    m = _BULLET_PATTERN.search(prompt)
    if m:
        return int(m.group(1)) * 20
    if re.search(r"\b(one|single) sentence\b", prompt, re.I):
        return 25
    return None


class StubChatModel(BaseChatModel):
    """Offline simulator shaped like a LangChain chat model."""

    tier_name: str = "small"
    ttft_s: float = 0.25
    tokens_per_s: float = 180.0
    capability: float = 0.45

    @property
    def _llm_type(self) -> str:
        return "larc-stub"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: Optional[list[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        prompt = "\n".join(str(m.content) for m in messages)
        in_tokens = count_tokens(prompt)

        cap = declared_length_cap(prompt)
        out_tokens = (
            UNCAPPED_ANSWER_TOKENS if cap is None else max(8, int(cap * 1.3))
        )

        text = self._fabricate(prompt, out_tokens)
        latency = self.ttft_s + out_tokens / self.tokens_per_s

        message = AIMessage(
            content=text,
            usage_metadata={
                "input_tokens": in_tokens,
                "output_tokens": out_tokens,
                "total_tokens": in_tokens + out_tokens,
            },
            response_metadata={"simulated_latency_s": latency},
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

    # -- fabrication -------------------------------------------------------

    def _fabricate(self, prompt: str, out_tokens: int) -> str:
        if "REFINE TASK" in prompt:
            return self._fake_refined_json(prompt)
        if "REWRITE TASK" in prompt:
            return self._fake_spec_json(prompt)

        if self.capability <= 0.5 and _looks_hard(prompt):
            # A weak model on a hard task produces something the verifier
            # rejects, which is what makes the cascade escalate. In the demo
            # the router usually avoids this case on its own; the cascade is
            # the safety net for when it misjudges.
            return "I cannot answer this reliably."

        bullets = _BULLET_PATTERN.search(prompt)
        if bullets:
            k = int(bullets.group(1))
            each = max(3, out_tokens // max(1, k) // 2)
            return "\n".join(
                f"- point {i + 1}: " + " ".join(["detail"] * each)
                for i in range(k)
            )
        return " ".join(["answer"] * max(4, int(out_tokens / 1.3)))

    @staticmethod
    def _fake_refined_json(prompt: str) -> str:
        """Simulate a corrected spec: stricter format, tighter cap.

        A refinement that does not actually constrain anything more tightly
        would just re-fail, so the stub always tightens.
        """
        failed = prompt.split("The prompt that failed:")[-1]
        subject = failed.split("Answer")[0].split("STRICT")[0].strip()[:120]
        return (
            "{"
            '"task_type": "explanation", '
            '"difficulty": "easy", '
            '"audience": "beginner", '
            '"output_format": "3 bullet points", '
            '"length_cap": 40, '
            f'"prompt": "{subject} STRICT: reply as exactly 3 bullet points, '
            'at most 40 words total, nothing else. No preamble."'
            "}"
        )

    @staticmethod
    def _fake_spec_json(prompt: str) -> str:
        q = prompt.split("USER REQUEST:")[-1].strip().lower()
        hard = _looks_hard(q)
        code = any(
            w in q for w in ("code", "function", "script", "bug", "python", "sql")
        )
        return (
            "{"
            f'"task_type": "{"code" if code else "explanation"}", '
            f'"difficulty": "{"hard" if hard else "easy"}", '
            '"audience": "beginner", '
            '"output_format": "3 bullet points", '
            '"length_cap": 60, '
            f'"prompt": "{q} Answer in 3 bullet points, under 60 words. No preamble."'
            "}"
        )


def stub_registry() -> dict[str, StubChatModel]:
    """One stub per configured tier, matching each tier's declared speed."""
    from .config import TIERS

    return {
        t.name: StubChatModel(
            tier_name=t.name,
            ttft_s=t.ttft_s,
            tokens_per_s=t.tokens_per_s,
            capability=t.capability,
        )
        for t in TIERS
    }
