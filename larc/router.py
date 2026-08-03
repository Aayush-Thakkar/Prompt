"""Step 2 - the Router.

Given the spec produced by the rewrite step, choose the cheapest model tier that
is still likely to clear the quality floor.

This is where the large savings live. It also explains why the rewrite step
exists at all: the router can only make this decision if it knows what kind of
task this is and how hard it is, and a vague prompt does not say.

The router also reports a "confusion score" (normalised entropy). A high score
means the router could not tell which tier was right, which is a signal that the
rewriter is producing prompts that are hard to categorise.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .config import QUALITY_FLOOR, ROUTER_DELTA, TIERS, ModelTier
from .models import Spec

# Steepness of the capability-vs-difficulty curve. Higher means the router
# switches from "no" to "yes" more sharply as capability exceeds difficulty.
_SHARPNESS = 10.0


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def clears_floor_probability(tier: ModelTier, spec: Spec) -> float:
    """How likely is this tier to produce an acceptable answer for this task.

    A simple margin model: the further a tier's capability exceeds the task's
    difficulty, the more confident we are. Replace this with a classifier
    trained on your own telemetry once you have logged enough requests - the
    interface stays the same.
    """
    margin = tier.capability - spec.difficulty_score
    return _sigmoid(margin * _SHARPNESS)


@dataclass
class RoutingDecision:
    tier: ModelTier
    confidence: float
    confusion: float       # normalised entropy, 0 = certain, 1 = no idea
    forced: bool           # True when no tier cleared the bar and we fell back


def _first_adequate_distribution(probs: list[float]) -> list[float]:
    """Probability that each tier is the *first* one good enough.

    tier k is first-adequate if it succeeds and every cheaper tier failed.
    """
    weights: list[float] = []
    remaining = 1.0
    for p in probs:
        weights.append(remaining * p)
        remaining *= 1.0 - p
    # Whatever mass is left means "even the top tier may not be enough";
    # attribute it to the top tier, which is where we would end up anyway.
    if weights:
        weights[-1] += remaining
    total = sum(weights) or 1.0
    return [w / total for w in weights]


def _normalised_entropy(dist: list[float]) -> float:
    if len(dist) <= 1:
        return 0.0
    h = -sum(p * math.log2(p) for p in dist if p > 0)
    return h / math.log2(len(dist))


def route(spec: Spec, tiers: list[ModelTier] | None = None) -> RoutingDecision:
    tiers = tiers or TIERS
    probs = [clears_floor_probability(t, spec) for t in tiers]
    dist = _first_adequate_distribution(probs)
    confusion = _normalised_entropy(dist)

    required = 1.0 - ROUTER_DELTA
    for tier, p in zip(tiers, probs):
        if p >= required:
            return RoutingDecision(tier, p, confusion, forced=False)

    # Nothing cleared the bar: use the most capable tier available and say so.
    return RoutingDecision(tiers[-1], probs[-1], confusion, forced=True)


def quality_floor() -> float:
    """Exposed so the verifier and the router agree on one number."""
    return QUALITY_FLOOR
