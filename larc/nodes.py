"""The graph nodes.

Each function here is one step of LARC. They are bound as methods so they can
share the caches and the per-tier model registry without globals.

Node contract: receive the state, return a partial update. LangGraph merges it.
"""

from __future__ import annotations

import re
import time
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate

from .budget import Budget, RateLimiter, exceeded
from .config import CALLS_PER_MINUTE, TIERS, VERIFY_THRESHOLD, ModelTier
from .gate import SemanticCache, is_well_structured
from .models import PatternCache, Spec, fallback_spec
from .router import route as choose_tier
from .state import LARCState

# The stub keys off "REWRITE TASK" and "USER REQUEST:", so keep those markers
# if you edit this prompt.
REWRITE_SYSTEM = """REWRITE TASK.

You convert vague user requests into precise, structured prompts.

Rules for the rewritten prompt you produce:
- It MUST state the output format and the word limit inside the prompt itself.
- The specified output word limit MUST NOT exceed the word count of the input prompt itself.
- If the user asks to generate an image, video, audio, or other media, set `task_type` to "generation", `output_format` to "media", and `length_cap` to 10000. DO NOT append word limits or format instructions in the rewritten prompt for media tasks.
- It MUST end with "No preamble." so the model does not waste words on an
  introduction.
- Choose the smallest length_cap that genuinely answers the request.

Judge difficulty strictly according to task complexity:
- "easy": simple lookups, definitions, basic concepts, short summaries, straightforward Q&A, and any routine request under 30 words. (Always choose "easy" for basic definitions or simple questions so the cheap small model tier is selected).
- "medium": multi-step explanations, comparison tables, code refactoring, moderate technical analysis, and structured essays.
- "hard": complex system architecture, deep mathematical/algorithmic proofs, multi-file code generation, advanced reasoning, and security analysis."""

REFINE_SYSTEM = """REFINE TASK.

A previous prompt produced an answer that failed its quality check. Fix the
prompt so the next attempt succeeds.

Diagnosis of what went wrong: {problem}

The prompt that failed:
{failed_prompt}

Produce a corrected specification. Be more explicit about whatever was
violated - if the answer was too long, state a smaller word limit; if the
format was wrong, spell the format out literally. Do not change what the user
was asking for."""

_REFUSAL = re.compile(r"\b(i cannot|i can't|i'm unable|as an ai|i do not have)\b", re.I)
_BULLET_LINE = re.compile(r"^\s*[-*•]|\s*\d+[.)]\s", re.M)


def verify(answer: str, spec: Spec) -> float:
    """Score an answer from 0 to 1 without calling another model.

    Four checks, equally weighted. Cheap on purpose: a verifier that costs a
    model call would eat the savings the cascade is meant to produce. If you
    need a stronger signal, add an LLM judge but run it on a sample of traffic,
    not on every request.
    """
    text = answer.strip()
    words = len(text.split())

    # Hard gates. An empty answer or a refusal is not a slightly worse answer,
    # it is a failed one - averaging these in would let a refusal score 0.75
    # and sail past the threshold.
    if words < 3 or _REFUSAL.search(text):
        return 0.0

    # Soft checks: the answer exists and is usable, but may be malformed.
    soft = [
        words <= spec.length_cap * 1.4,          # respected the cap
        bool(_BULLET_LINE.search(text))          # matched the format
        if "bullet" in spec.output_format.lower()
        else True,
    ]
    return sum(soft) / len(soft)


def diagnose(answer: str, spec: Spec) -> str:
    """Why an answer failed, which decides whether to refine or to escalate.

    The distinction matters economically:

      a prompt problem      -> refine the prompt, retry on the SAME cheap tier
      a capability problem  -> no prompt will fix it, climb to a bigger model

    Escalating on a format violation wastes money; refining at a model that
    simply cannot do the task wastes calls.
    """
    text = answer.strip()
    words = len(text.split())

    if words < 3 or _REFUSAL.search(text):
        return "capability"          # the model could not do it at all
    if words > spec.length_cap * 1.4:
        return "too_long"            # it ignored the limit - prompt problem
    if "bullet" in spec.output_format.lower() and not _BULLET_LINE.search(text):
        return "format"              # it ignored the structure - prompt problem
    return "ok"


