"""Hard bounds on how much work one request may cause.

Two different things are limited here, and they are often confused:

  Budget      - per request. How many model calls, how much money, how many
                rewrite passes, how many tier climbs. Stops one request from
                running away.

  RateLimiter - across requests. How many model calls per minute in total.
                Stops the whole system from running away, and keeps you inside
                a provider's requests-per-minute ceiling.

Design rule that matters: **the first execution call is always allowed**, even
on a zero budget. A limiter that can return no answer at all is worse than no
limiter - it turns a cost problem into an availability problem. Budgets restrict
*extra* work: retries, escalations, refinement passes.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Budget:
    """Ceilings applied to a single request."""

    # Total model calls, counting rewrites, refinements and cascade attempts.
    # This is the outer backstop: it can bind before the more specific limits
    # below, which is intentional.
    max_llm_calls: int = 6

    # Total prompt optimisation passes: the initial rewrite plus any
    # refinements after a failure. 1 means "rewrite once, never refine".
    # 2 means one refinement is allowed. There is deliberately only one knob
    # for this, so the total can never be reasoned about incorrectly.
    max_rewrite_attempts: int = 2

    # How many times the cascade may climb to a more capable tier.
    max_escalations: int = 2

    # Spend ceiling for one request, in whatever currency config.py uses.
    max_cost: float = 0.05

    # Wall-clock ceiling for one request.
    max_latency_s: float = 30.0

    def __post_init__(self) -> None:
        if self.max_llm_calls < 1:
            raise ValueError("max_llm_calls must be at least 1")
        if self.max_rewrite_attempts < 0:
            raise ValueError("max_rewrite_attempts cannot be negative")
        if self.max_escalations < 0:
            raise ValueError("max_escalations cannot be negative")


def exceeded(state: dict, budget: Budget) -> str | None:
    """Why further work must stop, or None if there is room left.

    Checked before spending, never after, so the ceiling is a ceiling rather
    than a suggestion.
    """
    if state.get("llm_calls", 0) >= budget.max_llm_calls:
        return f"call limit reached ({budget.max_llm_calls})"

    spent = state.get("rewrite_cost", 0.0) + state.get("exec_cost", 0.0)
    if spent >= budget.max_cost:
        return f"cost limit reached ({budget.max_cost})"

    elapsed = state.get("rewrite_latency", 0.0) + state.get("exec_latency", 0.0)
    if elapsed >= budget.max_latency_s:
        return f"time limit reached ({budget.max_latency_s}s)"

    return None


class RateLimiter:
    """Token bucket over a sliding window, shared across requests.

    `acquire()` blocks until a slot frees up. Blocking rather than raising is
    the right default for a rate limit: the work is still wanted, it just has
    to wait its turn.
    """

    def __init__(self, calls_per_minute: int | None = None):
        self.calls_per_minute = calls_per_minute
        self._times: deque[float] = deque()
        self._lock = threading.Lock()
        self.total_waited_s = 0.0

    def acquire(self) -> None:
        if not self.calls_per_minute:
            return

        while True:
            with self._lock:
                now = time.monotonic()
                while self._times and now - self._times[0] >= 60.0:
                    self._times.popleft()

                if len(self._times) < self.calls_per_minute:
                    self._times.append(now)
                    return

                sleep_for = 60.0 - (now - self._times[0])

            self.total_waited_s += max(0.0, sleep_for)
            time.sleep(max(0.01, sleep_for))
