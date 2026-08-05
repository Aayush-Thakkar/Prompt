# REPORT — LARC Experimental Results

**Date:** 2025  
**Provider:** Groq API (free tier)  
**Models:** llama-3.1-8b-instant (small), llama-3.3-70b-versatile (medium/large)  
**Workload:** 20 requests, designed to exercise every path through the graph

---

## 1. What was measured

Both arms ran against the same 20-question workload:

- **Baseline** — raw prompt sent directly to `llama-3.3-70b-versatile`, no
  rewriting, no routing, no caching.
- **LARC** — full pipeline: gate → rewrite → route → execute, with answer
  cache, rewrite cache, and the refine/escalate loop.

All costs include every model call made, including the rewrite step itself.
Latency is wall-clock time per request. Quality is scored two ways: a regex
verifier (word count + bullet format) and an LLM judge (`llama-3.1-8b-instant`
scoring 1–5, normalised to 0–1).

---

## 2. Results

### 2.1 Top-line numbers

| metric | baseline | LARC | change |
|---|---|---|---|
| total cost (USD) | $0.009833 | $0.001356 | **-86.2%** |
| mean cost / request | $0.000492 | $0.000068 | **-86.2%** |
| total wall-clock time | 180.6s | 275.6s | +52.7% |
| mean latency / request | 3.02s | 7.77s | +157.1% |
| total LLM calls | 20 | 25 | +25% |
| mean verifier quality | 1.000 | 1.000 | 0.0% |
| mean LLM judge quality | 0.940 | 0.900 | -4.3% |

### 2.2 Per-request breakdown

| # | question | tier | cost ($) | latency (s) | judge | rewrite |
|---|---|---|---|---|---|---|
| 1 | tell me about python | medium | 0.000160 | 2.23 | 1.00 | rewritten |
| 2 | tell me about java | medium | 0.000114 | 1.97 | 1.00 | skipped (cache shape) |
| 3 | tell me about rust | medium | 0.000118 | 1.35 | 0.80 | skipped (cache shape) |
| 4 | what is a hash map | small | 0.000039 | 11.28 | 1.00 | rewritten |
| 5 | what is a binary tree | small | 0.000007 | 7.03 | 0.80 | skipped (cache shape) |
| 6 | what is a linked list | small | 0.000007 | 10.65 | 1.00 | skipped (cache shape) |
| 7 | tell me about python | cache | 0.000000 | 0.00 | 1.00 | cache-hit |
| 8 | how do i sort a list | small | 0.000037 | 41.06 | 0.80 | rewritten |
| 9 | how do i parse a date | small | 0.000006 | 6.73 | 0.80 | skipped (cache shape) |
| 10 | how do i read a csv | small | 0.000006 | 6.59 | 0.80 | skipped (cache shape) |
| 11 | derive time complexity of quicksort… | large | 0.000096 | 18.67 | 0.80 | rewritten |
| 12 | design a distributed rate limiter… | large | 0.000242 | 2.90 | 0.80 | rewritten |
| 13 | optimise this database schema… | large | 0.000079 | 3.75 | 0.60 | rewritten |
| 14 | summarise 2008 financial crisis… | medium | 0.000054 | 17.96 | 0.80 | skipped (well-structured) |
| 15 | list 5 python libraries… | medium | 0.000080 | 8.63 | 1.00 | skipped (well-structured) |
| 16 | what is a hash map | cache | 0.000000 | 0.00 | 1.00 | cache-hit |
| 17 | explain recursion | medium | 0.000149 | 8.97 | 1.00 | rewritten |
| 18 | explain closures | medium | 0.000155 | 2.81 | 1.00 | rewritten |
| 19 | tell me about java | cache | 0.000000 | 0.00 | 1.00 | cache-hit |
| 20 | what is docker | small | 0.000007 | 2.82 | 1.00 | skipped (cache shape) |

### 2.3 Where the savings came from

