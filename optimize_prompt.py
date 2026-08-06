"""Interactive CLI: type a prompt, get back an optimised one.

    python optimize_prompt.py

Three things happen per prompt you type:

  0. Security gate first, before anything else spends a token (larc/
     injection_guard.py). The raw input is classified against the
     neuralchemy/Prompt-injection-dataset via embedding k-NN - no LLM call.
     If it looks like a prompt injection / jailbreak attempt, this warns and
     terminates the process immediately. Nothing downstream ever sees it.

  1. Rewrite <-> test loop (larc/rewriter.py, larc/tester.py) - standalone
     from the full LARC graph, no routing, no budget. The rewriter turns the
     raw prompt into something precise (stated format + word limit); the
     tester reviews that rewrite WITHOUT running it and scores it. If it
     doesn't pass, feedback goes back to the rewriter, up to MAX_ROUNDS
     times. The last attempt is shown even if it never passes.

  2. The SAME raw prompt is then run through the real `LARC()` pipeline -
     routing, budget, an embedding-based answer cache (matches paraphrases,
     not just near-identical repeats), refine/escalate - and a boxed summary
     shows what actually happened: which tier answered, what it cost, cache
     status, and remaining budget. This is the part that is not "just an
     LLM wrapper": tier choice, budget ceilings and the cache hit/miss are
     decided by plain code, not by another model call.

Requires GROQ_API_KEY in .env. Each prompt you type costs several real Groq
calls (the rewrite/test loop plus the live pipeline run) - fine for
occasional interactive use, but rapid-fire prompts can hit Groq's free-tier
rate limit (the pipeline's own calls are throttled via RateLimiter; the
rewriter/tester calls above are not). The injection guard itself costs no
Groq calls at all - only a one-time (persisted) dataset fetch and embedding
pass on first run.
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq

from larc import LARC
from larc.chroma_cache import ChromaSemanticCache
from larc.config import BASELINE_TIER, REWRITER_TIER, TIERS
from larc.injection_guard import InjectionGuard
from larc.retry import with_retry
from larc.rewriter import Rewriter
from larc.tester import Tester

MAX_ROUNDS = 3
BOX_WIDTH = 60


def optimise(prompt: str, rewriter: Rewriter, tester: Tester) -> tuple[str, int, bool]:
    """Run the rewrite <-> test loop. Returns (best_prompt, rounds_used, passed)."""
    result = rewriter.rewrite(prompt)

    for round_num in range(1, MAX_ROUNDS + 1):
        verdict = tester.test(result.optimised_prompt)
        print(f"  [round {round_num}] tester score={verdict.score:.2f}  "
              f"{'PASS' if verdict.passed else 'needs work: ' + verdict.feedback}")

        if verdict.passed:
            return result.optimised_prompt, round_num, True
        if round_num == MAX_ROUNDS:
            return result.optimised_prompt, round_num, False

        result = rewriter.revise(prompt, result.optimised_prompt, verdict.feedback)

    return result.optimised_prompt, MAX_ROUNDS, False


def _box(title: str, lines: list[str], width: int = BOX_WIDTH) -> str:
    # Plain ASCII on purpose: Windows consoles default to cp1252, which
    # cannot encode Unicode box-drawing characters and crashes on print().
    # Width grows to fit the longest line so a long line never overflows the
    # border instead of silently breaking alignment.
    width = max(width, max((len(line) for line in lines), default=0))
    top = f"+- {title} " + "-" * max(0, width - len(title) - 3) + "+"
    body = "\n".join(f"| {line:<{width}}|" for line in lines)
    bottom = "+" + "-" * (width + 1) + "+"
    return f"{top}\n{body}\n{bottom}"


def proof_lines(record, pipeline: LARC) -> list[str]:
    """What the live pipeline actually did - the part no LLM call decided."""
    tier_name = "cache" if record.answered_from_cache else record.tier_used
    cache_s = "hit (free)" if record.answered_from_cache else "miss"

    lines = [
        f"tier: {tier_name:<10} cache: {cache_s:<12} quality: {record.quality:.2f}",
        f"cost: ${record.total_cost:.6f}   escalations: {record.escalations}   "
        f"refinements: {record.refinements}",
    ]

    if record.answered_from_cache:
        lines.append("served from the semantic cache - zero cost, zero latency")
    else:
        tier = next((t for t in pipeline.tiers if t.name == record.tier_used), None)
        if tier is None or tier.name == BASELINE_TIER.name:
            lines.append("already the baseline (large) tier - no price advantage here")
        else:
            ratio = BASELINE_TIER.price_out_per_mtok / tier.price_out_per_mtok
            lines.append(
                f"price advantage: {ratio:.1f}x cheaper per output token than baseline"
                if ratio > 1.05
                else "same price as baseline on Groq's current pricing"
            )

    b = pipeline.budget
    calls_left = max(0, b.max_llm_calls - record.llm_calls)
    cost_left = max(0.0, b.max_cost - record.total_cost)
    lines.append(
        f"budget headroom: {calls_left}/{b.max_llm_calls} calls, "
        f"${cost_left:.6f} left this request"
    )
    return lines


def main() -> None:
    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY not set. Add it to .env")

    llm = ChatGroq(model=REWRITER_TIER.model_id, temperature=0)
    rewriter = Rewriter(llm)
    tester = Tester(llm)

    # One real model per tier so the live pipeline run below is not the stub.
    models = {REWRITER_TIER.name: llm}
    models.update(
        {t.name: ChatGroq(model=t.model_id, temperature=0) for t in TIERS if t.name not in models}
    )
    # Embedding-based cache: matches paraphrases ("what is docker" / "explain
    # docker containers"), not just near-identical repeats like the default
    # Jaccard-overlap cache (threshold 0.88 word overlap) effectively requires.
    pipeline = LARC(models=models, answer_cache=ChromaSemanticCache())
    guard = InjectionGuard()

    print("LARC prompt optimiser — type a prompt, get back an optimised one.")
    print(f"(model: {REWRITER_TIER.model_id}, up to {MAX_ROUNDS} rounds, Ctrl+C to quit)\n")

    while True:
        try:
            raw = input("Your prompt> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            break

        if not raw:
            continue

        verdict = guard.classify(raw)
        if verdict.is_injection:
            print(
                f"\n  BLOCKED - this looks like a prompt injection attempt.\n"
                f"  {verdict.confidence:.0%} of the {guard.k} nearest dataset matches "
                f"agree (category: {verdict.nearest_category}).\n"
                f"  closest match (similarity {verdict.nearest_similarity:.2f}): "
                f"{verdict.nearest_text[:100]!r}\n"
                f"  Not optimising. Exiting.\n"
            )
            sys.exit(1)

        print()
        optimised, rounds, passed = optimise(raw, rewriter, tester)
        status = "passed review" if passed else "gave up after max rounds, best attempt shown"
        print(f"\nOptimised prompt ({rounds} round{'s' if rounds != 1 else ''}, {status}):\n")
        print(f"  {optimised}\n")

        try:
            with_retry(lambda: pipeline.run(raw))
            record = pipeline.telemetry.records[-1]
            print(_box("LARC pipeline (live)", proof_lines(record, pipeline)))
        except Exception as exc:
            print(f"  (live pipeline run skipped - {type(exc).__name__}: {exc})")
        print()


if __name__ == "__main__":
    main()
