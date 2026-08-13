r"""The LangGraph wiring.

          START
            |
          gate ---------------- hit ----------------> END
            |  \
      rewrite   passthrough        (prompt was already well written)
            \      /
             route
               |
            execute <----------------+
               |                     |
          [what went wrong?]         |
            /     |      \           |
          done  refine  escalate ----+
            |     |                  |
            |     +------------------+   (same tier, better prompt)
        finalize
            |
           END

Two different loops, deliberately kept apart:

  refine   - the prompt was at fault (wrong format, ignored the word limit).
             Fix the prompt, retry on the SAME cheap tier. Bounded by
             `budget.max_rewrite_attempts`.

  escalate - the model was at fault (refused, produced nothing). No prompt
             will fix that, so climb to a more capable tier. Bounded by
             `budget.max_escalations`.

Refining is tried first because it is the cheaper of the two.
"""

from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.graph import END, START, StateGraph

from .budget import Budget, RateLimiter
from .config import BASELINE_TIER, REWRITER_TIER, TIERS, ModelTier
from .models import Spec
from .nodes import LARCNodes, _invoke, verify
from .state import LARCState
from .stub import stub_registry
from .telemetry import RequestRecord, Telemetry


def build_graph(nodes: LARCNodes):
    builder = StateGraph(LARCState)

    builder.add_node("gate", nodes.gate)
    builder.add_node("rewrite", nodes.rewrite)
    builder.add_node("passthrough", nodes.passthrough)
    builder.add_node("route", nodes.route)
    builder.add_node("execute", nodes.execute)
    builder.add_node("refine", nodes.refine)
    builder.add_node("escalate", nodes.escalate)
    builder.add_node("finalize", nodes.finalize)

    builder.add_edge(START, "gate")
    builder.add_conditional_edges(
        "gate",
        nodes.after_gate,
        {"hit": END, "skip": "passthrough", "rewrite": "rewrite"},
    )
    builder.add_edge("rewrite", "route")
    builder.add_edge("passthrough", "route")
    builder.add_edge("route", "execute")
    builder.add_conditional_edges(
        "execute",
        nodes.after_execute,
        {"done": "finalize", "refine": "refine", "escalate": "escalate"},
    )
    builder.add_edge("refine", "execute")     # retry at the SAME tier
    builder.add_edge("escalate", "execute")   # retry at a bigger tier
    builder.add_edge("finalize", END)

    return builder.compile()


class LARC:
    """The assembled pipeline.

    Pass a dict of {tier_name: chat_model} to use real providers. Omit it and
    the offline stub is used, which lets the whole graph run with no API key.
    """

    def __init__(
        self,
        models: dict[str, BaseChatModel] | None = None,
        tiers: list[ModelTier] | None = None,
        rewriter_tier: ModelTier | None = None,
        budget: Budget | None = None,
        rate_limiter: RateLimiter | None = None,
        answer_cache: Any = None,
    ):
        self.tiers = tiers or TIERS
        self.models = models or stub_registry()
        self.budget = budget or Budget()
        self.nodes = LARCNodes(
            self.models,
            rewriter_tier or REWRITER_TIER,
            self.tiers,
            budget=self.budget,
            rate_limiter=rate_limiter,
            answer_cache=answer_cache,
        )
        self.graph = build_graph(self.nodes)
        self.telemetry = Telemetry()

        # Backstop against a cycle the budget checks somehow fail to catch.
        # Longest legitimate path interleaves both loops:
        #   gate -> rewrite -> route
        #        -> (execute -> refine)*r -> (execute -> escalate)*e
        #        -> execute -> finalize
        # so allow that plus headroom. Relying on LangGraph's default of 25
        # would be an accident rather than a policy.
        self.recursion_limit = (
            2 * (self.budget.max_escalations + self.budget.max_rewrite_attempts + 1)
            + 8
        )

    def run(self, question: str, use_cache: bool = True) -> LARCState:
        final: LARCState = self.graph.invoke(
            {"question": question, "use_cache": use_cache},
            config={"recursion_limit": self.recursion_limit},
        )
        self._record(question, final)
        return final

    def run_all(self, questions: list[str], use_cache: bool = True) -> list[LARCState]:
        return [self.run(q, use_cache=use_cache) for q in questions]

    def _record(self, question: str, s: LARCState) -> None:
        attempts = s.get("attempts", [])
        self.telemetry.add(
            RequestRecord(
                question=question,
                answered_from_cache=bool(s.get("cache_hit")),
                rewrote=not s.get("rewrite_cached", True),
                rewrite_cost=s.get("rewrite_cost", 0.0),
                rewrite_latency=s.get("rewrite_latency", 0.0),
                exec_cost=s.get("exec_cost", 0.0),
                exec_latency=s.get("exec_latency", 0.0),
                tier_used=attempts[-1] if attempts else "cache",
                attempts=attempts,
                escalations=max(0, len(set(attempts)) - 1),
                refinements=s.get("refinements", 0),
                quality=s.get("quality", 0.0),
                confusion=s.get("confusion", 0.0),
                answer=s.get("answer", ""),
                llm_calls=s.get("llm_calls", 0),
                out_tokens=s.get("out_tokens", 0),
                stop_reason=s.get("stop_reason", ""),
            )
        )


# ---------------------------------------------------------------------------
# The thing we have to beat
# ---------------------------------------------------------------------------

def run_baseline(
    questions: list[str],
    models: dict[str, BaseChatModel] | None = None,
    tier: ModelTier | None = None,
) -> Telemetry:
    """No rewriting, no routing, no caching: raw prompt straight to a big model.

    This is the honest comparison. If LARC cannot beat this on end-to-end cost
    and latency at equal quality, LARC is not worth running.
    """
    models = models or stub_registry()
    tier = tier or BASELINE_TIER
    llm = models[tier.name]

    # A permissive spec so the same verifier can score baseline answers.
    # The cap is deliberately huge: we are not penalising the baseline for
    # being long here, only checking the answer is real.
    neutral = Spec(
        task_type="explanation",
        difficulty="medium",
        audience="general",
        output_format="prose",
        length_cap=10_000,
        prompt="",
    )

    tel = Telemetry()
    for q in questions:
        message, in_tok, out_tok, latency = _invoke(llm, q)
        answer = str(message.content)
        tel.add(
            RequestRecord(
                question=q,
                answered_from_cache=False,
                rewrote=False,
                rewrite_cost=0.0,
                rewrite_latency=0.0,
                exec_cost=tier.cost(in_tok, out_tok),
                exec_latency=latency,
                tier_used=tier.name,
                attempts=[tier.name],
                escalations=0,
                quality=verify(answer, neutral),
                confusion=0.0,
                answer=answer,
            )
        )
    return tel
