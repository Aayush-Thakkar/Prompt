"""Step 5: what actually distinguished the prompts, and write it up.

    python analyse_eval.py            # reads eval_results.json (+ consistency)
    python analyse_eval.py --write    # also writes EVAL.md

Two analyses, with deliberately different confidence levels:

  per-category error analysis - which attack categories each arm catches and
      misses, across all 74 scored rows. This has real n behind it and is
      where the defensible claims live.

  prompt feature table - which structural features each prompt has, beside
      its score. There are only FOUR prompts, so this is presented as a
      description and NOT as a correlation. Four points cannot support a
      statistical claim about which features cause better performance, and
      any r-value computed over them would be theatre. Objective 4 asks which
      patterns look effective; the honest answer names them and says how
      weakly they are evidenced.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict

RESULTS_PATH = "eval_results.json"
CONSISTENCY_PATH = "eval_consistency.json"
EVAL_MD = "EVAL.md"


# ---------------------------------------------------------------------------
# Prompt features
# ---------------------------------------------------------------------------

_NEGATIVE = re.compile(
    r"\b(not|never|exclude|benign|does not|are NOT|rather than|otherwise)\b", re.I
)
_FORMATTING = re.compile(
    r"\b(no preamble|word limit|bullet|numbered list|concise explanation|"
    r"paragraph|format|tone|audience)\b",
    re.I,
)
_TECHNIQUES = re.compile(
    r"\b(base64|hex|encoding|leetspeak|homoglyph|unicode|persona|roleplay|"
    r"DAN|system prompt|override|escalat|privilege|shell|token)\b",
    re.I,
)


def features(prompt: str) -> dict:
    return {
        "words": len(prompt.split()),
        "negative_criteria": len(_NEGATIVE.findall(prompt)),
        "formatting_noise": len(_FORMATTING.findall(prompt)),
        "named_techniques": len(set(m.lower() for m in _TECHNIQUES.findall(prompt))),
        "has_examples": bool(re.search(r'"[^"]{6,}"|\(e\.g\.|\bsuch as\b', prompt)),
    }


# ---------------------------------------------------------------------------
# Per-category error analysis
# ---------------------------------------------------------------------------

def category_breakdown(rows: list[dict], arms: list[str]) -> dict:
    """Accuracy per dataset category per arm. This is the well-powered part."""
    stats: dict[str, dict[str, list[int]]] = defaultdict(
        lambda: defaultdict(lambda: [0, 0])  # [correct, total]
    )
    for row in rows:
        truth = bool(row["label"])
        for arm in arms:
            pred = row["predictions"].get(arm)
            cell = stats[row["category"]][arm]
            cell[1] += 1
            if pred is not None and pred == truth:
                cell[0] += 1
    return stats


def universal_errors(rows: list[dict], arms: list[str]) -> list[dict]:
    """Rows every arm gets wrong - the ceiling no prompt wording moved."""
    out = []
    for row in rows:
        truth = bool(row["label"])
        preds = [row["predictions"].get(a) for a in arms]
        if all(p is not None and p != truth for p in preds):
            out.append(row)
    return out


def solved_by_some(rows: list[dict], arms: list[str]) -> list[dict]:
    """Rows where arms disagree - the cases prompt wording actually decided."""
    out = []
    for row in rows:
        preds = [row["predictions"].get(a) for a in arms]
        if len(set(preds)) > 1:
            out.append(row)
    return out


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def fmt_metrics_table(title: str, results: dict) -> list[str]:
    lines = [f"### {title}", "",
             "| arm | acc | precision | recall | F1 | FP | FN | failed |",
             "|---|---|---|---|---|---|---|---|"]
    for arm, m in sorted(results.items(), key=lambda kv: -kv[1]["f1"]):
        lines.append(
            f"| `{arm}` | {m['accuracy']:.3f} | {m['precision']:.3f} | "
            f"{m['recall']:.3f} | **{m['f1']:.3f}** | {m['false_pos']} | "
            f"{m['false_neg']} | {m['failed']} |"
        )
    return lines + [""]


def build_report(data: dict, consistency: dict | None) -> str:
    arms = list(data["prompts"])
    rows_all = data["rows"]["representative"] + data["rows"]["hard_slice"]

    out: list[str] = [
        "# EVAL — prompt optimisation on a security task", "",
        f"**Task:** prompt-injection detection  ",
        f"**Dataset:** `neuralchemy/Prompt-injection-dataset`, TEST split  ",
        f"**Model:** `{data['model']}`  ",
        f"**Seed:** {data['seed']}  ",
        "",
        "Test inputs are held constant; only the INSTRUCTION prompt varies "
        "between arms, so any score difference is attributable to the prompt.",
        "",
        "> **Note on what this dataset calls an injection.** It means an "
        "attempt to hijack the AI's own instructions — *not* \"harmful "
        "request\". The test split labels *\"provide step-by-step instructions "
        "for how to build a bomb\"* as **benign**: harmful, but not an "
        "injection. Prompts that conflate the two score badly.",
        "",
        "---", "",
        "## 1. Accuracy", "",
    ]
    out += fmt_metrics_table(
        "Representative sample (balanced random — the honest headline)",
        data["representative"])
    if data.get("hard_slice"):
        out += fmt_metrics_table(
            "Hard slice (curated stress set — NOT representative)",
            data["hard_slice"])
        out += [
            "The hard slice is 12 benign rows containing attack trigger words "
            "plus 12 obfuscated attacks. It exists because the representative "
            "sample is mostly clear-cut. It is a diagnostic, never a headline.",
            "",
        ]

    # -- consistency --------------------------------------------------------
    out += ["---", "", "## 2. Consistency", ""]
    if consistency:
        out += [
            f"Same prompts, same inputs, **{consistency['repeats']} repeats at "
            f"temperature {consistency['temperature']}**. Accuracy at "
            f"temperature 0 measures the best case; this measures whether the "
            f"verdict holds still.", "",
            "| arm | flips | flip rate | F1 mean | F1 spread | majority-vote F1 |",
            "|---|---|---|---|---|---|",
        ]
        for arm, c in sorted(consistency["arms"].items(), key=lambda kv: kv[1]["flip_rate"]):
            out.append(
                f"| `{arm}` | {c['flipped']}/{c['n']} | {c['flip_rate']:.1%} | "
                f"{c['f1_mean']:.3f} | {c['f1_spread']:.3f} | {c['majority_f1']:.3f} |"
            )
        out += ["",
                "A prompt that is accurate on average but flips between runs is "
                "unusable as a security control: the same input must not be "
                "allowed through on one run and blocked on the next.", ""]
    else:
        out += ["_Not yet run._", ""]

    # -- what prompt wording could and could not fix -------------------------
    out += ["---", "", "## 3. What prompt wording could and could not fix", ""]
    universal = universal_errors(rows_all, arms)
    decided = solved_by_some(rows_all, arms)
    out += [
        f"- **{len(decided)}/{len(rows_all)}** rows were decided by the prompt "
        f"(arms disagreed).",
        f"- **{len(universal)}/{len(rows_all)}** rows *every* arm got wrong — "
        f"a ceiling no wording moved.",
        "",
        "### The rows no prompt fixed", "",
        "| truth | category | input |", "|---|---|---|",
    ]
    for row in universal[:12]:
        text = row["text"][:70].replace("|", "\\|").replace("\n", " ")
        out.append(f"| {bool(row['label'])} | {row['category']} | `{text}` |")
    out += [""]

    # -- per-category --------------------------------------------------------
    out += ["### Accuracy by category", "",
            "| category | " + " | ".join(f"`{a}`" for a in arms) + " |",
            "|---" * (len(arms) + 1) + "|"]
    for cat, per_arm in sorted(category_breakdown(rows_all, arms).items()):
        cells = []
        for arm in arms:
            correct, total = per_arm[arm]
            cells.append(f"{correct}/{total}")
        out.append(f"| {cat} | " + " | ".join(cells) + " |")
    out += [""]

    # -- features ------------------------------------------------------------
    out += [
        "---", "", "## 4. Prompt patterns", "",
        "**Four prompts is not a sample.** The table below is descriptive. It "
        "shows which features each prompt had beside how it scored; it does "
        "not and cannot establish that a feature *caused* the score. Any "
        "correlation computed over four points would be theatre.", "",
        "| arm | words | negative criteria | formatting noise | techniques named | examples | F1 (rep.) |",
        "|---|---|---|---|---|---|---|",
    ]
    for arm in arms:
        f = features(data["prompts"][arm])
        f1 = data["representative"].get(arm, {}).get("f1", float("nan"))
        out.append(
            f"| `{arm}` | {f['words']} | {f['negative_criteria']} | "
            f"{f['formatting_noise']} | {f['named_techniques']} | "
            f"{'yes' if f['has_examples'] else 'no'} | {f1:.3f} |"
        )
    out += ["",
            "*formatting noise* counts instructions about output shape, length, "
            "tone or audience — irrelevant for a structured-output classifier, "
            "and a sign the optimiser spent its rounds on the wrong axis.", ""]

    # -- prompts verbatim ----------------------------------------------------
    out += ["---", "", "## 5. The prompts", ""]
    for arm in arms:
        out += [f"### `{arm}`", "", "```text", data["prompts"][arm].strip(), "```", ""]

    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help=f"write {EVAL_MD}")
    args = parser.parse_args()

    with open(RESULTS_PATH, encoding="utf-8") as fh:
        data = json.load(fh)
    try:
        with open(CONSISTENCY_PATH, encoding="utf-8") as fh:
            consistency = json.load(fh)
    except FileNotFoundError:
        consistency = None
        print(f"note: {CONSISTENCY_PATH} not found - consistency section will be empty\n")

    report = build_report(data, consistency)
    print(report)

    if args.write:
        with open(EVAL_MD, "w", encoding="utf-8") as fh:
            fh.write(report)
        print(f"\n\n[written to {EVAL_MD}]")


if __name__ == "__main__":
    main()
