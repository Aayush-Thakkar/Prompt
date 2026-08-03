"""Run LARC against the baseline on a sample workload and print the comparison.

    python run_demo.py

No API key is needed: the offline stub is used by default.

READ THIS BEFORE QUOTING ANY NUMBER THIS PRINTS
-----------------------------------------------
With the stub, the model is simulated. The numbers below demonstrate that the
pipeline and the measurement harness work. They are NOT experimental evidence
about real models. To produce real results, pass real chat models (see the
bottom of this file) and re-run.
"""

from __future__ import annotations

from larc import LARC, amortisation_report, run_baseline

# A workload built to exercise every path through the graph:
#   - exact repeats            -> answer cache
#   - same shape, new subject  -> rewrite (pattern) cache
#   - already-specific prompts -> gate skips the rewrite
#   - genuinely hard requests  -> cascade escalates
WORKLOAD = [
    "tell me about python",
    "tell me about java",
    "tell me about rust",
    "what is a hash map",
    "what is a binary tree",
    "what is a linked list",
    "tell me about python",                      # exact repeat
    "how do i sort a list",
    "how do i parse a date",
    "how do i read a csv",
    "derive the time complexity of quicksort and prove the average case",
    "design a distributed rate limiter for a multi region service",
    "optimise this database schema for write throughput",
    "summarise the causes of the 2008 financial crisis in 3 bullet points, "
    "under 60 words, for a beginner",            # already well structured
    "list 5 python libraries for data analysis in one sentence each, "
    "for a beginner",                            # already well structured
    "what is a hash map",                        # exact repeat
    "explain recursion",
    "explain closures",
    "tell me about java",                        # exact repeat
    "what is docker",
]


def money(x: float) -> str:
    return f"{x:.6f}"


def main() -> None:
    print("=" * 72)
    print("LARC vs baseline".center(72))
    print("=" * 72)
    print(f"workload: {len(WORKLOAD)} requests\n")

    baseline = run_baseline(WORKLOAD)

    pipeline = LARC()
    pipeline.run_all(WORKLOAD)
    larc = pipeline.telemetry

    rows = [
        ("total cost", money(baseline.total_cost), money(larc.total_cost)),
        ("total latency (s)", f"{baseline.total_latency:.1f}", f"{larc.total_latency:.1f}"),
        ("mean cost / request",
         money(baseline.total_cost / baseline.n),
         money(larc.total_cost / larc.n)),
        ("mean latency / request (s)",
         f"{baseline.total_latency / baseline.n:.2f}",
         f"{larc.total_latency / larc.n:.2f}"),
        ("mean quality (0-1)", f"{baseline.mean_quality:.2f}", f"{larc.mean_quality:.2f}"),
    ]

    print(f"{'metric':<30}{'baseline':>16}{'LARC':>16}   change")
    print("-" * 72)
    for name, b, l in rows:
        try:
            change = (float(l) - float(b)) / float(b) * 100 if float(b) else 0.0
            change_s = f"{change:+.1f}%"
        except (ValueError, ZeroDivisionError):
            change_s = ""
        print(f"{name:<30}{b:>16}{l:>16}   {change_s}")

    print("\n" + "-" * 72)
    print("where the savings came from")
    print("-" * 72)
    print(f"answer cache hit rate        {larc.answer_cache_hit_rate:.0%}")
    print(f"rewrite cache hit rate (h)   {larc.rewrite_cache_hit_rate:.0%}")
    print(f"refinement rate              {larc.refinement_rate:.0%}"
          f"   ({larc.total_refinements} prompt fixes)")
    print(f"escalation rate              {larc.escalation_rate:.0%}")
    print(f"mean router confusion        {larc.mean_confusion:.2f}   (0 = certain)")
    share = larc.tier_share()
    for tier_name, frac in sorted(share.items(), key=lambda kv: -kv[1]):
        print(f"  served by {tier_name:<10}       {frac:.0%}")

    print("\n" + "-" * 72)
    print("limits - nothing here is allowed to run away")
    print("-" * 72)
    b = pipeline.budget
    print(f"budget: {b.max_llm_calls} calls, "
          f"{b.max_rewrite_attempts} prompt optimisations "
          f"(1 rewrite + {b.max_rewrite_attempts - 1} refinements), "
          f"{b.max_escalations} escalations,")
    print(f"        cost {b.max_cost}, {b.max_latency_s}s")
    print(f"graph recursion limit        {pipeline.recursion_limit}")
    print(f"total model calls            {larc.total_llm_calls}")
    print(f"most calls by one request    {larc.max_llm_calls_single_request}"
          f"  (ceiling {b.max_llm_calls})")
    stops = larc.budget_stops
    if stops:
        for reason, n in stops.items():
            print(f"  cut short: {reason} x{n}")
    else:
        print("no request hit a limit")

    print("\n" + "-" * 72)
    print("amortisation check - is the rewrite step paying for itself?")
    print("-" * 72)
    report = amortisation_report(larc, baseline)
    print(f"rewrite overhead / request   {money(report['rewrite_overhead_per_request'])}")
    print(f"execution saving / request   {money(report['execution_saving_per_request'])}")
    print(f"net / request                {money(report['net_per_request'])}")
    verdict = "YES" if report["worth_it"] else "NO - switch the rewriter off"
    print(f"worth it?                    {verdict}")

    print("\n" + "=" * 72)
    print("NOTE: run against the offline stub. Numbers are SIMULATED and are")
    print("not evidence about real models. Wire real chat models to measure.")
    print("=" * 72)


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------------------
# To run this for real, replace the two lines in main() with something like:
#
#     from langchain_openai import ChatOpenAI          # or any provider
#     models = {
#         "small":  ChatOpenAI(model="<your small model>"),
#         "medium": ChatOpenAI(model="<your medium model>"),
#         "large":  ChatOpenAI(model="<your large model>"),
#     }
#     baseline = run_baseline(WORKLOAD, models=models)
#     pipeline = LARC(models=models)
#
# and fill in the real prices and speeds in larc/config.py, otherwise the cost
# and latency columns are meaningless.
# ---------------------------------------------------------------------------