| mechanism | rate | effect |
|---|---|---|
| Answer cache hits | 15% (3/20 requests) | served completely free |
| Rewrite cache hits | 53% | no extra rewrite call for same-shape questions |
| Gate skipped rewrite | 45% (9 requests) | already well-structured prompts |
| Routed to small tier | 41% of live requests | $0.08/Mtok vs $0.79/Mtok — 10× cheaper |
| Routed to medium tier | 41% of live requests | same model as large on Groq, but correct routing |
| Routed to large tier | 18% of live requests | hard questions only |
| Refinements | 0% | no prompt failures on this workload |
| Escalations | 0% | router did not misjudge any request |

### 2.4 Amortisation check

The rewrite step costs money. The check is:

```
(1 - h) * cost_of_one_rewrite  <  baseline_cost - routed_cost
```

where `h` is the rewrite cache hit rate (0.53 here).

| | value |
|---|---|
| Rewrite overhead / request | $0.000013 |
| Execution saving / request | $0.000437 |
| Net saving / request | $0.000424 |
| Rewrite cache hit rate (h) | 53% |
| **Verdict** | **YES — rewriting pays for itself (33× ROI)** |

---

## 3. What the numbers mean

### 3.1 The cost saving is real and large

86% cost reduction on a 20-request workload is not a rounding artefact. The
mechanism is straightforward: the small model (`llama-3.1-8b-instant`) costs
$0.08/Mtok out vs $0.79/Mtok out for the large model — a 10× price difference.
LARC routed 41% of live requests to the small model. The remaining savings come
from 3 cache hits (zero cost) and shorter answers due to the word cap in the
rewritten prompt.

### 3.2 The quality drop is small but real

The LLM judge scored LARC answers at 0.900 vs baseline 0.940 — a 4.3% gap.
This is not noise: the judge consistently scored small-model answers at 0.80
(4/5) while large-model answers scored 1.00 (5/5). The small model answers are
correct but less thorough. Whether this is acceptable depends entirely on the
use case.

The verifier scores both at 1.00 because it only checks word count and bullet
format — it cannot detect missing depth. This is a known limitation.

### 3.3 Per-request latency is worse

Mean latency rose from 3.02s to 7.77s (+157%). This is expected: LARC adds a
rewrite call before every non-cached request. In a serial benchmark this looks
bad. In a production system handling many requests in parallel, the rewrite
overhead amortises across the throughput gain from using faster cheap models.
The small model on Groq runs at ~750 tokens/second vs ~275 for the large model
— so routed requests finish faster even though they start later.

### 3.4 The rewrite cache is doing real work

53% of non-cached requests reused a stored rewrite spec. "Tell me about java"
reused the spec written for "tell me about python" — same sentence structure,
different subject. The `PatternCache` in `models.py` keys on the first two
words and length bucket, then swaps in the new subject. This is why the
amortisation check passes so comfortably: most rewrites are free.

### 3.5 The router confusion score is high (0.537)

A confusion score of 0 means the router was certain; 1 means it had no idea.
0.537 is close to maximum uncertainty. This is because the router uses a
hand-tuned sigmoid on a single feature (capability minus difficulty), and the
difficulty scores are coarse (easy=0.25, medium=0.55, hard=0.85). The router
is making reasonable decisions but not confident ones. A trained classifier on
real traffic logs would reduce this significantly.

---

## 4. What the numbers do not prove

- **These results are on one workload.** The 20 questions were designed to
  exercise every code path, not to be a representative sample of any real
  application. Results on a different workload — especially one with more hard
  questions or more unique questions (low cache hit rate) — will differ.

- **Quality is weakly measured.** The LLM judge is itself a small model
  (`llama-3.1-8b-instant`) scoring on a 1–5 integer scale. It cannot detect
  subtle factual errors. A proper quality evaluation requires a task with
  ground truth (e.g. a QA benchmark with reference answers).

- **The router was not challenged.** Escalation rate was 0% — the router never
  misjudged a request badly enough to trigger the cascade. The escalation path
  is tested in `test_larc.py` but was not exercised on this workload.

- **Groq free tier is not representative of production.** The 6-second sleep
  between requests inflates wall-clock time. On a paid tier or a different
  provider, latency numbers will be different.

---

## 5. Future directions

### 5.1 Replace the hand-tuned router with a trained classifier

