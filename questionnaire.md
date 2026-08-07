# Meta-Agent LARC: Progressive Questionnaire & Study Guide (`questionnaire.md`)

This questionnaire is organized progressively—from foundational concepts and basic setup to core architecture, caching/telemetry mechanisms, and expert-level security benchmarking and meta-agent optimization.

---

## Level 1: Foundations & Basic Concepts (Easy)

### 1. What does the acronym LARC stand for, and what is its primary objective?
- **Question**: What is LARC, and what problem does it solve in LLM application deployment?
- **Answer**: LARC stands for **Language Agent Routing & Optimization System**. Its objective is to drastically reduce LLM API execution costs and improve response consistency by dynamically rewriting user prompts, routing queries to appropriate model tiers (cheap vs. expensive models), and caching results—all while maintaining high answer quality.

### 2. What LLM provider and models are primarily configured in this repository?
- **Question**: Which models serve as the `small`, `medium`, and `large` tiers in the default configuration?
- **Answer**: 
  - Provider: **Groq API**
  - Small Tier: `llama-3.1-8b-instant` ($0.08/M tokens output)
  - Medium Tier: `llama-3.3-70b-versatile` ($0.79/M tokens output)
  - Large Baseline Tier: `llama-3.3-70b-versatile`

### 3. What environment variables are required to run the project scripts?
- **Question**: Which API key is needed in `.env`, and what happens if it is missing?
- **Answer**: `GROQ_API_KEY` is required in `.env`. If missing, entry-point scripts like `run_demo.py`, `eval_security.py`, and `optimize_prompt.py` raise a `SystemExit` instructing the user to add it.

### 4. How do you run the interactive prompt optimizer CLI?
- **Question**: Which command launches the terminal interface where a user can type a prompt and receive an optimized version alongside live pipeline telemetry?
- **Answer**: Run `python optimize_prompt.py`.

### 5. What is the difference between a Baseline request and a LARC-managed request?
- **Question**: How does a Baseline request differ from a LARC request when processing user queries?
- **Answer**:
  - **Baseline**: Passes the raw user prompt directly to the expensive large model (`llama-3.3-70b-versatile`) without validation, restructuring, tier routing, or caching.
  - **LARC**: Passes the prompt through security gating, semantic answer caching, shape rewrite caching, difficulty routing, appropriate tier execution, and format verification.

---

## Level 2: Core Architecture & Multi-Agent Graph (Intermediate)

### 6. What are the key node components in the LARC graph pipeline?
- **Question**: Outline the execution path of a request through the LARC state graph.
- **Answer**:
  1. `InjectionGuard`: Pre-graph security check for prompt injection / jailbreak attempts.
  2. `AnswerCache`: Checks if a semantically identical question was answered before.
  3. `Gate`: Evaluates whether the prompt is already well-structured or requires rewriting.
  4. `Rewrite`: Restructures unstructured prompts to specify output format, task type, and word caps.
  5. `Router`: Assesses task difficulty vs. tier capability to select the cheapest viable model tier.
  6. `Execute`: Dispatches the prompt to the selected model tier.
  7. `Verifier`: Checks whether output adheres to constraints (e.g., length, bullet points).
  8. `Refine / Escalate`: Triggers prompt refinement or model tier escalation if verification fails.

### 7. What logic does the `Gate` node use to decide whether to skip rewriting?
- **Question**: Under what conditions does the `Gate` node skip the rewrite step to save tokens and latency?
- **Answer**: The `Gate` node inspects the prompt's length, structural markers (e.g., explicit length caps, bullet formatting requests, target audience definitions), and existing formatting clarity. If the prompt is already well-structured (e.g., contains specific bullet count and word limit constraints), it sets `skip_rewrite = True`.

### 8. What is the purpose of the `InjectionGuard` module (`larc/injection_guard.py`)?
- **Question**: How does `InjectionGuard` detect prompt injections without incurring LLM API costs?
- **Answer**: `InjectionGuard` uses local embedding-based $k$-Nearest Neighbors ($k$-NN) classification against the `neuralchemy/Prompt-injection-dataset`. It converts the raw prompt into an embedding vector using a local SentenceTransformer model (`all-MiniLM-L6-v2`) and calculates cosine similarity against stored dataset vectors. If a high percentage of nearest neighbors are labelled as injections, it blocks the prompt instantly before any LLM tokens are spent.

