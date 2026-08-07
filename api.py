"""FastAPI backend for the LARC prompt optimiser.

    python -m uvicorn api:app --reload
    # then open http://127.0.0.1:8000

Wraps the same three stages the CLI (optimize_prompt.py) runs, in the same
order, over HTTP:

  0. Injection guard (larc/injection_guard.py) - embedding k-NN against
     neuralchemy/Prompt-injection-dataset. No LLM call.
  1. Rewrite <-> test loop (larc/rewriter.py, larc/tester.py).
  2. A live `LARC()` pipeline run - routing, budget, semantic cache.

IMPORTANT difference from the CLI: on a flagged prompt the CLI calls
sys.exit(1), which is correct for a one-user terminal session but would take
the server down for everybody here. The API instead returns HTTP 200 with
`blocked: true` and the evidence, and never runs stages 1-2. The security
outcome is identical - nothing downstream sees a flagged prompt - but the
process survives to serve the next request.

Requires GROQ_API_KEY in .env.
"""

from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field

from larc import LARC
from larc.chroma_cache import ChromaSemanticCache
from larc.config import BASELINE_TIER, REWRITER_TIER, TIERS
from larc.injection_guard import InjectionGuard
from larc.models import Spec
from larc.nodes import _invoke, verify
from larc.optimiser import optimise as run_optimise_loop
from larc.retry import with_retry
from larc.rewriter import Rewriter
from larc.tester import Tester

MAX_ROUNDS = 3
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


# ---------------------------------------------------------------------------
# Wire format
# ---------------------------------------------------------------------------

class OptimiseRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)


class RoundInfo(BaseModel):
    round: int
    score: float
    passed: bool
    feedback: str


class GuardInfo(BaseModel):
    is_injection: bool
    confidence: float
    nearest_similarity: float
    nearest_category: str
    nearest_text: str


class PipelineInfo(BaseModel):
    tier: str
    cache_hit: bool
    cost: float
    latency: float
    quality: float
    escalations: int
    refinements: int
    llm_calls: int
    price_advantage: float | None   # x-times cheaper than baseline, None if n/a
    price_note: str
    calls_left: int
    max_calls: int
    cost_left: float
    max_cost: float


class BaselineInfo(BaseModel):
    """The same raw prompt sent straight to the baseline (large) tier - no
    rewrite, no routing, no cache. What you'd get without LARC at all."""
    tier: str
    cost: float
    latency: float
    quality: float
    in_tokens: int
    out_tokens: int


class ComparisonInfo(BaseModel):
    """LARC vs. baseline on this exact request - the headline number, live."""
    cost_saved: float
    cost_saved_pct: float
    latency_delta: float
    latency_delta_pct: float
    quality_delta: float


class OptimiseResponse(BaseModel):
    blocked: bool
    guard: GuardInfo
    optimised_prompt: str | None = None
    reasoning: str | None = None
    rounds: list[RoundInfo] = []
    passed: bool = False
    pipeline: PipelineInfo | None = None
    pipeline_error: str | None = None
    baseline: BaselineInfo | None = None
    baseline_error: str | None = None
    comparison: ComparisonInfo | None = None


# ---------------------------------------------------------------------------
# Shared state, built once at startup
# ---------------------------------------------------------------------------

class Services:
    """Heavy objects built once, not per request.

    The injection guard's dataset index and the Chroma caches are expensive to
    construct (a network fetch and an embedding pass on a cold cache) and are
    safe to share, so they are built during startup rather than on the first
    request that happens to arrive.
    """

    def __init__(self) -> None:
        if not os.environ.get("GROQ_API_KEY"):
            raise RuntimeError("GROQ_API_KEY not set. Add it to .env")

        llm = ChatGroq(model=REWRITER_TIER.model_id, temperature=0)
        self.rewriter = Rewriter(llm)
        self.tester = Tester(llm)

        models = {REWRITER_TIER.name: llm}
        models.update(
            {
                t.name: ChatGroq(model=t.model_id, temperature=0)
                for t in TIERS
                if t.name not in models
            }
        )
        self.pipeline = LARC(models=models, answer_cache=ChromaSemanticCache())
        self.guard = InjectionGuard()

        # No rewrite, no routing, no cache: raw prompt straight to the
        # baseline (large) tier. This is "the thing we have to beat" from
        # graph.py's run_baseline, but per-request rather than batched, so
        # the UI can show the LARC-vs-baseline delta live.
        self.baseline_llm = models.get(BASELINE_TIER.name) or ChatGroq(
            model=BASELINE_TIER.model_id, temperature=0
        )

        # Groq's free tier cannot serve meaningful concurrency, and reading
        # `telemetry.records[-1]` after a run is only correct if no other
        # request interleaves between the run and the read. Serialising is
        # both the safe and the realistic choice here.
        self.lock = threading.Lock()


services: Services | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global services
    services = Services()
    yield
    services = None


