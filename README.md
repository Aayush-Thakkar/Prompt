# LARC — Latency-Aware Rewrite-and-Cascade

A meta-agent that turns vague prompts into structured ones, then answers them
with the cheapest model that can do the job. Built with **LangChain** +
**LangGraph**.

The LLM is not wired up. A stub chat model ships with it, so the whole pipeline
runs offline with no API key while you develop.

```bash
python run_demo.py     # LARC vs baseline on a 20-request workload
python test_larc.py    # 26 checks on the mechanisms
```

## The idea

Most prompt optimisers try to make prompts *shorter*. That barely helps, because
a model reads the prompt in parallel and writes the answer one token at a time:

```
latency  =  time to read the prompt  +  answer_length / tokens_per_second
                  small, parallel          large, serial  <- the real cost
```

So LARC rewrites for two different goals:

1. **Cap the answer.** The structured prompt states its output format and word
   limit, which controls the term that actually dominates latency and cost.
2. **Make the question sortable.** A vague question can't be classified, so a
   router has to play safe and send it to an expensive model. A structured one
   can be routed to a cheap one. *This is where the large savings come from* —
   rewriting is what makes routing possible.

## The graph

```
          START
            |
          gate ---------------- hit ----------------> END
            |  \
      rewrite   passthrough        (prompt was already well written)
            \      /
             route
               |
            execute <----------------+
               |                     |
          [what went wrong?]         |
            /     |      \           |
          done  refine  escalate ----+
            |     |                  |
            |     +------------------+   (same tier, better prompt)
        finalize
            |
           END
```

| Node | What it does | Cost |
|---|---|---|
| `gate` | answer-cache lookup; skip rewrite if prompt is already good | no LLM call |
| `rewrite` | vague question → `Spec` + structured prompt | 1 cheap call, cached by question *shape* |
| `route` | pick the cheapest tier likely to clear the quality floor | no LLM call |
| `execute` | run at the current tier | 1 call |
| `refine` | fix the prompt after a **prompt** failure, retry same tier | 1 cheap call |
| `escalate` | climb a tier after a **capability** failure | — |
| `finalize` | cache the answer, record why it stopped | no LLM call |

### Refine or escalate?

When an answer fails, `diagnose()` decides which loop to take — this is the
difference between fixing a problem and paying to avoid it:

| Failure | Diagnosis | Action |
|---|---|---|
| ignored the word limit | `too_long` | **refine** — same cheap tier, stricter prompt |
| wrong structure | `format` | **refine** — same cheap tier, explicit format |
| refused / empty | `capability` | **escalate** — no prompt fixes this |

Refining is tried first because it is the cheaper of the two. Escalating on a
format violation wastes money; refining at a model that simply cannot do the
task wastes calls.

Two safeguards, both tested:

- **A refinement always changes the prompt.** If the refining model returns
  something unparseable or identical, `tighten()` halves the word cap and
  spells the format out. A loop that can re-issue the same prompt is an
  infinite loop with extra steps.
- **Refinements do not consume the escalation budget.** They retry the *same*
  tier, so escalations are counted by distinct tiers, not by attempts.

## Wiring a real provider

Two steps. Nothing else changes.

**1. Fill in `larc/config.py`** — model IDs, prices, and measured speeds. The
placeholders there are made up; leave them and your cost/latency columns mean
nothing.

**2. Pass chat models to the pipeline:**

```python
from larc import LARC, run_baseline

models = {
    "small":  ChatX(model="..."),   # any LangChain BaseChatModel
    "medium": ChatX(model="..."),
    "large":  ChatX(model="..."),
}

baseline = run_baseline(WORKLOAD, models=models)
pipeline = LARC(models=models)
pipeline.run_all(WORKLOAD)
```

Once a real model is attached you can also swap the JSON parsing in
`nodes.rewrite` for `llm.with_structured_output(Spec)` — `Spec` is already a
pydantic model. The stub can't do tool calling, which is why it isn't the
default.

## Limits — nothing may run away

Two separate things are bounded, in `larc/budget.py`:

**`Budget`** — per request:

