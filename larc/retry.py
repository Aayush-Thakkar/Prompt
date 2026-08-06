"""Retry helper for Groq's free-tier rate limit (HTTP 429).

Not used anywhere in the core pipeline (nodes.py / graph.py) - those calls
are already throttled proactively by budget.RateLimiter (calls-per-minute).
This exists for the standalone rewriter/tester calls in optimize_prompt.py,
which are NOT proactively throttled: a stricter tester triggers more retry
rounds, which burns more tokens per minute, which can exhaust Groq's
free-tier TPM budget faster than call-count throttling alone would predict.
"""

from __future__ import annotations

import time
from typing import Callable, TypeVar

from groq import RateLimitError

T = TypeVar("T")


def with_retry(fn: Callable[[], T], retries: int = 2, backoff_s: float = 15.0) -> T:
    """Call `fn`, retrying on a Groq rate limit with a fixed backoff.

    Re-raises after the last retry so the caller decides how to degrade
    (e.g. fall back to a default result rather than crash).
    """
    for attempt in range(retries + 1):
        try:
            return fn()
        except RateLimitError:
            if attempt == retries:
                raise
            print(f"  (Groq rate limit hit, waiting {backoff_s:.0f}s before retrying...)")
            time.sleep(backoff_s)
    raise AssertionError("unreachable")  # pragma: no cover