app = FastAPI(title="Meta-Agent Prompt Optimiser", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Core flow - mirrors optimize_prompt.py, minus the printing and the exit
# ---------------------------------------------------------------------------

def run_optimise(prompt: str, svc: Services) -> OptimiseResponse:
    verdict = svc.guard.classify(prompt)
    guard = GuardInfo(
        is_injection=verdict.is_injection,
        confidence=verdict.confidence,
        nearest_similarity=verdict.nearest_similarity,
        nearest_category=verdict.nearest_category,
        nearest_text=verdict.nearest_text,
    )

    # Stage 0 gate: nothing below this line runs for a flagged prompt.
    if verdict.is_injection:
        return OptimiseResponse(blocked=True, guard=guard)

    result = run_optimise_loop(prompt, svc.rewriter, svc.tester, MAX_ROUNDS)

    response = OptimiseResponse(
        blocked=False,
        guard=guard,
        optimised_prompt=result.prompt,
        reasoning=result.reasoning,
        rounds=[
            RoundInfo(round=r.round, score=r.score, passed=r.passed, feedback=r.feedback)
            for r in result.rounds
        ],
        passed=result.passed,
    )

    # The live pipeline run is the evidence panel, not the product - a rate
    # limit here must not lose the optimised prompt the user actually asked
    # for, so it degrades to an error string rather than failing the request.
    try:
        with_retry(lambda: svc.pipeline.run(prompt))
        response.pipeline = _pipeline_info(svc)
    except Exception as exc:
        response.pipeline_error = f"{type(exc).__name__}: {exc}"

    # Same raw prompt, no optimisation, straight to the baseline tier - run
    # second so a baseline failure never costs the user their optimised
    # prompt or pipeline result, only the comparison panel.
    try:
        response.baseline = _run_baseline(prompt, svc)
    except Exception as exc:
        response.baseline_error = f"{type(exc).__name__}: {exc}"

    if response.pipeline is not None and response.baseline is not None:
        response.comparison = _compare(response.pipeline, response.baseline)

    return response


# A permissive spec so the baseline answer can be scored by the same cheap
# verifier LARC uses, without penalising it for length - the baseline is not
# told to be short, so it shouldn't be judged as if it were.
_NEUTRAL_SPEC = Spec(
    task_type="explanation",
    difficulty="medium",
    audience="general",
    output_format="prose",
    length_cap=10_000,
    prompt="",
)


def _run_baseline(prompt: str, svc: Services) -> BaselineInfo:
    message, in_tok, out_tok, latency = with_retry(
        lambda: _invoke(svc.baseline_llm, prompt)
    )
    answer = str(message.content)
    return BaselineInfo(
        tier=BASELINE_TIER.name,
        cost=BASELINE_TIER.cost(in_tok, out_tok),
        latency=latency,
        quality=verify(answer, _NEUTRAL_SPEC),
        in_tokens=in_tok,
        out_tokens=out_tok,
    )


def _compare(pipeline: PipelineInfo, baseline: BaselineInfo) -> ComparisonInfo:
    cost_saved = baseline.cost - pipeline.cost
    cost_saved_pct = (cost_saved / baseline.cost * 100) if baseline.cost > 0 else 0.0

    latency_delta = pipeline.latency - baseline.latency
    latency_delta_pct = (latency_delta / baseline.latency * 100) if baseline.latency > 0 else 0.0
    return ComparisonInfo(
        cost_saved=cost_saved,
        cost_saved_pct=cost_saved_pct,
        latency_delta=latency_delta,
        latency_delta_pct=latency_delta_pct,
        quality_delta=pipeline.quality - baseline.quality,
    )


def _pipeline_info(svc: Services) -> PipelineInfo:
    record = svc.pipeline.telemetry.records[-1]
    budget = svc.pipeline.budget

    price_advantage: float | None = None
    if record.answered_from_cache:
        note = "served from the semantic cache - zero cost, zero latency"
    else:
        tier = next((t for t in svc.pipeline.tiers if t.name == record.tier_used), None)
        if tier is None or tier.name == BASELINE_TIER.name:
            note = "already the baseline tier - no price advantage here"
        else:
            ratio = BASELINE_TIER.price_out_per_mtok / tier.price_out_per_mtok
            if ratio > 1.05:
                price_advantage = ratio
                note = f"{ratio:.1f}x cheaper per output token than baseline"
            else:
                note = "same price as baseline on Groq's current pricing"

    return PipelineInfo(
        tier="cache" if record.answered_from_cache else record.tier_used,
        cache_hit=record.answered_from_cache,
        cost=record.total_cost,
        latency=record.total_latency,
        quality=record.quality,
        escalations=record.escalations,
        refinements=record.refinements,
        llm_calls=record.llm_calls,
        price_advantage=price_advantage,
        price_note=note,
        calls_left=max(0, budget.max_llm_calls - record.llm_calls),
        max_calls=budget.max_llm_calls,
        cost_left=max(0.0, budget.max_cost - record.total_cost),
        max_cost=budget.max_cost,
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

# Declared with `def`, not `async def`: the LLM calls inside are blocking, so
# FastAPI runs this in a threadpool and the event loop stays responsive.
@app.post("/api/optimise", response_model=OptimiseResponse)
def optimise(request: OptimiseRequest) -> OptimiseResponse:
    assert services is not None
    with services.lock:
        return run_optimise(request.prompt.strip(), services)


@app.get("/api/stats")
def stats() -> dict:
    """Cumulative session totals - the economic argument, accumulated."""
    assert services is not None
    telemetry = services.pipeline.telemetry
    guard = services.guard
    baseline_cost = BASELINE_TIER.price_out_per_mtok

    return {
        "requests": telemetry.n,
        "total_cost": telemetry.total_cost,
        "answer_cache_hit_rate": telemetry.answer_cache_hit_rate,
        "rewrite_cache_hit_rate": telemetry.rewrite_cache_hit_rate,
        "escalation_rate": telemetry.escalation_rate,
        "refinement_rate": telemetry.refinement_rate,
        "total_llm_calls": telemetry.total_llm_calls,
        "tier_share": telemetry.tier_share(),
        "mean_quality": telemetry.mean_quality,
        "guard_k": guard.k,
        "baseline_price_out_per_mtok": baseline_cost,
        "tiers": [
            {"name": t.name, "model_id": t.model_id, "price_out_per_mtok": t.price_out_per_mtok}
            for t in TIERS
        ],
    }


@app.get("/api/health")
def health() -> dict:
    return {"ok": services is not None, "model": REWRITER_TIER.model_id}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(os.path.join(WEB_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