| Limit | Default | Bounds |
|---|---|---|
| `max_rewrite_attempts` | 2 | **total prompt optimisations: 1 rewrite + 1 refinement** |
| `max_escalations` | 2 | how many tier climbs the cascade may make |
| `max_llm_calls` | 6 | total model calls, rewrites and refinements included |
| `max_cost` | 0.05 | spend ceiling for one request |
| `max_latency_s` | 30 | wall-clock ceiling for one request |

**`RateLimiter`** — across requests: a calls-per-minute token bucket, set via
`CALLS_PER_MINUTE` in `config.py`. `acquire()` blocks rather than raising,
because the work is still wanted, it just has to wait its turn.

```python
LARC(budget=Budget(max_rewrite_attempts=1, max_cost=0.01),
     rate_limiter=RateLimiter(calls_per_minute=60))
```

`max_rewrite_attempts` is deliberately **one knob covering both** the initial
rewrite and every refinement, so the total number of prompt optimisations can
never be reasoned about incorrectly. `1` means "rewrite once, never refine".

Four rules the implementation follows:

- **Checked before spending, never after** — so a ceiling is a ceiling.
- **The first execution call is always allowed**, even on a zero budget. A
  limiter that can return no answer at all turns a cost problem into an
  availability problem. Budgets restrict *extra* work: retries, escalations,
  refinement passes.
- **The best answer is kept, not the last one** — if a limit stops the cascade
  mid-flight you still get the best thing you paid for.
- **Stops are recorded by a node, never by a router.** LangGraph merges what
  nodes *return*; a conditional-edge function that writes to the state has its
  write silently discarded. `stop_reason` is therefore derived in `finalize`.
  This bit us once — see `test_refinement_loop_terminates_when_nothing_helps`.

`graph.invoke` also passes an explicit `recursion_limit` derived from the
budget, rather than inheriting LangGraph's default of 25. Every stop is
recorded in `stop_reason` and reported by `run_demo.py`.

## Measuring it

`telemetry.py` is the point of the project. It reports end-to-end cost and
latency **including the rewrite step's own overhead**, plus the amortisation
check:

```
(1 - h) * cost_of_one_rewrite   <   baseline_cost - routed_cost
```

If that inequality fails, the meta-agent costs more than it saves and the right
call is to switch the rewriter off. `run_demo.py` prints the verdict.
Reporting a `NO` honestly is a result, not a failure.

## Files

```
larc/
  config.py     model tiers, prices, thresholds   <- you edit this
  budget.py     per-request ceilings + calls-per-minute rate limiter
  gate.py       answer cache + "is it already good?" heuristic
  models.py     Spec (pydantic) + shape-based rewrite cache
  router.py     tier choice + routing-confusion (entropy) score
  nodes.py      the graph nodes + the verifier
  graph.py      LangGraph wiring, the LARC class, the baseline
  state.py      the state that flows through the graph
  stub.py       offline chat model, no API key needed
  telemetry.py  cost/latency accounting + amortisation check
run_demo.py     comparison harness
test_larc.py    mechanism tests
```

## Limitations — read before quoting any number

- **Demo numbers are simulated.** `run_demo.py` against the stub shows the
  harness works. It is not evidence about real models. Any figure you report
  must come from a real provider.
- **Quality is weakly measured.** The verifier is regex-based and deliberately
  cheap, because an LLM judge on every request would eat the savings. In the
  demo both arms score 1.00, so quality is *not* discriminating — before
  claiming "same quality at lower cost" you need a real task metric or a
  sampled LLM judge.
- **The router is hand-tuned**, a sigmoid on capability-minus-difficulty, not a
  trained classifier. Replace `clears_floor_probability` once you have logged
  enough real traffic.
- **The semantic cache is Jaccard word overlap**, not embeddings. Swap
  `gate.similarity` for cosine similarity over embeddings for real use.
- **Escalation rate is 0% in the demo.** The router did not misjudge, so the
  cascade never fired. The escalation path is covered by `test_larc.py`
  instead.
- **Token counts in the stub are estimated** (`words * 1.3`). Real providers
  return exact counts in `usage_metadata`; use those.

## Design background

The design follows Promptomatix (arXiv:2507.14241) for the pipeline shape,
FrugalGPT (arXiv:2305.05176) for the cascade, and RouteLLM (ICLR 2025) for tier
routing. Rewriting *for routability*, and the amortisation check, are not from
any of those papers.