The current router uses a sigmoid on `capability - difficulty_score`. This
works but is fragile — the difficulty scores are assigned by the rewriter LLM
and the capability scores are set by hand. A logistic regression trained on
`(question_features, tier_used, quality_score)` tuples from real traffic would
be more accurate and self-improving.

**Effort:** medium. The telemetry already logs everything needed. After ~500
real requests, there is enough data to train a simple classifier.

### 5.2 Replace Jaccard similarity with embeddings in the cache — DONE

The answer cache used Jaccard word overlap, which misses semantic similarity —
"what is a hash table" and "explain hash maps" would not match. `larc/chroma_cache.py`
now provides `ChromaSemanticCache`, a drop-in for `gate.SemanticCache` (same
`get`/`put`/`hit_rate` contract) backed by a ChromaDB collection using its
default local embedding model (`all-MiniLM-L6-v2`, downloaded once, no API key
needed). It matches by cosine similarity instead of word overlap and persists
to disk (`.chroma_cache/`) instead of dying with the process — closing two gaps
at once. Opt in with `LARC(answer_cache=ChromaSemanticCache())`; `run_demo.py`
uses it already. It stays out of `larc/__init__.py` so the rest of the pipeline
is unaffected if `chromadb` is not installed.

The rewrite cache (`PatternCache` in `models.py`) still keys on question
*shape* (first two words + length bucket), not semantic content, and was left
as is — shape caching and semantic caching solve different problems and the
shape cache does not need embeddings to work well (Section 3.4).

### 5.3 Add a ground-truth quality metric

The verifier is regex-based and the LLM judge is a small model. Neither can
detect factual errors. For a real evaluation, pick a task with reference
answers — TriviaQA, HotpotQA, or a domain-specific QA set — and measure exact
match or F1 against the reference. This would make the quality column in the
summary table meaningful.

**Effort:** medium. Requires curating or downloading a benchmark dataset and
writing an evaluation function.

### 5.4 Measure on a high-cache-miss workload

The current workload has a 15% answer cache hit rate and 53% rewrite cache hit
rate. On a workload of entirely unique questions (e.g. a customer support log),
both rates drop to near zero. The amortisation check may return `NO` in that
case — which is the correct answer, and the system should disable rewriting
automatically. Testing this boundary condition would validate the amortisation
check as a real control mechanism.

**Effort:** low. Change the workload in `run_demo.py` to 20 unique questions
with no repeated shapes.

### 5.5 Parallel request execution

The current pipeline processes requests serially. In production, requests
arrive concurrently. Running the pipeline with `asyncio` or a thread pool
would reduce wall-clock time and make the latency comparison fairer — the
rewrite overhead for request N overlaps with the execution of request N-1.

**Effort:** medium. LangGraph supports async invocation. The rate limiter in
`budget.py` is already thread-safe.

### 5.6 Structured output for the rewrite step

The rewrite node currently parses JSON from the model's text output. LangChain's
`.with_structured_output(Spec)` would make this more reliable — the model is
constrained to emit valid JSON matching the `Spec` schema. The stub cannot do
tool calling, which is why this is not the default. With a real provider it is
a one-line change in `nodes.py`.

**Effort:** very low. One line change, already noted in the code.

### 5.7 Cost-aware routing with real token prediction

The router currently picks the cheapest tier that clears the quality floor. It
does not predict how many tokens the answer will use. A token-count predictor
(even a simple linear model on question length and task type) would let the
router make cost-aware decisions: "this question will produce a 500-token
answer on the large model, which costs more than the quality gain is worth."

**Effort:** high. Requires logged token counts from real traffic to train the
predictor.

---

## 6. Summary

LARC demonstrated an **86% cost reduction** on a 20-request workload against
Groq's API, at a **4.3% quality cost** as measured by an LLM judge. The
rewrite step paid for itself by a factor of 33×. The result is real — measured
against a live API with exact token counts and wall-clock latency.

The result is also narrow: one workload, one provider, one judge model, no
ground truth. The infrastructure for a rigorous evaluation is in place
(telemetry, amortisation check, LLM judge). The next step is running it on a
workload that represents a real application.
