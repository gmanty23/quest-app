"""Static figures for the report (LEARNER_TRIALS §6): matplotlib, PNG (300 dpi) + SVG, one colour per learner everywhere,
colour-blind-safe palette, plain learner names, every figure titled "simulation"."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .. import metrics as M
from ..runner import ORACLE
from ..trials import AI_CORE, AI_LEARNERS

# Okabe-Ito + greys: the same learner keeps its colour in every figure
COLOURS = {"bandit": "#0072B2", "al_none": "#56B4E9", "al_random": "#009E73", "al_entropy": "#E69F00",
           "al_thompson": "#CC79A7", "fewshot": "#D55E00", "chain_of_thoughts": "#882255", "static": "#999999",
           "random": "#444444", "passthrough": "#BBBBBB", ORACLE: "#000000", "bandit_pairs": "#117733", "fusion": "#AA4499",
           "llm_direct": "#661100", "llm_direct_flash": "#DDCC77"}
W = 6.8  # inches: report column width


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 100})
    return plt


def _save(fig, out: Path, name: str) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    paths = [out / f"{name}.png", out / f"{name}.svg"]
    fig.savefig(paths[0], dpi=300, bbox_inches="tight")
    fig.savefig(paths[1], bbox_inches="tight")
    import matplotlib.pyplot as plt

    plt.close(fig)
    return paths


def _name(s, lr):
    return s["plain_names"].get(lr, lr)


def _by(recs, cond):
    out: dict[str, list[dict]] = {}
    for r in recs:
        if r["condition"] == cond:
            out.setdefault(r["learner"], []).append(r)
    return out


def _band(rows: list[list[float | None]]):
    n = max(len(x) for x in rows)
    mean, lo, hi = [], [], []
    for i in range(n):
        v = np.array([x[i] for x in rows if i < len(x) and x[i] is not None], dtype=float)
        if len(v) == 0:
            mean.append(np.nan), lo.append(np.nan), hi.append(np.nan)
            continue
        m, se = v.mean(), v.std(ddof=1) / np.sqrt(len(v)) if len(v) > 1 else 0.0
        mean.append(m), lo.append(max(0.0, m - 1.96 * se)), hi.append(m + 1.96 * se)
    return np.arange(1, n + 1), np.array(mean), np.array(lo), np.array(hi)


def all_figures(s: dict, recs: list[dict], out: Path) -> list[Path]:
    plt = _plt()
    paths: list[Path] = []
    recs = [r for r in recs if not r.get("mock")]  # mock AI-learner runs are pipeline checks: not drawn
    clean, drift = _by(recs, "clean"), _by(recs, "drift")
    T, v = s["trials"], s["verdict"]

    if clean:  # F1 learning curves: F1 on the full population (free learners), F1b on the AI learners' subset (everyone)
        core = [{(r["traveller"], r["seed"]) for r in clean.get(lr, [])} for lr in AI_CORE if clean.get(lr)]
        ai_played = set.intersection(*core) if core else set()  # the archetype trips every main-run AI learner played
        views = [("F1_learning_curves", "F1 Learning curves, clean League, all travellers (simulation)",
                  {lr: rs for lr, rs in clean.items() if lr not in AI_LEARNERS})]
        if ai_played:
            views.append(("F1b_learning_curves_ai_subset",
                          f"F1b Same {len(ai_played)} trips for every learner (the AI learners' subset)",
                          {lr: [r for r in rs if (r["traveller"], r["seed"]) in ai_played] for lr, rs in clean.items()
                           if len([r for r in rs if (r["traveller"], r["seed"]) in ai_played]) >= 0.5 * len(ai_played)}))
        for fname, title, data in views:
            fig, ax = plt.subplots(figsize=(W, 3))
            for lr, rs in data.items():
                if not rs:
                    continue
                x, m, lo, hi = _band([M.per_round_hits(r) for r in rs])
                ax.plot(x, m, color=COLOURS.get(lr), lw=1.4, label=_name(s, lr), ls="--" if lr in (ORACLE, "random") else "-")
                ax.fill_between(x, lo, np.minimum(hi, 1.0), color=COLOURS.get(lr), alpha=0.08, lw=0)
            ax.axvspan(0.5, M.COLD + 0.5, color="#eeeeee", zorder=0)
            ax.set(xlabel="round (board)", ylabel="exploit hit rate", title=title, ylim=(0, 1.02))
            ax.legend(ncol=4, fontsize=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.18))
            paths += _save(fig, out, fname)

        oracle = {(r["traveller"], r["seed"]): r for r in clean.get(ORACLE, [])}  # F2 cumulative regret
        fig, ax = plt.subplots(figsize=(W, 3))
        for lr, rs in clean.items():
            if lr == ORACLE:
                continue
            rows = [M.regret_curve(r, oracle[(r["traveller"], r["seed"])]) for r in rs if (r["traveller"], r["seed"]) in oracle]
            if rows:
                x, m, lo, hi = _band(rows)
                ax.plot(x, m, color=COLOURS.get(lr), lw=1.4, label=_name(s, lr))
        ax.set(xlabel="round", ylabel="cumulative regret vs oracle (expected accepts)", title="F2 Cumulative regret (simulation)")
        ax.legend(ncol=4, fontsize=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.18))
        paths += _save(fig, out, "F2_regret")

        fig, ax = plt.subplots(figsize=(3.4, 3.4))  # F3 reliability
        ax.plot([0, 1], [0, 1], color="#cccccc", lw=1)
        for lr, rs in clean.items():
            n, y = M.calibration_bins(rs)
            xs = [(i + 0.5) / 10 for i in range(10) if n[i] >= 20]
            ys = [y[i] / n[i] for i in range(10) if n[i] >= 20]
            if len(xs) >= 2:
                ax.plot(xs, ys, "o-", ms=3, color=COLOURS.get(lr), lw=1, label=_name(s, lr))
        ax.set(xlabel="fit estimate (bin centre)", ylabel="observed accept rate", title="F3 Calibration (simulation)")
        ax.legend(fontsize=5, frameon=False)
        paths += _save(fig, out, "F3_calibration")

        fig, ax = plt.subplots(figsize=(W, 3))  # F4 Kaplan-Meier "still undiscovered"
        for lr, rs in clean.items():
            d = [M.discovery_round(r) for r in rs]
            d = np.array([x for x in d if x is not None])
            if len(d) == 0:
                continue
            R = len(rs[0]["rounds"])
            ts = np.arange(0, R + 1)
            surv = [(d > t).mean() for t in ts]
            ax.step(ts, surv, where="post", color=COLOURS.get(lr), lw=1.3, label=_name(s, lr))
        ax.set(xlabel="round", ylabel="share of secret loves still undiscovered", title="F4 Hidden Treasure Hunt (simulation)",
               xlim=(0, 12))
        ax.legend(ncol=4, fontsize=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.18))
        paths += _save(fig, out, "F4_treasure_km")

        if "L1" in T and "L2" in T:  # F5 exploration vs exploitation
            fig, ax = plt.subplots(figsize=(3.6, 3.2))
            for lr in T["L1"]:
                if lr in T["L2"]:
                    x, y = T["L2"][lr]["mean"], T["L1"][lr]["mean"]
                    if x is not None and y is not None:
                        ax.scatter(x, y, color=COLOURS.get(lr), s=22)
                        ax.annotate(_name(s, lr), (x, y), fontsize=5, xytext=(3, 2), textcoords="offset points")
            ax.set(xlabel="rounds to discover a secret love (lower = better)", ylabel="exploit hit rate r6-25",
                   title="F5 Exploration vs exploitation (simulation)")
            paths += _save(fig, out, "F5_explore_exploit")

    if drift:  # F6 hit rate around the switch
        fig, ax = plt.subplots(figsize=(W, 3))
        sw = next((r["drift_round"] for rs in drift.values() for r in rs if r.get("drift_round")), 12)
        for lr, rs in drift.items():
            rows = []
            for r in rs:
                h = M.per_round_hits(r)
                rows.append([np.nanmean([x for x in h[max(0, i - 2):i + 1] if x is not None] or [np.nan]) for i in range(len(h))])
            x, m, lo, hi = _band(rows)
            sel = x >= 6
            ax.plot(x[sel], m[sel], color=COLOURS.get(lr), lw=1.3, label=_name(s, lr))
            rec = T.get("L3", {}).get(lr, {}).get("mean")
            if rec is not None and rec <= M.RECOVERY_MAX:
                ax.plot(sw + rec, np.interp(sw + rec, x, m), "v", color=COLOURS.get(lr), ms=4)
        ax.axvline(sw, color="#888888", lw=0.8, ls=":")
        ax.set(xlabel="round", ylabel="exploit hit rate (3-round rolling)", title="F6 Plot Twist: taste switch at round 12 (simulation)",
               ylim=(0, 1.02))
        ax.legend(ncol=4, fontsize=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.18))
        paths += _save(fig, out, "F6_plot_twist")

    if "L4" in T:  # F7 heatmap + F8 noise degradation
        L4 = T["L4"]
        conds = sorted({c for row in L4.values() for c in row["hit"]})
        lrs = [lr for lr in L4 if lr != ORACLE]
        mat = np.array([[L4[lr]["per_condition"].get(c, np.nan) for c in conds] for lr in lrs], dtype=float)
        fig, ax = plt.subplots(figsize=(W, 0.3 * len(lrs) + 1))
        im = ax.imshow(mat, cmap="Blues", vmin=0, vmax=100, aspect="auto")
        ax.set_xticks(range(len(conds)), conds, rotation=30, ha="right")
        ax.set_yticks(range(len(lrs)), [_name(s, lr) for lr in lrs])
        for i in range(len(lrs)):
            for j in range(len(conds)):
                if not np.isnan(mat[i, j]):
                    ax.text(j, i, f"{mat[i, j]:.0f}", ha="center", va="center", fontsize=6,
                            color="white" if mat[i, j] > 60 else "black")
        fig.colorbar(im, ax=ax, label="score (0 = random, 100 = oracle)")
        ax.set_title("F7 Stress Lab (simulation)")
        paths += _save(fig, out, "F7_stress_heatmap")
        fig, ax = plt.subplots(figsize=(3.6, 3))
        clean_hit = {lr: T["L1"][lr]["mean"] for lr in T.get("L1", {})}
        for lr in L4:
            xs, ys = [0.0], [clean_hit.get(lr)]
            for e in (0.1, 0.2, 0.4):
                xs.append(e), ys.append(L4[lr]["hit"].get(f"noise_{e}"))
            pts = [(a, b) for a, b in zip(xs, ys) if b is not None]
            if len(pts) >= 2:
                ax.plot(*zip(*pts), "o-", ms=3, color=COLOURS.get(lr), lw=1, label=_name(s, lr))
        ax.set(xlabel="answer noise ε", ylabel="exploit hit rate", title="F8 Degradation over noise (simulation)")
        ax.legend(fontsize=5, frameon=False)
        paths += _save(fig, out, "F8_noise")

    if "L5" in T:  # F9 Mirror τ
        L5 = {lr: r for lr, r in T["L5"].items() if r["mean"] is not None}
        order = sorted(L5, key=lambda lr: L5[lr]["mean"])
        fig, ax = plt.subplots(figsize=(3.6, 0.28 * len(order) + 0.8))
        for i, lr in enumerate(order):
            r = L5[lr]
            ax.errorbar(r["mean"], i, xerr=[[r["mean"] - r["lo"]], [r["hi"] - r["mean"]]], fmt="o", ms=3, color=COLOURS.get(lr))
        ax.set_yticks(range(len(order)), [_name(s, lr) for lr in order])
        ax.axvline(0, color="#cccccc", lw=0.8)
        ax.set(xlabel="Kendall τ, learned vs true interest ranking", title="F9 Mirror Test (simulation)")
        paths += _save(fig, out, "F9_mirror")

    if "L6" in T:  # F10 Method Actor (overall; per backstory in the dashboard)
        L6 = T["L6"]
        order = sorted(L6, key=lambda lr: L6[lr]["mean"] or 0)
        fig, ax = plt.subplots(figsize=(3.6, 0.35 * len(order) + 0.8))
        for i, lr in enumerate(order):
            r = L6[lr]
            ax.barh(i, r["mean"] or 0, color=COLOURS.get(lr))
            ax.errorbar(r["mean"] or 0, i, xerr=[[(r["mean"] or 0) - (r["lo"] or 0)], [(r["hi"] or 0) - (r["mean"] or 0)]],
                        fmt="none", color="black", lw=0.8)
        ax.set_yticks(range(len(order)), [_name(s, lr) for lr in order])
        ax.set(xlabel="exploit accept rate, boards 4-10", title="F10 Method Actor (LLM travellers)")
        paths += _save(fig, out, "F10_actor")

    if v.get("totals"):  # F13 Pareto, F14 P(win), F16 scoreboard
        P = T.get("P", {})
        fig, ax = plt.subplots(figsize=(3.6, 3))
        pts = [(P.get(lr, {}).get("cost", 0.0), v["totals"][lr], lr) for lr in v["totals"]]
        for c, tot, lr in pts:
            front = not any(c2 <= c and t2 >= tot and (c2, t2) != (c, tot) for c2, t2, _ in pts)
            ax.scatter(c, tot, color=COLOURS.get(lr), s=26 if front else 12, edgecolor="black" if front else "none")
            ax.annotate(_name(s, lr), (c, tot), fontsize=5, xytext=(3, 2), textcoords="offset points")
        ax.set(xlabel="$ per board", ylabel="weighted total (0-100)", title="F13 Quality vs cost (front outlined)")
        paths += _save(fig, out, "F13_pareto")
        if v.get("p_win"):
            fig, ax = plt.subplots(figsize=(3.6, 0.3 * len(v["p_win"]) + 0.8))
            order = sorted(v["p_win"], key=lambda lr: v["p_win"][lr])
            ax.barh(range(len(order)), [v["p_win"][lr] for lr in order], color=[COLOURS.get(lr) for lr in order])
            ax.set_yticks(range(len(order)), [_name(s, lr) for lr in order])
            ax.axvline(0.6, color="#888888", ls=":", lw=0.8)
            ax.set(xlabel="P(win) under Dirichlet weight resampling", title="F14 How sure is the winner?")
            paths += _save(fig, out, "F14_pwin")
        trials = list(v["weights"])
        lrs = sorted(v["totals"], key=lambda lr: -v["totals"][lr])
        mat = np.array([[v["scores"].get(lr, {}).get(t, np.nan) for t in trials] + [v["totals"][lr]] for lr in lrs], dtype=float)
        fig, ax = plt.subplots(figsize=(W, 0.3 * len(lrs) + 1))
        ax.imshow(mat, cmap="Blues", vmin=0, vmax=100, aspect="auto")
        ax.set_xticks(range(len(trials) + 1), trials + ["Total"])
        ax.set_yticks(range(len(lrs)), [_name(s, lr) for lr in lrs])
        for i in range(len(lrs)):
            for j in range(len(trials) + 1):
                if not np.isnan(mat[i, j]):
                    ax.text(j, i, f"{abs(mat[i, j]) if round(mat[i, j]) == 0 else mat[i, j]:.0f}", ha="center", va="center", fontsize=6,
                            color="white" if mat[i, j] > 60 else "black")
        ax.set_title("F16 Scoreboard (weights: " + ", ".join(f"{t} {v['weights'][t]:g}" for t in trials) + ")")
        paths += _save(fig, out, "F16_scoreboard")

    ab = s.get("split_ablation") or {}
    if ab:  # F17 ablation of the situational / taste split
        order = sorted(ab, key=lambda lr: -(ab[lr]["hit_split"] or 0))
        fig, ax = plt.subplots(figsize=(W, 2.6))
        x = np.arange(len(order))
        ax.bar(x - 0.2, [ab[lr]["hit_split"] or 0 for lr in order], 0.4, color="#4477AA", label="split (the app)")
        ax.bar(x + 0.2, [ab[lr]["hit_nosplit"] or 0 for lr in order], 0.4, color="#CC6677", label="no split (ablation)")
        ax.set_xticks(x, [_name(s, lr) for lr in order], rotation=25, ha="right", fontsize=6)
        lo = min(min(ab[lr]["hit_split"] or 1, ab[lr]["hit_nosplit"] or 1) for lr in order)
        ax.set(ylabel="exploit hit rate, rounds 6+", ylim=(max(0, lo - 0.1), 1.0),
               title="F17 Ablation: situational declines taught as dislikes (storm, simulation)")
        ax.legend(fontsize=6, frameon=False)
        paths += _save(fig, out, "F17_split_ablation")

    pc = s.get("power_check") or {}
    if pc.get("diff"):  # F18 power check: winner − learner with 95 % CI
        order = sorted((lr for lr in pc["diff"] if lr != ORACLE), key=lambda lr: pc["diff"][lr])
        fig, ax = plt.subplots(figsize=(3.8, 0.28 * len(order) + 0.9))
        for i, lr in enumerate(order):
            lo, hi = pc["diff_ci"][lr]
            ax.errorbar(pc["diff"][lr], i, xerr=[[pc["diff"][lr] - lo], [hi - pc["diff"][lr]]], fmt="o", ms=3,
                        color=COLOURS.get(lr))
        ax.axvline(0, color="#888888", lw=0.8, ls=":")
        ax.set_yticks(range(len(order)), [_name(s, lr) for lr in order], fontsize=6)
        ax.set(xlabel=f"{_name(s, pc['learner'])} − learner, hit rate (95 % CI)",
               title=f"F18 Power check: {pc['n']} trips (simulation)")
        paths += _save(fig, out, "F18_power")

    f = s.get("friedman_l1", {})
    if f.get("ok"):  # F15 critical-difference diagram
        ranks = f["avg_rank"]
        order = sorted(ranks, key=lambda lr: ranks[lr])
        k = len(order)
        fig, ax = plt.subplots(figsize=(W, 1.2 + 0.15 * k))
        ax.set_xlim(0.5, k + 0.5)
        ax.set_ylim(0, k + 1)
        ax.invert_xaxis()
        ax.axhline(k + 0.5, color="black", lw=0.8)
        for i, lr in enumerate(order):
            y = k - i
            ax.plot([ranks[lr], ranks[lr]], [y, k + 0.5], color=COLOURS.get(lr), lw=0.8)
            ax.text(ranks[lr], y - 0.1, f"{_name(s, lr)} ({ranks[lr]:.2f})", fontsize=6, ha="center", va="top")
        groups, i = [], 0
        while i < k:  # bars join learners within one CD of each other
            j = i
            while j + 1 < k and ranks[order[j + 1]] - ranks[order[i]] < f["cd"]:
                j += 1
            if j > i and not any(a <= i and j <= b for a, b in groups):
                groups.append((i, j))
            i += 1
        for gi, (a, b) in enumerate(groups):
            ax.plot([ranks[order[a]], ranks[order[b]]], [k + 0.75 + 0.12 * gi] * 2, color="black", lw=2)
        ax.plot([1, 1 + f["cd"]], [0.3, 0.3], color="black", lw=1)
        ax.text(1 + f["cd"] / 2, 0.45, f"CD = {f['cd']:.2f}", fontsize=6, ha="center")
        ax.axis("off")
        ax.set_title(f"F15 Critical difference, League (Friedman p = {f['p']:.2g}, {f['n_blocks']} travellers)")
        paths += _save(fig, out, "F15_cd")
    return paths
