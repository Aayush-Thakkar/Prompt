"""Tunable configuration for LARC — wired for Groq.

Prices from https://groq.com/pricing (USD per 1M tokens, as of 2025).
Speeds are Groq's published throughput numbers.
"""

from dataclasses import dataclass
from dotenv import load_dotenv
load_dotenv()


@dataclass(frozen=True)
class ModelTier:
    """One rung on the cost/capability ladder."""

    name: str
    model_id: str
    price_in_per_mtok: float   # USD per 1,000,000 input tokens
    price_out_per_mtok: float  # USD per 1,000,000 output tokens
    ttft_s: float              # time-to-first-token, seconds
    tokens_per_s: float        # decode throughput
    capability: float          # 0..1

    def cost(self, in_tokens: int, out_tokens: int) -> float:
        return (
            in_tokens * self.price_in_per_mtok
            + out_tokens * self.price_out_per_mtok
        ) / 1_000_000


# Ordered cheapest first.
TIERS: list[ModelTier] = [
    ModelTier(
        name="small",
        model_id="llama-3.1-8b-instant",
        price_in_per_mtok=0.05,
        price_out_per_mtok=0.08,
        ttft_s=0.20,
        tokens_per_s=750.0,
        capability=0.50,
    ),
    ModelTier(
        name="medium",
        model_id="llama-3.3-70b-versatile",
        price_in_per_mtok=0.59,
        price_out_per_mtok=0.79,
        ttft_s=0.35,
        tokens_per_s=275.0,
        capability=0.80,
    ),
    ModelTier(
        name="large",
        model_id="llama-3.3-70b-versatile",
        price_in_per_mtok=0.59,
        price_out_per_mtok=0.79,
        ttft_s=0.35,
        tokens_per_s=275.0,
        capability=0.95,
    ),
]

REWRITER_TIER = TIERS[0]   # rewrite on the cheapest tier
BASELINE_TIER = TIERS[-1]  # baseline = large model, no routing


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

# Model calls per minute across all requests.
# Groq free tier: 30 rpm — leave 2 slots of headroom.
CALLS_PER_MINUTE: int | None = 28
