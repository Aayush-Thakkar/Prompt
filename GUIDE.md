# GUIDE — Getting LARC running from scratch

This guide assumes you have never seen the codebase before. By the end you will
have the pipeline running against real Groq models and understand what every
number in the output means.

---

## What you need before you start

- Python 3.10 or later
- A Groq API key — free tier at [console.groq.com](https://console.groq.com)
- Basic comfort with a terminal

---

## Step 1 — Clone and create a virtual environment

```bash
git clone <repo-url>
cd meta-agent-larc

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

---

## Step 2 — Install dependencies

```bash
pip install langchain-core langchain-groq langgraph pydantic python-dotenv
```

---

## Step 3 — Add your API key

Create a file called `.env` in the project root:

```
GROQ_API_KEY=gsk_your_key_here
```

The code loads this automatically with `python-dotenv`. Never commit this file.

---

## Step 4 — Run the offline tests first

Before spending any API credits, confirm the pipeline logic is correct:

```bash
python test_larc.py
```

You should see `69/69 checks passed`. These tests run entirely against the
offline stub — no API key, no cost, no network.

If any test fails, stop here and check that your Python version is 3.10+
and all dependencies installed correctly.

---

## Step 5 — Run the real demo

```bash
python run_demo.py
```

This runs 20 questions through both the baseline (large model, no rewriting)
and the LARC pipeline (rewrite + route + execute), then prints a full
comparison. It takes about 8–10 minutes on the Groq free tier because of the
6-second sleep between requests (the free tier allows 6000 tokens/minute for
the small model).

---

## Understanding the output

### Per-request table

```
#   question                tier    $cost      lat(s)  judge  verif  rewrite   note
1   tell me about python    medium  0.000160   2.23    1.00   1.00   rewritten
4   what is a hash map      small   0.000039   11.28   1.00   1.00   rewritten
7   tell me about python    cache   0.000000   0.00    1.00   1.00   cache-hit
```

| column | meaning |
|---|---|
| `tier` | which model answered: `small`, `medium`, `large`, or `cache` |
| `$cost` | total USD for this request including the rewrite call |
| `lat(s)` | total seconds including the rewrite call |
| `judge` | LLM judge score 0–1 (1 = perfect answer) |
| `verif` | regex verifier score 0–1 (checks word count + bullet format) |
| `rewrite` | `rewritten` = fresh rewrite call, `skipped` = gate said prompt was already good, `cache-hit` = answered from cache |
| `note` | stop reason if a budget limit fired, or `refine×N` if the prompt was fixed N times |

### Summary table

```
metric                              baseline          LARC    change
total cost (USD)                   $0.009833      $0.001356   -86.2%
mean LLM judge quality (0-1)           0.940          0.900    -4.3%
```

The two numbers that matter most are **cost change** and **quality change**.
If cost falls and quality holds, LARC is working. If quality drops more than
you can accept, the router is sending too much to the small model — raise
`capability` for the small tier in `config.py`.

### Amortisation check

```
rewrite overhead / request  $0.000013
execution saving / request  $0.000437
net saving / request        $0.000424
VERDICT: YES — rewriting pays for itself
```

This is the single most important output. The rewrite step costs money. If
what it saves (by routing to cheaper models) is less than what it costs, you
should turn it off. A `NO` verdict is not a failure — it is honest accounting.

---

## Changing the workload

Edit the `WORKLOAD` list in `run_demo.py`. The list is designed to exercise
every path through the graph:

| type of question | what it tests |
|---|---|
| exact repeat (`"tell me about python"` twice) | answer cache |
| same shape, different subject (`"tell me about java"`) | rewrite cache |
| already-specific prompt (`"summarise X in 3 bullet points, under 60 words"`) | gate skips rewrite |
| hard question (`"derive the time complexity of quicksort"`) | router sends to large tier |

---

## Changing the models

Edit `larc/config.py`. The three fields that matter most:

```python
ModelTier(
    name="small",
    model_id="llama-3.1-8b-instant",   # Groq model ID
    price_in_per_mtok=0.05,             # USD per million input tokens
    price_out_per_mtok=0.08,            # USD per million output tokens
    capability=0.50,                    # 0-1: how hard a task this handles
)
```

`capability` is the knob that controls routing. If the small model is getting
questions it cannot handle, raise its `capability` threshold so the router
stops sending it hard tasks. If it is never being used, lower the threshold.

To use a different provider entirely, swap `ChatGroq` for any LangChain
`BaseChatModel` in `run_demo.py`:

```python
from langchain_openai import ChatOpenAI

models = {
    "small":  ChatOpenAI(model="gpt-4o-mini"),
    "medium": ChatOpenAI(model="gpt-4o"),
    "large":  ChatOpenAI(model="gpt-4o"),
}
```

---

## Changing the budget

```python
from larc import LARC
from larc.budget import Budget

pipeline = LARC(
    models=models,
    budget=Budget(
        max_rewrite_attempts=1,   # rewrite once, never refine
        max_escalations=1,        # only one tier climb allowed
        max_cost=0.01,            # hard ceiling per request
    )
)
```

`max_rewrite_attempts=1` means "rewrite once, never refine". Setting it to `0`
disables rewriting entirely — useful for measuring what routing alone saves
without the rewrite overhead.

---

## Running without an API key (offline mode)

The stub model is used automatically when you do not pass `models=`:

```python
pipeline = LARC()          # uses StubChatModel, no API key needed
pipeline.run("tell me about python")
```

The stub simulates answer length and latency but produces fake text. Use it
for developing new graph nodes or testing budget logic without spending credits.

---

## Using the ChromaDB answer cache instead of the default

The default answer cache (`gate.SemanticCache`) matches questions by word
overlap. `larc/chroma_cache.py` provides `ChromaSemanticCache`, a drop-in that
matches by embedding similarity instead, and persists to disk so the cache
survives a restart:

```bash
pip install chromadb   # not required for anything else in the project
```

```python
from larc import LARC
from larc.chroma_cache import ChromaSemanticCache

pipeline = LARC(models=models, answer_cache=ChromaSemanticCache())
```

The first call downloads a small embedding model (~80MB, one-time, needs
network) to a local cache directory. `run_demo.py` uses this cache already.

---

## Project structure at a glance

```
larc/config.py      ← START HERE when wiring a new provider
larc/nodes.py       ← the actual logic: rewrite, route, execute, refine
larc/graph.py       ← how the nodes connect in LangGraph
larc/telemetry.py   ← all the accounting; this is what makes results trustworthy
run_demo.py         ← the harness you run
test_larc.py        ← run this before and after any change
```

The safest way to make a change: edit, run `test_larc.py`, check all 69 pass,
then run `run_demo.py` and compare the amortisation verdict before and after.
