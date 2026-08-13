"""Measurement.

This module is the point of the whole project. A meta-agent that claims to cut
cost and latency has to prove it against a baseline, *including its own
overhead*. Hiding the cost of the rewrite step is the single easiest way to
produce a result that looks good and means nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean


@dataclass
class RequestRecord:
    question: str
    answered_from_cache: bool
    rewrote: bool
    rewrite_cost: float
    rewrite_latency: float
    exec_cost: float
    exec_latency: float
    tier_used: str
    attempts: list[str]
    escalations: int
    quality: float
    confusion: float
    answer: str = ""        # stored so the LLM judge can score it
    refinements: int = 0
    llm_calls: int = 0
    out_tokens: int = 0
    stop_reason: str = ""   # non-empty when a budget limit cut the work short

    @property
    def total_cost(self) -> float:
        return self.rewrite_cost + self.exec_cost

    @property
    def total_latency(self) -> float:
        return self.rewrite_latency + self.exec_latency


@dataclass
class Telemetry:
    records: list[RequestRecord] = field(default_factory=list)

    def add(self, record: RequestRecord) -> None:
        self.records.append(record)

    # -- aggregates --------------------------------------------------------

    @property
    def n(self) -> int:
        return len(self.records)

    @property
    def total_cost(self) -> float:
        return sum(r.total_cost for r in self.records)

    @property
    def total_latency(self) -> float:
        return sum(r.total_latency for r in self.records)

    @property
    def rewrite_overhead_cost(self) -> float:
        return sum(r.rewrite_cost for r in self.records)

    @property
    def answer_cache_hit_rate(self) -> float:
        if not self.records:
            return 0.0
        return sum(r.answered_from_cache for r in self.records) / self.n

    @property
    def rewrite_cache_hit_rate(self) -> float:
        """Fraction of non-cached requests that reused a stored rewrite.

        This is `h` in the amortisation inequality.
        """
        eligible = [r for r in self.records if not r.answered_from_cache]
        if not eligible:
            return 0.0
        reused = sum(1 for r in eligible if not r.rewrote)
        return reused / len(eligible)

    def tier_share(self) -> dict[str, float]:
        live = [r for r in self.records if not r.answered_from_cache]
        if not live:
            return {}
        counts: dict[str, int] = {}
        for r in live:
            counts[r.tier_used] = counts.get(r.tier_used, 0) + 1
        return {k: v / len(live) for k, v in counts.items()}

    @property
    def escalation_rate(self) -> float:
        live = [r for r in self.records if not r.answered_from_cache]
        if not live:
            return 0.0
        return sum(1 for r in live if r.escalations > 0) / len(live)

    @property
    def mean_quality(self) -> float:
        scored = [r.quality for r in self.records if not r.answered_from_cache]
        return mean(scored) if scored else 0.0

    @property
    def mean_confusion(self) -> float:
        vals = [r.confusion for r in self.records if not r.answered_from_cache]
        return mean(vals) if vals else 0.0

    @property
    def refinement_rate(self) -> float:
        """Fraction of live requests where the prompt had to be refined."""
        live = [r for r in self.records if not r.answered_from_cache]
        if not live:
            return 0.0
        return sum(1 for r in live if r.refinements > 0) / len(live)

    @property
    def total_refinements(self) -> int:
        return sum(r.refinements for r in self.records)

    @property
    def total_llm_calls(self) -> int:
        return sum(r.llm_calls for r in self.records)

    @property
    def max_llm_calls_single_request(self) -> int:
        return max((r.llm_calls for r in self.records), default=0)

    @property
    def budget_stops(self) -> dict[str, int]:
        """How often each limit cut a request short, and which one."""
        reasons: dict[str, int] = {}
        for r in self.records:
            if r.stop_reason:
                reasons[r.stop_reason] = reasons.get(r.stop_reason, 0) + 1
        return reasons


def amortisation_report(larc: Telemetry, baseline: Telemetry) -> dict:
    """Is the rewrite step paying for itself?

    The rewrite costs an extra model call. It is only worth doing if what it
    costs is less than what the routing it enables saves:

        (1 - h) * cost_of_one_rewrite  <  baseline_cost - routed_cost

    Because cached rewrites already cost zero, the left-hand side is simply the
    mean rewrite spend per request.

    If `worth_it` is False, the correct engineering decision is to switch the
    rewriter off. Reporting that honestly is a result, not a failure.
    """
    if larc.n == 0 or baseline.n == 0:
        return {"worth_it": False, "reason": "no data"}

    overhead_per_request = larc.rewrite_overhead_cost / larc.n
    baseline_per_request = baseline.total_cost / baseline.n
    exec_per_request = sum(r.exec_cost for r in larc.records) / larc.n
    savings_per_request = baseline_per_request - exec_per_request

    return {
        "rewrite_overhead_per_request": overhead_per_request,
        "execution_saving_per_request": savings_per_request,
        "net_per_request": savings_per_request - overhead_per_request,
        "rewrite_cache_hit_rate": larc.rewrite_cache_hit_rate,
        "worth_it": overhead_per_request < savings_per_request,
    }
