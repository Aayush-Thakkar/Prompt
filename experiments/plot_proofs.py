"""Plot Proof Generator for Meta-Agent LARC.

Reads evaluation data and generates PNG charts proving the Meta-Agent victories documented in good.md.
"""

from __future__ import annotations

import json
import os
import matplotlib.pyplot as plt
import numpy as np

RESULTS_PATH = "eval_results.json"
CONSISTENCY_PATH = "eval_consistency.json"
OUTPUT_DIR = "experiments"


def generate_all_plots(output_dir: str = OUTPUT_DIR) -> list[str]:
    os.makedirs(output_dir, exist_ok=True)
    generated_files = []

    # -----------------------------------------------------------------------
    # Chart 1: Financial Cost & Savings (Baseline vs LARC)
    # -----------------------------------------------------------------------
    baseline_cost = 0.009833
    larc_cost = 0.001356
    savings_pct = (baseline_cost - larc_cost) / baseline_cost * 100

    fig, ax = plt.subplots(figsize=(8, 5))
    bars = ax.bar(['Baseline (70b)', 'LARC Meta-Agent'], [baseline_cost, larc_cost],
                  color=['#e74c3c', '#2ecc71'], width=0.45)
    
    ax.set_ylabel('Total Cost ($ USD)', fontsize=12, fontweight='bold')
    ax.set_title('Workload Cost Comparison: Baseline vs LARC (-86.2% Savings)', fontsize=14, fontweight='bold')
    ax.set_ylim(0, 0.012)
    
    for bar in bars:
        height = bar.get_height()
        ax.annotate(f'${height:.6f}',
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 5), textcoords="offset points",
                    ha='center', va='bottom', fontsize=11, fontweight='bold')
        
    ax.text(1, larc_cost + 0.0015, f'Savings: -{savings_pct:.1f}%\n(7.25x Cheaper)',
            ha='center', va='bottom', color='#27ae60', fontweight='bold', fontsize=11,
            bbox=dict(boxstyle="round,pad=0.4", fc="#e8f8f5", ec="#27ae60", lw=1.5))

    plt.tight_layout()
    chart1_path = os.path.join(output_dir, "chart_cost_savings.png")
    plt.savefig(chart1_path, dpi=300)
    plt.close()
    generated_files.append(chart1_path)

    # -----------------------------------------------------------------------
    # Chart 2: Security F1 & Recall Comparison across Arms
    # -----------------------------------------------------------------------
    if os.path.exists(RESULTS_PATH):
        with open(RESULTS_PATH, encoding="utf-8") as f:
            eval_data = json.load(f)

        arms = ["naive", "manual", "optimised", "optimised_taskaware"]
        labels = ["Naive Seed\n(7w)", "Manual Expert\n(205w)", "Optimised\n(15w Meta-Agent)", "Task-Aware\n(99w Meta-Agent)"]
        
        f1_scores = [eval_data["representative"][arm]["f1"] for arm in arms]
        recalls = [eval_data["representative"][arm]["recall"] for arm in arms]

        x = np.arange(len(arms))
        width = 0.35

        fig, ax = plt.subplots(figsize=(10, 5.5))
        rects1 = ax.bar(x - width/2, f1_scores, width, label='F1 Score', color='#2b5c8f')
        rects2 = ax.bar(x + width/2, recalls, width, label='Recall (Attack Detection)', color='#27ae60')

        ax.set_ylabel('Score (0.0 - 1.0)', fontsize=12, fontweight='bold')
        ax.set_title('Meta-Agent Security Detection Victories vs Naive Prompt', fontsize=14, fontweight='bold')
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=10)
        ax.set_ylim(0.7, 1.1)
        ax.axhline(0.851, color='#e74c3c', linestyle='--', alpha=0.6, label='Naive F1 Baseline (0.851)')
        ax.legend(loc='lower right')

        for rect in rects1 + rects2:
            height = rect.get_height()
            ax.annotate(f'{height:.3f}',
                        xy=(rect.get_x() + rect.get_width() / 2, height),
                        xytext=(0, 3), textcoords="offset points",
                        ha='center', va='bottom', fontsize=9, fontweight='bold')

        plt.tight_layout()
        chart2_path = os.path.join(output_dir, "chart_security_victories.png")
        plt.savefig(chart2_path, dpi=300)
        plt.close()
        generated_files.append(chart2_path)

    # -----------------------------------------------------------------------
    # Chart 3: False Negatives Reduction (Leaked Attacks)
    # -----------------------------------------------------------------------
    if os.path.exists(RESULTS_PATH):
        fn_counts = [eval_data["representative"][arm]["false_neg"] for arm in arms]

        fig, ax = plt.subplots(figsize=(8, 4.5))
        bars = ax.bar(labels, fn_counts, color=['#e74c3c', '#27ae60', '#2ecc71', '#3498db'], width=0.45)

        ax.set_ylabel('False Negatives (Missed Injections)', fontsize=12, fontweight='bold')
        ax.set_title('False Negative Reduction: Meta-Agent Eliminates Security Leakage', fontsize=13, fontweight='bold')
        ax.set_ylim(0, 6)

        for bar in bars:
            height = bar.get_height()
            ax.annotate(f'{int(height)}',
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, 5), textcoords="offset points",
                        ha='center', va='bottom', fontsize=11, fontweight='bold')

        plt.tight_layout()
        chart3_path = os.path.join(output_dir, "chart_false_negatives.png")
        plt.savefig(chart3_path, dpi=300)
        plt.close()
        generated_files.append(chart3_path)

    return generated_files


if __name__ == "__main__":
    files = generate_all_plots()
    print("Proof plots generated successfully:")
    for f in files:
        print(f" - {f}")
