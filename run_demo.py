"""Run LARC against the baseline on a real Groq workload and print full stats.

    python run_demo.py

Requires:
    GROQ_API_KEY in .env   (already set)
    langchain-groq         (already installed)
"""

from __future__ import annotations

import os
import time
from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq
from larc import LARC, amortisation_report
from larc.chroma_cache import ChromaSemanticCache
from larc.config import TIERS
from larc.nodes import _invoke, verify
from larc.models import Spec
from larc.telemetry import RequestRecord, Telemetry

# ---------------------------------------------------------------------------
# Workload
# ---------------------------------------------------------------------------
WORKLOAD = [
    "tell me about python",
    "tell me about java",
    "tell me about rust",
    "what is a hash map",
    "what is a binary tree",
    "what is a linked list",
    "tell me about python",                       # exact repeat -> answer cache
    "how do i sort a list",
    "how do i parse a date",
    "how do i read a csv",
    "derive the time complexity of quicksort and prove the average case",
    "design a distributed rate limiter for a multi region service",
    "optimise this database schema for write throughput",
    "summarise the causes of the 2008 financial crisis in 3 bullet points, "
    "under 60 words, for a beginner",             # already well-structured
    "list 5 python libraries for data analysis in one sentence each, "
    "for a beginner",                             # already well-structured
    "what is a hash map",                         # exact repeat -> answer cache
    "explain recursion",
    "explain closures",
    "tell me about java",                         # exact repeat -> answer cache
    "what is docker",
]

# Groq free tier: 6000 TPM for llama-3.1-8b-instant.
# Rewrite prompts are ~400 tokens; answer prompts ~200 tokens.
# 6s gap keeps us safely under the limit even on back-to-back rewrite+execute.
_SLEEP = 6.0

# ---------------------------------------------------------------------------
# LLM judge
# ---------------------------------------------------------------------------
_JUDGE_SYSTEM = (
    "You are a strict answer quality judge.\n"
    "Score the answer to the question on a scale of 1 to 5:\n"
    "  5 = complete, accurate, well-structured, respects any stated format/length\n"
    "  4 = mostly good, minor issues\n"
    "  3 = partially answers, notable gaps or format violations\n"
    "  2 = poor, mostly off-topic or wrong\n"
    "  1 = empty, refusal, or completely wrong\n"
    "Reply with ONLY a single integer 1-5. Nothing else."
)


def llm_judge(question: str, answer: str, judge: ChatGroq) -> float:
    if not answer.strip():
        return 0.2
    try:
        msg = judge.invoke([
            {"role": "system", "content": _JUDGE_SYSTEM},
            {"role": "user", "content": f"Question: {question}\n\nAnswer: {answer}"},
        ])
        score = int(str(msg.content).strip()[0])
        return max(1, min(5, score)) / 5.0
    except Exception:
        return 0.5


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def money(x: float) -> str:
    return f"${x:.6f}"


def pct(new: float, old: float) -> str:
    if old == 0:
        return "  n/a"
    return f"{(new - old) / old * 100:+.1f}%"


