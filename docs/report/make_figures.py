"""Figures and numbers for §2 of the Milestone 4 report (DECISIONS #150). Reads only committed result files.

    python docs/report/make_figures.py      # quest env; writes docs/report/figures/*.png and docs/report/numbers.json
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
RUNS = REPO / "docs" / "live_runs"
FIG = HERE / "figures"
sys.path.insert(0, str(REPO / "backend"))
sys.path.insert(0, str(REPO / "backend" / "scripts"))

INK, MUTED, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
ACCENT, BASE = "#257de0", "#a8a8a8"  # the app's method in blue, comparisons in grey (identity is on the axis labels)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": INK, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.dpi": 300, "xtick.labelsize": 11, "ytick.labelsize": 12})


def harness_numbers() -> dict:
    rows = {r["arm"]: r for r in csv.DictReader((RUNS / "harness" / "harness_summary.csv").open())}
    from harness_eval import score_grounding

    g = score_grounding(RUNS / "harness" / "grounding.jsonl")
    dec = {r["method"]: r for r in csv.DictReader((RUNS / "harness" / "decline_summary.csv").open())}
    tags = {r["tag"]: r for r in csv.DictReader((RUNS / "harness" / "tag_agreement.csv").open())}
    return {"arms": rows, "grounding": {k: {kk: v[kk] for kk in ("cards", "claims", "supported_of_claims", "false_of_claims",
                                                                  "contradicted", "wrong")} for k, v in g.items()},
            "decline": dec, "tags": tags}


def learner_numbers() -> dict:
    d = json.loads((RUNS / "2026-12-10-learner-trials-summary.json").read_text())
    dc = d["direct_check"]
    return {"names": d["plain_names"], "direct": {"n": dc["n"], "means": dc["means"], "mean": dc["mean"], "diff": dc["diff"],
                                                   "diff_ci": dc["diff_ci"],
                                                   "p_holm": {k: v["p_holm"] for k, v in dc["paired"].items()}},
            "power_clean": {k: d["power_check"][k] for k in ("n", "mean", "means")},
            "power_drift": {k: d["power_check_drift"][k] for k in ("n", "mean", "means")},
            "split": d["split_ablation"], "weights": d["weight_sensitivity"]["equal"],
            "storm15": d["subset_check"]["conditions"]["storm"]}


def other_numbers() -> dict:
    sc = json.loads((RUNS / "scenarios" / "summary.json").read_text())
    j0 = json.loads((RUNS / "harness" / "j0" / "j0_summary.json").read_text())
    pc = json.loads((RUNS / "place_check" / "results.json").read_text())
    from place_check_eval import score as pc_score

    before = json.loads((RUNS / "place_check" / "results_before_fix.json").read_text())
    return {"scenarios": sc, "j0": {f: {k: v[k] for k in ("n", "agree_judge", "kappa_judge")} for f, v in j0["fields"].items() if v["n"]},
            "place": pc_score(pc["rows"]), "place_before": pc_score(before["rows"])["app"]}


def fig_harness(h: dict) -> None:
    arms = [("direct", "Direct prompt"), ("noresearch_raw", "No research"),
            ("harness_raw", "Before checks"), ("harness", "App harness")]
    gl = {"direct": h["grounding"]["direct"]["supported_of_claims"], "noresearch_raw": h["grounding"]["noresearch"]["supported_of_claims"],
          "harness_raw": None, "harness": h["grounding"]["harness"]["supported_of_claims"]}
    panels = [("Place on the map", lambda a: float(h["arms"][a]["found_rate"]), "higher is better"),
              ("Breaks a hard rule", lambda a: float(h["arms"][a]["violation_rate_rules"]), "lower is better"),
              ("Fact in a source", lambda a: gl[a], "higher is better")]
    fig, axs = plt.subplots(1, 3, figsize=(6.7, 2.5), sharey=True, gridspec_kw={"wspace": 0.15})
    ys = range(len(arms))
    for ax, (title, get, note) in zip(axs, panels):
        vals = [get(a) for a, _ in arms]
        for y, (a, _), v in zip(ys, arms, vals):
            if v is None:
                ax.text(0.03, y, "n/a", va="center", color=MUTED, fontsize=11)
                continue
            ax.barh(y, v, height=0.62, color=ACCENT if a == "harness" else BASE)
            ax.text(v + 0.03, y, f"{v:.0%}", va="center", color=INK, fontsize=11)
        ax.set_xlim(0, 1.35)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["0", "100%"])
        ax.set_title(title, fontsize=12, loc="left", color=INK)
        ax.set_xlabel(note, color=MUTED, fontsize=11)
        ax.grid(axis="x", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
    axs[0].set_yticks(list(ys))
    axs[0].set_yticklabels([lab for _, lab in arms])
    axs[0].invert_yaxis()
    fig.savefig(FIG / "fig1_harness.png", bbox_inches="tight")
    plt.close(fig)


ORDER = ["oracle", "fusion", "al_random", "al_thompson", "al_none", "bandit_pairs", "bandit", "al_entropy",
         "chain_of_thoughts", "fewshot", "llm_direct_flash", "static", "random"]
LABEL = {"oracle": "Oracle (true taste)", "fusion": "Fusion (bandit + AI)", "al_random": "Bandit, random probes",
         "al_thompson": "Bandit, Thompson", "al_none": "Bandit, no exploration", "bandit_pairs": "Bandit + pair likings",
         "bandit": "Bandit (UCB)", "al_entropy": "Bandit, entropy (default)", "chain_of_thoughts": "Chain-of-thought AI",
         "fewshot": "Few-shot AI", "llm_direct_flash": "Direct prompt, Gemini Flash", "static": "Static prior",
         "random": "Random board"}


def fig_learners(l: dict) -> None:
    d = l["direct"]
    fig, ax = plt.subplots(figsize=(6.7, 3.4))
    for y, k in enumerate(ORDER):
        lo, hi = sorted(-x for x in d["diff_ci"][k])  # learner minus direct prompting: right = better
        m = -d["diff"][k]
        ours = k in ("fusion", "al_random", "al_thompson", "al_none", "bandit_pairs", "bandit", "al_entropy")
        col = ACCENT if ours else (MUTED if k == "oracle" else BASE)
        ax.plot([lo, hi], [y, y], color=col, lw=2.2, solid_capstyle="round")
        ax.plot(m, y, "o", ms=8, color=col, mec=SURF, mew=1.5)
        ax.text(0.205, y, f"{d['means'][k]:.2f}", va="center", ha="right", fontsize=11, color=INK)
    ax.axvline(0, color=INK, lw=1)
    ax.text(0.003, -1.05, f"0 = direct prompt, Terra ({d['mean']:.2f})", fontsize=11, color=INK)
    ax.text(0.205, -1.05, "hit rate", fontsize=11, color=MUTED, ha="right")
    ax.set_xlim(-0.07, 0.21)
    ax.set_yticks(range(len(ORDER)))
    ax.set_yticklabels([LABEL[k] for k in ORDER])
    ax.invert_yaxis()
    ax.set_ylim(len(ORDER) - 0.4, -1.5)
    ax.set_xlabel("Hit rate minus direct prompting (paired, 95% CI)", fontsize=11)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    fig.savefig(FIG / "fig2_learners.png", bbox_inches="tight")
    plt.close(fig)


def fig_split(l: dict) -> None:
    s = l["split"]["al_entropy"]  # the default learner; the other 5 bandits are within 0.01 (Table/text)
    mets = [("Hit rate", s["hit_split"], s["hit_nosplit"], "{:.2f}"),
            ("Taste rank τ", s["tau_split"], s["tau_nosplit"], "{:.2f}"),
            ("Loves “avoided”", s["loves_avoided_split"], s["loves_avoided_nosplit"], "{:.0%}")]
    fig, axs = plt.subplots(1, 3, figsize=(6.7, 1.75), sharey=True, gridspec_kw={"wspace": 0.18})
    for ax, (title, a, b, fmt) in zip(axs, mets):
        for y, v, col in ((0, a, ACCENT), (1, b, BASE)):
            ax.barh(y, v, height=0.6, color=col)
            ax.text(v + 0.03, y, fmt.format(v), va="center", fontsize=11, color=INK)
        ax.set_xlim(0, 1.4)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["0", "1"])
        ax.set_title(title, fontsize=12, loc="left")
        ax.grid(axis="x", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
    axs[0].set_yticks([0, 1])
    axs[0].set_yticklabels(["Split (app)", "No split"])
    axs[0].invert_yaxis()
    fig.savefig(FIG / "fig3_split.png", bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    nums = {"harness": harness_numbers(), "learners": learner_numbers(), **other_numbers()}
    fig_harness(nums["harness"])
    fig_learners(nums["learners"])
    fig_split(nums["learners"])
    (HERE / "numbers.json").write_text(json.dumps(nums, indent=1, ensure_ascii=False, default=str))
    print("wrote", FIG, HERE / "numbers.json")


if __name__ == "__main__":
    main()
