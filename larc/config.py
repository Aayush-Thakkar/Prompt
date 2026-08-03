"""Tunable configuration for LARC.

Everything you are expected to edit lives in this file: the model tiers, their
prices, their measured speeds, and the quality bar the pipeline must clear.

The prices and speeds below are PLACEHOLDERS. Fill them in from your provider's
pricing page and from your own measurements, or the cost and latency numbers the
pipeline reports will be meaningless.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelTier:
    """One rung on the cost/capability ladder."""

    name: str
    model_id: str            # provider-specific identifier; you fill this in
    price_in_per_mtok: float  # currency per 1,000,000 input tokens
    price_out_per_mtok: float  # currency per 1,000,000 output tokens
    ttft_s: float            # measured time-to-first-token, seconds
    tokens_per_s: float      # measured decode throughput
    capability: float        # 0..1 - how hard a task this tier handles reliably

    def cost(self, in_tokens: int, out_tokens: int) -> float:
        return (
            in_tokens * self.price_in_per_mtok
            + out_tokens * self.price_out_per_mtok
        ) / 1_000_000


# Ordered cheapest first. The router walks this list and stops at the first
# tier that clears the quality floor, so the ordering matters.
TIERS: list[ModelTier] = [
    ModelTier(
        name="small",
        model_id="",          # <-- fill in
        price_in_per_mtok=0.25,   # <-- fill in
        price_out_per_mtok=1.25,  # <-- fill in
        ttft_s=0.25,
        tokens_per_s=180.0,
        capability=0.45,
    ),
    ModelTier(
        name="medium",
        model_id="",
        price_in_per_mtok=3.00,
        price_out_per_mtok=15.00,
        ttft_s=0.45,
        tokens_per_s=90.0,
        capability=0.75,
    ),
    ModelTier(
        name="large",
        model_id="",
        price_in_per_mtok=15.00,
        price_out_per_mtok=75.00,
        ttft_s=0.80,
        tokens_per_s=45.0,
        capability=0.95,
    ),
]

# The tier used for the rewrite/refine step. Rewriting is a small,
# well-defined job (read the question, emit a structured spec), so it should
# stay cheap - if you rewrite on an expensive model the meta-agent will never
# pay for itself (see the amortisation check in telemetry.py).
#
# Defaults to reusing TIERS[0] (the cheapest execution tier). To use a
# DIFFERENT dedicated model just for rewriting/refining - e.g. one that is
# especially good at structured JSON output but not part of your answer
# ladder - replace this with its own ModelTier instead of pointing at TIERS[0]:
#
#   REWRITER_TIER = ModelTier(
#       name="rewriter",
#       model_id="<your rewriter model>",
#       price_in_per_mtok=..., price_out_per_mtok=...,
#       ttft_s=..., tokens_per_s=..., capability=0.5,
#   )
#
# If you do this, also add "rewriter" to the `models` dict you pass to
# LARC(), the same way "small"/"medium"/"large" are added - see nodes.py,
# which looks the rewriter up by `rewriter_tier.name`.
REWRITER_TIER = TIERS[0]

# The tier the baseline uses, i.e. what happens with no LARC at all.
BASELINE_TIER = TIERS[-1]


# ---- thresholds -----------------------------------------------------------

# Minimum acceptable answer quality, 0..1. The router will not choose a tier
# it does not believe can clear this.
QUALITY_FLOOR = 0.70

# Router risk tolerance. The router needs confidence >= 1 - delta before it
# will commit to a cheap tier. Lower delta = more cautious = more expensive.
ROUTER_DELTA = 0.20

# A produced answer scoring below this on verification triggers escalation.
VERIFY_THRESHOLD = 0.70

# Similarity above which two questions count as "the same question" for the
# answer cache. 1.0 means exact match only.
SEMANTIC_CACHE_THRESHOLD = 0.88

# A prompt scoring at or above this on the structure heuristic is already good
# enough that rewriting it would be wasted money.
WELL_STRUCTURED_THRESHOLD = 0.70

# Default answer length assumed when a prompt sets no cap at all. This is what
# makes vague prompts expensive.
UNCAPPED_ANSWER_TOKENS = 600


# ---- limits ---------------------------------------------------------------
# See budget.py. These bound one request; the rate limiter bounds the system.

# Model calls per minute across all requests. None disables the limiter.
CALLS_PER_MINUTE: int | None = None
