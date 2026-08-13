"""The state that flows through the LangGraph.

Every node receives this dict and returns a partial update, which LangGraph
merges. Keeping the accounting fields (cost, latency, attempts) in the state
means the telemetry is a by-product of running the graph rather than something
bolted on afterwards.
"""

from __future__ import annotations

from typing import TypedDict

from .models import Spec


class LARCState(TypedDict, total=False):
    # input
    question: str

    # step 0 - gate
    use_cache: bool
    cache_hit: bool
    skip_rewrite: bool

    # step 1 - rewrite
    spec: Spec
    rewrite_cached: bool
    rewrite_cost: float
    rewrite_latency: float

    # step 2 - route
    tier_index: int
    confidence: float
    confusion: float
    forced: bool

    # step 3 - execute and verify
    answer: str          # the BEST answer seen
    last_answer: str     # the most recent attempt, used for diagnosis
    quality: float       # quality of the best answer
    refinements: int
    attempts: list[str]
    exec_cost: float
    exec_latency: float
    out_tokens: int

    # budget accounting - see budget.py
    llm_calls: int
    rewrite_attempts: int
    stop_reason: str
