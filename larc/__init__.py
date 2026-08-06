"""LARC - Latency-Aware Rewrite-and-Cascade & Meta-Agent Prompt Optimization.

A meta-agent system for automated prompt optimization in safety and security applications
(Project Title 19).

    from larc import LARC, RewriterLLM, TesterLLM, PromptEvaluator, UserInputSystem
"""

from .budget import Budget, RateLimiter
from .config import BASELINE_TIER, REWRITER_TIER, TIERS, ModelTier
from .graph import LARC, build_graph, run_baseline
from .models import PatternCache, Spec, template_signature
from .router import RoutingDecision, route
from .state import LARCState
from .stub import StubChatModel, stub_registry
from .telemetry import RequestRecord, Telemetry, amortisation_report
from .injection import RewriterLLM, TesterLLM, PromptEvaluator, UserInputSystem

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
    "RewriterLLM",
    "TesterLLM",
    "PromptEvaluator",
    "UserInputSystem",
]
