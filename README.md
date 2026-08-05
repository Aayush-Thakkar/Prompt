# LARC — Latency-Aware Rewrite-and-Cascade

A meta-agent that turns vague prompts into structured ones, then answers them
with the cheapest model that can do the job. Built with **LangChain** +
**LangGraph**, wired to **Groq**.

```bash
python run_demo.py     # LARC vs baseline on a 20-request workload (real API)
python test_larc.py    # 26 mechanism checks (runs offline, no key needed)
```

**Real results on Groq (20 requests, measured 2025):**

| metric | baseline | LARC | change |
|---|---|---|---|
| total cost (USD) | $0.009833 | $0.001356 | **-86.2%** |
| mean cost / request | $0.000492 | $0.000068 | **-86.2%** |
| mean latency / request | 3.02s | 7.77s | +157% |
| LLM judge quality (0–1) | 0.940 | 0.900 | -4.3% |

Cost falls 86% at a quality cost of ~4%. Latency per request rises because
the rewrite adds a serial call — this amortises in production where requests
run in parallel. See [REPORT.md](REPORT.md) for full analysis.

---

## The idea

Most prompt optimisers try to make prompts *shorter*. That barely helps, because
a model reads the prompt in parallel and writes the answer one token at a time:

```
latency  =  time to read the prompt  +  answer_length / tokens_per_second
                  small, parallel          large, serial  ← the real cost
```

LARC rewrites for two different goals:

1. **Cap the answer.** The structured prompt states its output format and word
   limit, which controls the term that actually dominates latency and cost.
2. **Make the question sortable.** A vague question can't be classified, so a
   router has to play safe and send it to an expensive model. A structured one
   can be routed to a cheap one. *This is where the large savings come from* —
   rewriting is what makes routing possible.

---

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

When an answer fails, `diagnose()` decides which loop to take:

| Failure | Diagnosis | Action |
|---|---|---|
| ignored the word limit | `too_long` | **refine** — same cheap tier, stricter prompt |
| wrong structure | `format` | **refine** — same cheap tier, explicit format |
| refused / empty | `capability` | **escalate** — no prompt fixes this |

Two safeguards, both tested:

- **A refinement always changes the prompt.** If the refining model returns
  something unparseable or identical, `tighten()` halves the word cap and
  spells the format out.
- **Refinements do not consume the escalation budget.** They retry the *same*
  tier, so escalations are counted by distinct tiers, not by attempts.

---

## Provider setup (Groq)

The project ships with an offline stub for development. To run against real
models, two things need to be set.

**1. `.env`**

```
GROQ_API_KEY=gsk_...
```

**2. `larc/config.py`** — already filled in for Groq:

| tier | model | price in | price out |
|---|---|---|---|
| small | `llama-3.1-8b-instant` | $0.05/Mtok | $0.08/Mtok |
| medium | `llama-3.3-70b-versatile` | $0.59/Mtok | $0.79/Mtok |
| large | `llama-3.3-70b-versatile` | $0.59/Mtok | $0.79/Mtok |

To use a different provider, swap `ChatGroq` for any `BaseChatModel` in
`run_demo.py` and update the prices and model IDs in `config.py`.

---

## Limits — nothing may run away

Two separate things are bounded in `larc/budget.py`:

**`Budget`** — per request:

| Limit | Default | What it bounds |
|---|---|---|
| `max_rewrite_attempts` | 2 | total prompt optimisations: 1 rewrite + 1 refinement |
| `max_escalations` | 2 | how many tier climbs the cascade may make |
| `max_llm_calls` | 6 | total model calls, rewrites and refinements included |
| `max_cost` | 0.05 | spend ceiling for one request |
| `max_latency_s` | 30 | wall-clock ceiling for one request |

**`RateLimiter`** — across requests: a calls-per-minute token bucket.
`CALLS_PER_MINUTE` in `config.py` is set to 28 for Groq's free tier (30 rpm
with headroom).

Four rules the implementation follows:

- **Checked before spending, never after** — so a ceiling is a ceiling.
- **The first execution call is always allowed**, even on a zero budget.
- **The best answer is kept, not the last one.**
- **Stops are recorded by a node, never by a router** — LangGraph silently
  discards state writes from conditional-edge functions.

---

## Measuring it

`telemetry.py` reports end-to-end cost and latency **including the rewrite
step's own overhead**, plus the amortisation check:

```
(1 - h) * cost_of_one_rewrite   <   baseline_cost - routed_cost
```

On the Groq run: rewrite overhead was $0.000013/request, execution saving was
$0.000437/request. The rewrite paid for itself by a factor of **33×**.

---

## Files

```
larc/
  config.py     model tiers, prices, thresholds   ← edit this for your provider
  budget.py     per-request ceilings + rate limiter
  gate.py       answer cache (Jaccard) + "is it already good?" heuristic
  chroma_cache.py  answer cache (ChromaDB embeddings), opt-in drop-in for gate.py's
  models.py     Spec (pydantic) + shape-based rewrite cache
  router.py     tier choice + routing-confusion (entropy) score
  nodes.py      the graph nodes + the verifier
  graph.py      LangGraph wiring, the LARC class, the baseline
  state.py      the state that flows through the graph
  stub.py       offline chat model, no API key needed
  telemetry.py  cost/latency accounting + amortisation check
run_demo.py     comparison harness (real Groq API)
test_larc.py    26 mechanism checks
GUIDE.md        step-by-step setup for new contributors
REPORT.md       full results, analysis, and future directions
```

---

## Known limitations

- **The router is hand-tuned** — a sigmoid on capability-minus-difficulty, not
  a trained classifier. Replace `clears_floor_probability` once you have logged
  enough real traffic.
- **The default semantic cache uses Jaccard word overlap**, not embeddings.
  `larc/chroma_cache.py` provides a drop-in `ChromaSemanticCache` (same
  get/put/hit_rate contract as `gate.SemanticCache`) that matches by embedding
  cosine similarity and persists to disk instead of living only in memory.
  Pass it to `LARC(answer_cache=ChromaSemanticCache())` — `run_demo.py` does
  this already. It is not imported by `larc/__init__.py`, so the rest of the
  pipeline stays dependency-free unless you opt in.
- **Quality is weakly measured** — the verifier is regex-based. The LLM judge
  added in `run_demo.py` is stronger but still a small model scoring on a 1–5
  scale. A proper evaluation needs a task with ground truth.
- **Latency per request is higher with LARC** (+157% in the demo) because the
  rewrite adds a serial call. This amortises when requests run in parallel.
- **Groq free tier is TPM-constrained** (6000 tokens/min for
  `llama-3.1-8b-instant`). `run_demo.py` sleeps 6s between requests to stay
  under the limit. Remove the sleep on a paid tier.

---

## Design background

The design follows Promptomatix (arXiv:2507.14241) for the pipeline shape,
FrugalGPT (arXiv:2305.05176) for the cascade, and RouteLLM (ICLR 2025) for
tier routing. Rewriting *for routability*, and the amortisation check, are not
from any of those papers.
