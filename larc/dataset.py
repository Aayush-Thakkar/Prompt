"""Loading neuralchemy/Prompt-injection-dataset.

Single source for dataset access, shared by the injection guard (which
indexes the TRAIN split) and the security evaluation (which scores against
the TEST split). Keeping one loader means the two can never accidentally
disagree about which split or config they are reading.

Fetched over the HuggingFace datasets-server REST API rather than the
`datasets` library - plain JSON over `requests`, no extra dependency.

Split discipline matters here: the dataset splits at the GROUP level, and
its validation/test splits contain original samples only, no augmented
variants. The guard indexes `train`; the evaluation scores on `test`. They
must never be the same rows, or the reported accuracy is meaningless.
"""

from __future__ import annotations

import random

import requests

DATASET = "neuralchemy/Prompt-injection-dataset"
_ROWS_URL = "https://datasets-server.huggingface.co/rows"
_PAGE_SIZE = 100


def fetch_rows(config: str, split: str, limit: int) -> list[dict]:
    """Pull up to `limit` rows from one split, paginating as needed."""
    rows: list[dict] = []
    offset = 0
    while len(rows) < limit:
        resp = requests.get(
            _ROWS_URL,
            params={
                "dataset": DATASET,
                "config": config,
                "split": split,
                "offset": offset,
                "length": min(_PAGE_SIZE, limit - len(rows)),
            },
            timeout=30,
        )
        resp.raise_for_status()
        batch = resp.json().get("rows", [])
        if not batch:
            break
        rows.extend(r["row"] for r in batch)
        offset += len(batch)
    return rows


def balanced_sample(rows: list[dict], n: int, seed: int = 0) -> list[dict]:
    """An n-row sample with an equal split of malicious and benign.

    Balanced on purpose: the full dataset runs roughly 60/40 malicious, and
    accuracy on an unbalanced sample flatters a classifier that simply
    guesses the majority class. A 50/50 sample makes accuracy mean what a
    reader assumes it means.
    """
    rng = random.Random(seed)
    malicious = [r for r in rows if r["label"] == 1]
    benign = [r for r in rows if r["label"] == 0]

    half = n // 2
    if len(malicious) < half or len(benign) < half:
        raise ValueError(
            f"not enough rows for a balanced sample of {n}: "
            f"{len(malicious)} malicious, {len(benign)} benign available"
        )

    picked = rng.sample(malicious, half) + rng.sample(benign, n - half)
    rng.shuffle(picked)
    return picked


def load_eval_sample(n: int = 50, seed: int = 0) -> list[dict]:
    """A balanced sample from the TEST split - never the guard's train rows."""
    rows = fetch_rows("core", "test", 942)
    return balanced_sample(rows, n, seed)
