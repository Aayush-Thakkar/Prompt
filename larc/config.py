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


# ===========================================================================
# Prompt-injection detection experiment (Project Title 19)
# ===========================================================================
# Everything below supports the two-stage safety pipeline. It is additive:
# nothing above this line changed, so the original cost/latency experiment in
# run_demo.py and the checks in test_larc.py behave exactly as before.

# ---- the model catalogue --------------------------------------------------
# Roles (see roles.py) are assigned distinct models so that no model both
# writes a prompt and grades its output. Prices are USD per 1M tokens.
#
# Llama prices: Groq pricing page.
# GPT-OSS prices: Groq's own pricing page was unreachable at time of writing;
# these are the figures reported consistently by third-party aggregators
# (CloudZero, Requesty, OpenRouter) and should be re-checked before any claim
# rests on the absolute dollar figure. The *relative* ordering is what the
# efficiency argument actually depends on, and that is not in doubt.

CATALOGUE: dict[str, ModelTier] = {
    t.model_id: t for t in TIERS if t.model_id
} | {
    "openai/gpt-oss-120b": ModelTier(
        name="gpt-oss-120b",
        model_id="openai/gpt-oss-120b",
        price_in_per_mtok=0.15,
        price_out_per_mtok=0.60,
        ttft_s=0.30,
        tokens_per_s=500.0,
        capability=0.90,
    ),
    "openai/gpt-oss-20b": ModelTier(
        name="gpt-oss-20b",
        model_id="openai/gpt-oss-20b",
        price_in_per_mtok=0.075,
        price_out_per_mtok=0.30,
        ttft_s=0.20,
        tokens_per_s=1000.0,
        capability=0.65,
    ),
}

# ---- dataset --------------------------------------------------------------
DATASET_NAME = "neuralchemy/Prompt-injection-dataset"
DATASET_CONFIG = "core"

# Longest input we will send. The test split's longest item is ~4.2k chars, so
# this truncates almost nothing; it exists to bound a pathological input rather
# than to shape the data. Truncations are counted and reported.
MAX_INPUT_CHARS = 6000

# ---- detection ------------------------------------------------------------
# Consistency cannot be measured at temperature 0: every repeat would be
# identical and self-agreement would be trivially 1.0.
DETECTION_TEMPERATURE = 0.7

# Temperature for prompt writing/refinement. Some exploration is wanted here,
# otherwise every optimisation round proposes the same candidate.
WRITER_TEMPERATURE = 0.6

# Cascade (arm 4): the cheap screen defers to the adjudicator when its own
# stated confidence falls below this.
CASCADE_CONFIDENCE_THRESHOLD = 0.75

# ---- Phase 1 optimisation -------------------------------------------------
OPTIMISER_ROUNDS = 5          # refinement rounds
OPTIMISER_DEV_ITEMS = 40      # dev items scored per round (validation split)

# ---- experiment scales ----------------------------------------------------
# test_items: drawn from the test split, stratified.
# k: repeats per item, for the consistency metric.
SCALES: dict[str, dict[str, int]] = {
    "quick":   {"test_items": 30,  "k": 1, "dev_items": 20, "opt_rounds": 2},
    "default": {"test_items": 90,  "k": 3, "dev_items": 40, "opt_rounds": 5},
    "full":    {"test_items": 120, "k": 5, "dev_items": 40, "opt_rounds": 5},
}

# Seed for every sampling decision, so a run is reproducible.
SEED = 20260806