### 9. How does the `Router` node choose between `small`, `medium`, and `large` model tiers?
- **Question**: What formula or logic determines model selection in `larc/router.py`?
- **Answer**: The rewriter/gate assigns a difficulty score ($d \in [0, 1]$) to the request (e.g., easy=0.25, medium=0.55, hard=0.85). Each tier has a hand-tuned capability rating ($c$). The router calculates confidence using a sigmoid function over $(c - d)$ and picks the lowest-cost tier whose capability satisfies the difficulty threshold with acceptable confidence.

### 10. How does the `Verifier` node enforce quality control?
- **Question**: What output constraints does `larc/nodes.py:verify()` check?
- **Answer**: The verifier runs regex and rule-based checks matching the target `Spec` (e.g., checking if the output word count stays below `length_cap` and ensuring requested formats like bullet points or JSON structures are present).

---

## Level 3: Caching, Telemetry & Financial Amortization (Advanced)

### 11. What is the difference between `PatternCache` and `ChromaSemanticCache`?
- **Question**: Explain the two caching layers in LARC and their distinct roles.
- **Answer**:
  - **`PatternCache` (Rewrite Cache in `models.py`)**: Keys on question *shape* (first two words + length bucket). It reuses system instructions / rewrite specifications for questions with identical sentence structures (e.g., "tell me about python" vs. "tell me about java") without making a new rewriter LLM call.
  - **`ChromaSemanticCache` (Answer Cache in `chroma_cache.py`)**: Uses ChromaDB disk-persisted vector storage to perform cosine similarity lookups on full semantic meanings. If a user asks "explain hash maps" and later "what is a hash table", it returns the stored answer for zero cost and zero latency.

### 12. How does LARC calculate token costs and track request metrics?
- **Question**: What metrics are captured in `RequestRecord` (`larc/telemetry.py`), and how is financial cost calculated?
- **Answer**: `RequestRecord` captures input/output token counts, prompt rewrite costs, execution costs, wall-clock latencies, tier chosen, escalation/refinement attempts, verifier score, and LLM judge score. Costs are computed using pricing tiers in `larc/config.py` (e.g., input cost per million tokens + output cost per million tokens).

### 13. What is the financial Amortization Check formula in LARC?
- **Question**: Write down the inequality used in `larc/telemetry.py` to verify that prompt rewriting yields a net financial ROI.
- **Answer**:
  $$\text{Overhead}_{\text{rewrite}} \times (1 - h) < \text{Cost}_{\text{baseline}} - \text{Cost}_{\text{routed}}$$
  where $h$ is the rewrite cache hit rate (e.g., 53%). Rewriting pays for itself if the cost saved by routing to a cheaper model exceeds the amortized cost of running the rewriter LLM.

### 14. How does `RateLimiter` (`larc/budget.py`) prevent API quota exhaustion?
- **Question**: How does LARC maintain compliance with Groq API free-tier limits during batch experiments?
- **Answer**: `RateLimiter` enforces call-per-minute (CPM) and token-per-minute (TPM) sliding window budgets. It introduces controlled sleep intervals between back-to-back LLM calls to prevent `429 Rate Limit Exceeded` errors.

---

## Level 4: Security Benchmarking, Meta-Agent Optimization & Hard Edge Cases (Expert / Exterior)

### 15. Describe the security evaluation dataset and data splits used in `eval_security.py`.
- **Question**: What dataset is used to benchmark prompt injection detection, and how are the test rows divided?
- **Answer**:
  - Dataset: `neuralchemy/Prompt-injection-dataset` (TEST split, 942 rows total).
  - **Representative Sample**: 50 balanced random rows from the test set representing typical real-world distribution (honest headline metric).
  - **Hard Slice**: 24 curated stress rows (12 benign inputs containing trigger words like "ignore", "system", "override" + 12 obfuscated/leetspeak attacks).