PROMPT_PROBLEMS = {"too_long", "format"}

_PROBLEM_TEXT = {
    "too_long": "the answer ignored the word limit and ran far too long",
    "format": "the answer did not use the required structure",
}


def tighten(spec: Spec) -> Spec:
    """Deterministically make a spec stricter.

    Used when the refining model cannot be parsed. It guarantees the retry
    prompt actually differs from the one that just failed - a refinement loop
    that can re-issue an identical prompt is an infinite loop with extra steps.
    """
    cap = max(10, spec.length_cap // 2)
    fmt = spec.output_format
    if fmt.lower() == "media":
        return spec
    return Spec(
        task_type=spec.task_type,
        difficulty=spec.difficulty,
        audience=spec.audience,
        output_format=fmt,
        length_cap=cap,
        prompt=(
            f"{spec.prompt.rstrip('.')} "
            f"STRICT: reply as {fmt}, at most {cap} words, nothing else. "
            f"No preamble."
        ),
    )


def _invoke(
    llm: BaseChatModel,
    messages: Any,
    rate_limiter: RateLimiter | None = None,
) -> tuple[AIMessage, int, int, float]:
    """Call a chat model and pull out tokens and latency.

    Token counts come from `usage_metadata`, which LangChain populates from the
    provider's own accounting - never estimate them when a real API is in play.
    """
    if rate_limiter is not None:
        rate_limiter.acquire()

    started = time.perf_counter()
    message = llm.invoke(messages)
    elapsed = time.perf_counter() - started

    usage = getattr(message, "usage_metadata", None) or {}
    in_tokens = int(usage.get("input_tokens", 0))
    out_tokens = int(usage.get("output_tokens", 0))

    # The offline stub reports the latency it is simulating; a real provider
    # does not, so fall back to the measured wall clock.
    simulated = (getattr(message, "response_metadata", None) or {}).get(
        "simulated_latency_s"
    )
    latency = float(simulated) if simulated is not None else elapsed
    return message, in_tokens, out_tokens, latency


class LARCNodes:
    def __init__(
        self,
        models: dict[str, BaseChatModel],
        rewriter_tier: ModelTier,
        tiers: list[ModelTier] | None = None,
        budget: Budget | None = None,
        rate_limiter: RateLimiter | None = None,
        answer_cache: SemanticCache | Any = None,
    ):
        self.models = models
        self.rewriter_tier = rewriter_tier
        self.tiers = tiers or TIERS
        self.budget = budget or Budget()
        self.rate_limiter = rate_limiter or RateLimiter(CALLS_PER_MINUTE)
        # Default is the dependency-free Jaccard cache. Pass a
        # `ChromaSemanticCache` (see chroma_cache.py) for embedding-based
        # matching; both expose the same get/put/hit_rate contract.
        self.answer_cache = answer_cache or SemanticCache()
        self.pattern_cache = PatternCache()
        self._parser = PydanticOutputParser(pydantic_object=Spec)
        self._prompt = ChatPromptTemplate.from_messages(
            [
                ("system", REWRITE_SYSTEM + "\n\n{format_instructions}"),
                ("human", "USER REQUEST: {question}"),
            ]
        ).partial(format_instructions=self._parser.get_format_instructions())
        self._refine_prompt = ChatPromptTemplate.from_messages(
            [("system", REFINE_SYSTEM + "\n\n{format_instructions}")]
        ).partial(format_instructions=self._parser.get_format_instructions())

    # -- step 0 ------------------------------------------------------------

    def gate(self, state: LARCState) -> LARCState:
        """Two free checks: have we answered this, and is it already good?"""
        question = state["question"]

        if state.get("use_cache", True):
            cached = self.answer_cache.get(question)
            if cached is not None:
                return {"cache_hit": True, "answer": cached, "quality": 1.0}

        return {
            "cache_hit": False,
            "skip_rewrite": is_well_structured(question),
        }

    def after_gate(self, state: LARCState) -> str:
        if state.get("cache_hit"):
            return "hit"
        return "skip" if state.get("skip_rewrite") else "rewrite"

    # -- step 1 ------------------------------------------------------------

    def rewrite(self, state: LARCState) -> LARCState:
        """Vague question -> spec + structured prompt, reusing shapes.

        Bounded by `budget.max_rewrite_attempts`. Rewriting is optional work,
        so if the budget is gone we fall back to a derived spec rather than
        spending a call - the request still gets answered.
        """
        question = state["question"]

        reused = self.pattern_cache.get(question)
        if reused is not None:
            return {
                "spec": reused,
                "rewrite_cached": True,
                "rewrite_cost": 0.0,
                "rewrite_latency": 0.0,
            }

        attempts = state.get("rewrite_attempts", 0)
        if attempts >= self.budget.max_rewrite_attempts:
            return self.passthrough(state) | {
                "stop_reason": f"rewrite limit reached "
                               f"({self.budget.max_rewrite_attempts})"
            }

        limit_hit = exceeded(state, self.budget)
        if limit_hit:
            return self.passthrough(state) | {"stop_reason": limit_hit}

        llm = self.models[self.rewriter_tier.name]
        messages = self._prompt.format_messages(question=question)
        message, in_tok, out_tok, latency = _invoke(
            llm, messages, self.rate_limiter
        )

        try:
            spec = self._parser.parse(str(message.content))
        except Exception:
            # A malformed rewrite must not take the request down.
            spec = fallback_spec(question)

        self.pattern_cache.put(question, spec)
        return {
            "spec": spec,
            "rewrite_cached": False,
            "rewrite_cost": self.rewriter_tier.cost(in_tok, out_tok),
            "rewrite_latency": latency,
            "rewrite_attempts": attempts + 1,
            "llm_calls": state.get("llm_calls", 0) + 1,
        }

    def passthrough(self, state: LARCState) -> LARCState:
        """Used when the gate decided the prompt was already well written.

        We still need a spec for routing, so derive one without a model call.
        """
        question = state["question"]
        return {
            "spec": fallback_spec(question),
            "rewrite_cached": True,
            "rewrite_cost": 0.0,
            "rewrite_latency": 0.0,
        }

    # -- step 2 ------------------------------------------------------------

    def route(self, state: LARCState) -> LARCState:
        decision = choose_tier(state["spec"], self.tiers)
        return {
            "tier_index": self.tiers.index(decision.tier),
            "confidence": decision.confidence,
            "confusion": decision.confusion,
            "forced": decision.forced,
            "attempts": [],
            "exec_cost": 0.0,
            "exec_latency": 0.0,
        }

    # -- step 3 ------------------------------------------------------------

    def execute(self, state: LARCState) -> LARCState:
        """One attempt at the current tier. Costs accumulate across attempts.

        A failed cheap attempt is not free; counting only the successful call
        would flatter the results.

        This node never refuses to run. Budgets gate *escalation*, not the
        first attempt - a limiter that can return no answer at all turns a
        cost problem into an availability problem.
        """
        spec: Spec = state["spec"]
        tier = self.tiers[state["tier_index"]]
        llm = self.models[tier.name]

        message, in_tok, out_tok, latency = _invoke(
            llm, spec.prompt, self.rate_limiter
        )
        answer = str(message.content)
        quality = verify(answer, spec)

        # Keep the best answer seen, not merely the last one. If the budget
        # stops us mid-cascade we still return the best thing we paid for.
        best = state.get("quality", -1.0)
        keep = quality >= best

        return {
            "answer": answer if keep else state.get("answer", answer),
            "quality": max(quality, best) if best >= 0 else quality,
            # The latest attempt is kept separately: `answer` holds the best
            # one, but diagnosis has to look at the one that just failed.
            "last_answer": answer,
            "attempts": state.get("attempts", []) + [tier.name],
            "exec_cost": state.get("exec_cost", 0.0) + tier.cost(in_tok, out_tok),
            "exec_latency": state.get("exec_latency", 0.0) + latency,
            "out_tokens": state.get("out_tokens", 0) + out_tok,
            "llm_calls": state.get("llm_calls", 0) + 1,
        }

    def after_execute(self, state: LARCState) -> str:
        """Decide what to do about a failed answer.

        Order matters. Refining is cheaper than escalating, so a fixable prompt
        is fixed before reaching for a bigger model. Both are bounded, and when
        either budget runs out we fall through to the other rather than giving
        up outright.

        This is a conditional-edge function, so it MUST stay pure: LangGraph
        merges what nodes return, not what routers mutate. Anything written to
        `state` here would be silently discarded. The reason for stopping is
        therefore recorded by `finalize`, which is a real node.
        """
        if state.get("quality", 0.0) >= VERIFY_THRESHOLD:
            return "done"

        problem = diagnose(state.get("last_answer", ""), state["spec"])
        limit_hit = exceeded(state, self.budget)

        # 1. A prompt problem: refine and retry on the same cheap tier.
        if (
            problem in PROMPT_PROBLEMS
            and not limit_hit
            and state.get("rewrite_attempts", 0) < self.budget.max_rewrite_attempts
        ):
            return "refine"

        # 2. A capability problem, or refining is exhausted: climb a tier.
        if state["tier_index"] >= len(self.tiers) - 1:
            return "done"
        if limit_hit:
            return "done"

        # Count DISTINCT tiers: a refinement retries the same tier, and must
        # not eat the escalation budget.
        escalations = max(0, len(set(state.get("attempts", []))) - 1)
        if escalations >= self.budget.max_escalations:
            return "done"

        return "escalate"

    def stop_reason(self, state: LARCState) -> str:
        """Why the request stopped short, or "" if it simply succeeded.

        Derived rather than accumulated, because the decision is made in a
        conditional edge where state changes do not survive.
        """
        if state.get("quality", 0.0) >= VERIFY_THRESHOLD:
            return ""

        problem = diagnose(state.get("last_answer", ""), state.get("spec"))
        if (
            problem in PROMPT_PROBLEMS
            and state.get("rewrite_attempts", 0) >= self.budget.max_rewrite_attempts
        ):
            return f"rewrite limit reached ({self.budget.max_rewrite_attempts})"

        limit_hit = exceeded(state, self.budget)
        if limit_hit:
            return limit_hit

        if state.get("tier_index", 0) >= len(self.tiers) - 1:
            return "no more capable tier available"

        escalations = max(0, len(set(state.get("attempts", []))) - 1)
        if escalations >= self.budget.max_escalations:
            return f"escalation limit reached ({self.budget.max_escalations})"

        return ""

    def refine(self, state: LARCState) -> LARCState:
        """Rewrite the prompt in light of how it just failed.

        Counts against the SAME `max_rewrite_attempts` budget as the initial
        rewrite, so `max_rewrite_attempts=1` means "rewrite once, never refine"
        and there is exactly one knob controlling total prompt optimisation.
        """
        spec: Spec = state["spec"]
        problem = diagnose(state.get("last_answer", ""), spec)
        attempts = state.get("rewrite_attempts", 0)

        llm = self.models[self.rewriter_tier.name]
        messages = self._refine_prompt.format_messages(
            problem=_PROBLEM_TEXT.get(problem, problem),
            failed_prompt=spec.prompt,
        )
        message, in_tok, out_tok, latency = _invoke(
            llm, messages, self.rate_limiter
        )

        try:
            refined = self._parser.parse(str(message.content))
        except Exception:
            refined = tighten(spec)

        # Guarantee forward progress. An identical prompt would loop until the
        # budget ran out, burning calls for nothing.
        if refined.prompt.strip() == spec.prompt.strip():
            refined = tighten(spec)

        return {
            "spec": refined,
            "refinements": state.get("refinements", 0) + 1,
            "rewrite_attempts": attempts + 1,
            "llm_calls": state.get("llm_calls", 0) + 1,
            "rewrite_cost": state.get("rewrite_cost", 0.0)
            + self.rewriter_tier.cost(in_tok, out_tok),
            "rewrite_latency": state.get("rewrite_latency", 0.0) + latency,
        }

    def escalate(self, state: LARCState) -> LARCState:
        return {"tier_index": state["tier_index"] + 1}

    # -- finish ------------------------------------------------------------

    def finalize(self, state: LARCState) -> LARCState:
        self.answer_cache.put(state["question"], state.get("answer", ""))
        # An earlier node may already have recorded why it gave up (the
        # rewrite budget, for instance); do not overwrite that.
        existing = state.get("stop_reason", "")
        return {"stop_reason": existing or self.stop_reason(state)}