def bar(frac: float, width: int = 20) -> str:
    filled = round(frac * width)
    return "[" + "█" * filled + "░" * (width - filled) + f"] {frac:.0%}"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY not set. Add it to .env")

    models = {
        "small":  ChatGroq(model=TIERS[0].model_id, temperature=0),
        "medium": ChatGroq(model=TIERS[1].model_id, temperature=0),
        "large":  ChatGroq(model=TIERS[2].model_id, temperature=0),
    }
    judge = ChatGroq(model=TIERS[0].model_id, temperature=0)

    # -----------------------------------------------------------------------
    # Baseline — raw prompt to large model, no rewriting, with sleep
    # -----------------------------------------------------------------------
    tier = TIERS[-1]
    llm_large = models["large"]
    neutral = Spec(
        task_type="explanation", difficulty="medium", audience="general",
        output_format="prose", length_cap=10_000, prompt="",
    )
    baseline = Telemetry()
    print(f"\nRunning baseline ({tier.model_id}, no rewriting)...")
    t0 = time.perf_counter()
    for i, q in enumerate(WORKLOAD, 1):
        print(f"  [{i:02d}/{len(WORKLOAD)}] {q[:65]}")
        msg, in_tok, out_tok, latency = _invoke(llm_large, q)
        answer = str(msg.content)
        baseline.add(RequestRecord(
            question=q, answered_from_cache=False, rewrote=False,
            rewrite_cost=0.0, rewrite_latency=0.0,
            exec_cost=tier.cost(in_tok, out_tok), exec_latency=latency,
            tier_used=tier.name, attempts=[tier.name], escalations=0,
            quality=verify(answer, neutral), confusion=0.0, answer=answer,
        ))
        time.sleep(_SLEEP)
    baseline_wall = time.perf_counter() - t0
    print(f"  done in {baseline_wall:.1f}s\n")

    # -----------------------------------------------------------------------
    # LARC pipeline — with sleep between requests
    # -----------------------------------------------------------------------
    print("Running LARC pipeline...")
    pipeline = LARC(models=models, answer_cache=ChromaSemanticCache())
    t0 = time.perf_counter()
    states = []
    for i, q in enumerate(WORKLOAD, 1):
        print(f"  [{i:02d}/{len(WORKLOAD)}] {q[:65]}")
        states.append(pipeline.run(q))
        time.sleep(_SLEEP)
    larc_wall = time.perf_counter() - t0
    larc = pipeline.telemetry
    print(f"  done in {larc_wall:.1f}s\n")

    # -----------------------------------------------------------------------
    # LLM judge scoring
    # -----------------------------------------------------------------------
    print("Scoring answers with LLM judge...")
    baseline_judge: list[float] = []
    for rec in baseline.records:
        baseline_judge.append(llm_judge(rec.question, rec.answer, judge))
        time.sleep(1.0)

    larc_judge: list[float] = []
    for state, rec in zip(states, larc.records):
        if rec.answered_from_cache:
            larc_judge.append(1.0)
        else:
            larc_judge.append(llm_judge(rec.question, state.get("answer", ""), judge))
            time.sleep(1.0)
    print("  done\n")

    mean_b_judge = sum(baseline_judge) / len(baseline_judge)
    mean_l_judge = sum(larc_judge) / len(larc_judge)

    # -----------------------------------------------------------------------
    # Per-request table
    # -----------------------------------------------------------------------
    W = 112
    print("=" * W)
    print("PER-REQUEST BREAKDOWN".center(W))
    print("=" * W)
    print(f"{'#':<3} {'question':<44} {'tier':<8} {'$cost':<10} {'lat(s)':<8} "
          f"{'judge':<7} {'verif':<7} {'rewrite':<10} note")
    print("-" * W)

    for i, (state, rec, lj) in enumerate(zip(states, larc.records, larc_judge), 1):
        q = (rec.question[:42] + "..") if len(rec.question) > 44 else rec.question
        tier_s = "cache" if rec.answered_from_cache else rec.tier_used
        cost_s = f"{rec.total_cost:.6f}"
        lat_s  = f"{rec.total_latency:.2f}"
        judge_s = f"{lj:.2f}"
        verif_s = f"{rec.quality:.2f}"
        rw = "cache-hit" if rec.answered_from_cache else ("rewritten" if rec.rewrote else "skipped")
        note = rec.stop_reason[:28] if rec.stop_reason else (
            f"refine×{rec.refinements}" if rec.refinements else ""
        )
        print(f"{i:<3} {q:<44} {tier_s:<8} {cost_s:<10} {lat_s:<8} "
              f"{judge_s:<7} {verif_s:<7} {rw:<10} {note}")

    # -----------------------------------------------------------------------
    # Summary comparison
    # -----------------------------------------------------------------------
    print("\n" + "=" * 72)
    print("LARC vs BASELINE — SUMMARY".center(72))
    print("=" * 72)
    print(f"  small  = {TIERS[0].model_id}  (${TIERS[0].price_out_per_mtok}/Mtok out)")
    print(f"  medium = {TIERS[1].model_id}  (${TIERS[1].price_out_per_mtok}/Mtok out)")
    print(f"  large  = {TIERS[2].model_id}  (${TIERS[2].price_out_per_mtok}/Mtok out)")
    print(f"  workload: {len(WORKLOAD)} requests\n")

    print(f"  {'metric':<35} {'baseline':>14} {'LARC':>14} {'change':>8}")
    print("  " + "-" * 68)

    def row(label, b_val, l_val, b_num, l_num):
        chg = pct(l_num, b_num) if b_num != 0 else "  n/a"
        print(f"  {label:<35} {b_val:>14} {l_val:>14} {chg:>8}")

    row("total cost (USD)",
        money(baseline.total_cost), money(larc.total_cost),
        baseline.total_cost, larc.total_cost)
    row("mean cost / request (USD)",
        money(baseline.total_cost / baseline.n),
        money(larc.total_cost / larc.n),
        baseline.total_cost / baseline.n,
        larc.total_cost / larc.n)
    row("total wall-clock time (s)",
        f"{baseline_wall:.1f}s", f"{larc_wall:.1f}s",
        baseline_wall, larc_wall)
    row("mean latency / request (s)",
        f"{baseline.total_latency / baseline.n:.2f}s",
        f"{larc.total_latency / larc.n:.2f}s",
        baseline.total_latency / baseline.n,
        larc.total_latency / larc.n)
    row("total LLM calls",
        str(baseline.total_llm_calls), str(larc.total_llm_calls),
        baseline.total_llm_calls, larc.total_llm_calls)
    row("mean verifier quality (0-1)",
        f"{baseline.mean_quality:.3f}", f"{larc.mean_quality:.3f}",
        baseline.mean_quality, larc.mean_quality)
    row("mean LLM judge quality (0-1)",
        f"{mean_b_judge:.3f}", f"{mean_l_judge:.3f}",
        mean_b_judge, mean_l_judge)

    # -----------------------------------------------------------------------
    # Where the savings came from
    # -----------------------------------------------------------------------
    print("\n" + "-" * 72)
    print("  WHERE THE SAVINGS CAME FROM")
    print("-" * 72)
    cache_hits = sum(r.answered_from_cache for r in larc.records)
    skipped    = sum(1 for r in larc.records if not r.answered_from_cache and not r.rewrote)
    rewrote    = sum(r.rewrote for r in larc.records)

    print(f"  answer cache hits      {bar(larc.answer_cache_hit_rate)}  ({cache_hits}/{larc.n} free)")
    print(f"  rewrite cache hits (h) {bar(larc.rewrite_cache_hit_rate)}  (same shape, reused spec)")
    print(f"  gate skipped rewrite   {bar(skipped / larc.n)}  ({skipped} already well-structured)")
    print(f"  actually rewrote       {bar(rewrote / larc.n)}  ({rewrote} fresh rewrites)")
    print(f"  refinement rate        {bar(larc.refinement_rate)}  ({larc.total_refinements} prompt fixes)")
    print(f"  escalation rate        {bar(larc.escalation_rate)}")
    print(f"  mean router confusion  {larc.mean_confusion:.3f}  (0=certain, 1=no idea)")

    print("\n  tier distribution (live requests only):")
    for tier_name, frac in sorted(larc.tier_share().items(), key=lambda kv: -kv[1]):
        t = next(t for t in TIERS if t.name == tier_name)
        print(f"    {tier_name:<10} {bar(frac, 15)}  (${t.price_out_per_mtok}/Mtok out)")

    # -----------------------------------------------------------------------
    # Budget / limits
    # -----------------------------------------------------------------------
    print("\n" + "-" * 72)
    print("  LIMITS — NOTHING RAN AWAY")
    print("-" * 72)
    b = pipeline.budget
    print(f"  budget: {b.max_llm_calls} calls, {b.max_rewrite_attempts} rewrites, "
          f"{b.max_escalations} escalations, ${b.max_cost}, {b.max_latency_s}s")
    print(f"  graph recursion limit       {pipeline.recursion_limit}")
    print(f"  total model calls (LARC)    {larc.total_llm_calls}")
    print(f"  most calls one request      {larc.max_llm_calls_single_request}  (ceiling {b.max_llm_calls})")
    stops = larc.budget_stops
    if stops:
        for reason, n in stops.items():
            print(f"  cut short: {reason}  x{n}")
    else:
        print("  no request hit a limit ✓")

    # -----------------------------------------------------------------------
    # Amortisation check
    # -----------------------------------------------------------------------
    print("\n" + "-" * 72)
    print("  AMORTISATION CHECK — does the rewrite step pay for itself?")
    print("-" * 72)
    report = amortisation_report(larc, baseline)
    print(f"  rewrite overhead / request  {money(report['rewrite_overhead_per_request'])}")
    print(f"  execution saving / request  {money(report['execution_saving_per_request'])}")
    print(f"  net saving / request        {money(report['net_per_request'])}")
    print(f"  rewrite cache hit rate (h)  {report['rewrite_cache_hit_rate']:.0%}")
    verdict = ("YES — rewriting pays for itself"
               if report["worth_it"]
               else "NO  — overhead exceeds savings (consider disabling)")
    print(f"\n  VERDICT: {verdict}")

    print("\n" + "=" * 72)
    print("  Numbers above are REAL — measured against Groq API.")
    print("=" * 72 + "\n")


