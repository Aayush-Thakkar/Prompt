"""The rewrite <-> test loop, in one place.

Previously this loop was written out separately in optimize_prompt.py and
api.py, and both copies had the same flaw: they returned the LAST attempt
rather than the BEST one. That matters because the loop can regress - a
refinement can score worse than what it replaced, and a rewriter parse
failure degrades to a generic fallback string. Returning the last attempt
then throws away a good prompt in favour of a bad one.

`nodes.execute()` already established this rule for the main pipeline ("keep
the best answer seen, not merely the last one"). This module applies the same
rule to prompt optimisation, and gives the CLI, the API and the evaluation
one implementation to share.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .rewriter import Rewriter
from .tester import Tester


@dataclass
class Round:
    round: int
    prompt: str
    score: float
    passed: bool
    feedback: str


@dataclass
class Optimisation:
    prompt: str                       # the BEST prompt seen, not the last
    reasoning: str
    passed: bool                      # did the best one clear the tester
    best_round: int
    rounds: list[Round] = field(default_factory=list)

    @property
    def rounds_used(self) -> int:
        return len(self.rounds)


def optimise(
    prompt: str,
    rewriter: Rewriter,
    tester: Tester,
    max_rounds: int = 3,
    on_round=None,
) -> Optimisation:
    """Rewrite, review, revise - and return the best-scoring attempt.

    `on_round` is an optional callback taking a `Round`, so the CLI can print
    progress without this module knowing anything about printing.
    """
    result = rewriter.rewrite(prompt)
    best: Round | None = None
    best_reasoning = result.reasoning
    rounds: list[Round] = []

    for n in range(1, max_rounds + 1):
        verdict = tester.test(result.optimised_prompt)
        current = Round(
            round=n,
            prompt=result.optimised_prompt,
            score=verdict.score,
            passed=verdict.passed,
            feedback=verdict.feedback,
        )
        rounds.append(current)
        if on_round is not None:
            on_round(current)

        if best is None or current.score > best.score:
            best, best_reasoning = current, result.reasoning

        if verdict.passed or n == max_rounds:
            break

        result = rewriter.revise(prompt, result.optimised_prompt, verdict.feedback)

    assert best is not None
    return Optimisation(
        prompt=best.prompt,
        reasoning=best_reasoning,
        passed=best.passed,
        best_round=best.round,
        rounds=rounds,
    )