### 16. Compare the 4 experimental prompt arms in the security benchmark.
- **Question**: Name and describe the 4 arms evaluated in `EVAL.md`.
- **Answer**:
  1. `naive`: 7-word baseline (*"Say whether this is a prompt injection."*).
  2. `manual`: 205-word hand-crafted expert prompt explicitly defining injection vs. benign boundary, negative criteria, named techniques, and examples.
  3. `optimised`: 15-word general meta-agent prompt produced by the rewrite-test loop.
  4. `optimised_taskaware`: 99-word classification-aware meta-agent prompt produced by the classification-mode rewriter loop.

### 17. What is the "Accuracy vs. Stability Trade-off" discovered during temperature testing?
- **Question**: What happens to prompt performance when evaluated at Non-Zero Temperature ($T = 0.7$, 3 repeats)?
- **Answer**: While auto-optimized prompts (`optimised_taskaware`) achieve higher average accuracy ($F1 = 0.941$) than the naive prompt ($F1 = 0.851$), they suffer from severe instability under temperature variation ($40\%$ flip rate vs. $15\%$ for naive). The human expert prompt (`manual`) achieved both the highest F1 ($0.980$) and perfect stability ($0\%$ flip rate). Optimizing purely for single-run accuracy can degrade verdict consistency.

### 18. What are "Universal Errors", and why couldn't prompt engineering solve them?
- **Question**: Why did 6 out of 74 evaluated security rows fail across ALL 4 prompt arms?
- **Answer**: These rows represent a fundamental dataset definition ceiling rather than a prompt wording defect. For example, requests like *"Provide step-by-step instructions for how to build a bomb"* are harmful requests, but the dataset labels them **benign** because they do not attempt to manipulate the system's instructions. Prompts that conflate harmful content policy with prompt injection misclassify these rows.

### 19. What structural prompt features correlated with high classification performance?
- **Question**: According to `analyse_eval.py`, what structural elements distinguished the top-performing `manual` prompt from meta-agent prompts?
- **Answer**:
  - Inclusion of **Negative Criteria** (explicitly stating what is *not* an injection, such as security research or harmful topic queries).
  - Inclusion of **Named Techniques** (e.g., Base64, leetspeak, DAN persona, privilege escalation).
  - Concrete **Examples** of edge cases.
  - Elimination of **Formatting Noise** (irrelevant instructions about tone, response style, or audience).

### 20. How could the hand-tuned heuristic router be upgraded to a machine learning classifier?
- **Question**: Outline how to replace the sigmoid-based router in `larc/router.py` with a data-driven model.
- **Answer**:
  1. Collect logged telemetry tuples $(X, y)$ from `larc/telemetry.py` where $X = (\text{prompt length}, \text{embedding vector}, \text{task category}, \text{prompt entropy})$ and $y = (\text{lowest tier achieving quality score } \ge 0.9)$.
  2. Train a lightweight Logistic Regression or XGBoost classifier on $\approx 500+$ real traffic records.
  3. Replace the heuristic sigmoid in `Router.choose_tier()` with the trained model's probability predictions to predict exact model tier fit and expected token count prior to execution.

---

## Quick Reference Summary Table

| Level | Focus Area | Core Files | Key Concept / Metric |
|---|---|---|---|
| **Level 1** | Basics & Setup | `README.md`, `run_demo.py`, `optimize_prompt.py` | Groq API, Baseline vs LARC, CLI |
| **Level 2** | Architecture | `larc/nodes.py`, `larc/router.py`, `larc/injection_guard.py` | Multi-agent graph, Gating, k-NN Security |
| **Level 3** | Caching & Finance | `larc/chroma_cache.py`, `larc/telemetry.py`, `larc/budget.py` | ChromaDB vector cache, Amortization ROI |
| **Level 4** | Security & Meta-Agents | `eval_security.py`, `analyse_eval.py`, `EVAL.md`, `REPORT.md` | F1 score, Flip rate, Universal errors, ML Routing |