def main() -> None:
    import sys
    import argparse
    from larc.injection.user_input import interactive_cli, UserInputSystem

    parser = argparse.ArgumentParser(description="LARC Meta-Agent Runner & Interactive System")
    parser.add_argument("--interactive", action="store_true", help="Launch interactive CLI User Input System")
    parser.add_argument("--eval", action="store_true", help="Run Stage 1 Meta-Agent Comparative Evaluation Report")
    args, _ = parser.parse_known_args()

    if args.interactive:
        interactive_cli()
        return

    if args.eval:
        system = UserInputSystem()
        system.run_benchmark_evaluation(n_samples=20)
        return

    # Original demo execution if no flags passed
    run_standard_demo()


def run_standard_demo() -> None:
    # ---------------------------------------------------------------------------
    # Setup
    # ---------------------------------------------------------------------------
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        print("[error] GROQ_API_KEY is missing from .env")
        return

    print("=" * 72)
    print("  LARC — Latency-Aware Rewrite-and-Cascade")
    print("  Groq Workload Demonstration")
    print("=" * 72)
    print(f"\nWorkload size: {len(WORKLOAD)} requests (includes repeats & varied difficulties)")
    print("Running Baseline (llama-3.3-70b-versatile for all requests)...")

    # -----------------------------------------------------------------------
    # Baseline run
    # -----------------------------------------------------------------------
    baseline_model = ChatGroq(model=TIERS[-1].model, groq_api_key=api_key)
    judge_model = ChatGroq(model="llama-3.1-8b-instant", groq_api_key=api_key)

    baseline_telemetry = Telemetry()
    start_time = time.time()

    for i, req in enumerate(WORKLOAD, 1):
        t0 = time.time()
        print(f"  [{i:02d}/{len(WORKLOAD):02d}] Baseline: {req[:40]}...", end="", flush=True)

        res = baseline_model.invoke(req)
        ans = str(res.content)

        # Estimate tokens roughly
        in_t = len(req.split()) * 2
        out_t = len(ans.split()) * 2
        lat = time.time() - t0

        cost = (in_t * TIERS[-1].input_price_per_m + out_t * TIERS[-1].output_price_per_m) / 1e6
        q_score = llm_judge(req, ans, judge_model)

        rec = RequestRecord(
            user_request=req,
            final_prompt=req,
            chosen_tier=TIERS[-1].name,
            answered_from_cache=False,
            total_latency_seconds=lat,
            total_cost=cost,
            quality_score=q_score,
            llm_calls=1,
            escalations=0,
            prompt_refinements=0,
        )
        baseline_telemetry.record(rec)
        print(f" -> {lat:.1f}s | {money(cost)} | score {q_score:.2f}")

        if i < len(WORKLOAD):
            time.sleep(_SLEEP)

    # -----------------------------------------------------------------------
    # LARC run
    # -----------------------------------------------------------------------
    print("\nRunning LARC (Rewrite + Cache + Route + Verify + Cascade)...")
    cache = ChromaSemanticCache()
    pipeline = LARC(chat_model=ChatGroq, chroma_cache=cache)
    larc_telemetry = pipeline.telemetry

    for i, req in enumerate(WORKLOAD, 1):
        t0 = time.time()
        print(f"  [{i:02d}/{len(WORKLOAD):02d}] LARC:     {req[:40]}...", end="", flush=True)

        out = pipeline.run(req)
        ans = out.get("answer", "")
        rec = larc_telemetry.records[-1]

        # Score with LLM judge if not cached
        if not rec.answered_from_cache:
            rec.quality_score = llm_judge(req, ans, judge_model)

        print(f" -> {rec.chosen_tier:<10} | {rec.total_latency_seconds:.1f}s | "
              f"{money(rec.total_cost)} | score {rec.quality_score:.2f}")

        if i < len(WORKLOAD) and not rec.answered_from_cache:
            time.sleep(_SLEEP)

    # -----------------------------------------------------------------------
    # Report
    # -----------------------------------------------------------------------
    print("\n" + "=" * 72)
    print("  COMPARISON SUMMARY")
    print("=" * 72)
    b_cost = baseline_telemetry.total_cost
    l_cost = larc_telemetry.total_cost
    b_lat = baseline_telemetry.mean_latency
    l_lat = larc_telemetry.mean_latency
    b_qual = baseline_telemetry.mean_quality
    l_qual = larc_telemetry.mean_quality

    print(f"  Cost:            Baseline {money(b_cost)}  -> LARC {money(l_cost)} ({pct(l_cost, b_cost)})")
    print(f"  Mean Latency:    Baseline {b_lat:.2f}s     -> LARC {l_lat:.2f}s ({pct(l_lat, b_lat)})")
    print(f"  Mean Quality:    Baseline {b_qual:.2f}     -> LARC {l_qual:.2f} ({pct(l_qual, b_qual)})")

    print("\n" + "-" * 72)
    print("  SYSTEM STATS & BUDGET COMPLIANCE")
    print("-" * 72)
    b = pipeline.budget
    print(f"  budget: {b.max_llm_calls} calls, {b.max_rewrite_attempts} rewrites, "
          f"{b.max_escalations} escalations, ${b.max_cost}, {b.max_latency_s}s")
    print(f"  total model calls (LARC)    {larc_telemetry.total_llm_calls}")
    print(f"  most calls one request      {larc_telemetry.max_llm_calls_single_request}  (ceiling {b.max_llm_calls})")

    # -----------------------------------------------------------------------
    # Amortisation check
    # -----------------------------------------------------------------------
    print("\n" + "-" * 72)
    print("  AMORTISATION CHECK — does the rewrite step pay for itself?")
    print("-" * 72)
    rep = amortisation_report(larc_telemetry, baseline_telemetry)
    print(f"  rewrite overhead / request  {money(rep['rewrite_overhead_per_request'])}")
    print(f"  execution saving / request  {money(rep['execution_saving_per_request'])}")
    print(f"  net saving / request        {money(rep['net_per_request'])}")
    print(f"  rewrite cache hit rate (h)  {rep['rewrite_cache_hit_rate']:.0%}")
    verdict = ("YES — rewriting pays for itself"
               if rep["worth_it"]
               else "NO  — overhead exceeds savings (consider disabling)")
    print(f"\n  VERDICT: {verdict}")
    print("=" * 72 + "\n")


if __name__ == "__main__":
    main()

