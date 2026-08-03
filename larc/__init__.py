"""LARC - Latency-Aware Rewrite-and-Cascade.

A meta-agent that turns vague prompts into structured ones, then answers them
with the cheapest model that can do the job.

    from larc import LARC, run_baseline

    pipeline = LARC()                 # offline stub, no API key needed
    pipeline.run("tell me about python")
    print(pipeline.telemetry.total_cost)
"""

from .budget import Budget, RateLimiter
from .config import BASELINE_TIER, REWRITER_TIER, TIERS, ModelTier
from .graph import LARC, build_graph, run_baseline
from .models import PatternCache, Spec, template_signature
from .router import RoutingDecision, route
from .state import LARCState
from .stub import StubChatModel, stub_registry
from .telemetry import RequestRecord, Telemetry, amortisation_report

__all__ = [
    "LARC",
    "LARCState",
    "Budget",
    "RateLimiter",
    "ModelTier",
    "PatternCache",
    "RequestRecord",
    "RoutingDecision",
    "Spec",
    "StubChatModel",
    "TIERS",
    "BASELINE_TIER",
    "REWRITER_TIER",
    "Telemetry",
    "amortisation_report",
    "build_graph",
    "route",
    "run_baseline",
    "stub_registry",
    "template_signature",
]
