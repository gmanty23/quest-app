"""Statistics for the verdict (docs/LEARNER_TRIALS.md §4-§5): bootstrap CIs over travellers, paired Wilcoxon + Holm,
Friedman + Nemenyi critical difference, Dirichlet weight resampling (P(win)). Seeded, so reports are reproducible."""
from __future__ import annotations

import math

import numpy as np

B = 2000
SEED = 20261216
# Nemenyi q_0.05 for k = 2..10 learners (Demšar 2006, Table 5)
Q05 = {2: 1.960, 3: 2.343, 4: 2.569, 5: 2.728, 6: 2.850, 7: 2.949, 8: 3.031, 9: 3.102, 10: 3.164, 11: 3.219, 12: 3.268}


def mean_ci(values, b: int = B, seed: int = SEED) -> tuple[float, float, float]:
    """Mean and 95 % bootstrap interval (percentile) over the given per-traveller values."""
    x = np.asarray([v for v in values if v is not None], dtype=float)
    if len(x) == 0:
        return (math.nan, math.nan, math.nan)
    if len(x) == 1:
        return (float(x[0]), float(x[0]), float(x[0]))
    rng = np.random.default_rng(seed)
    means = x[rng.integers(0, len(x), size=(b, len(x)))].mean(axis=1)
    return (float(x.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5)))


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m, out, run = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def wilcoxon_vs(best: dict[str, float], others: dict[str, dict[str, float]]) -> dict[str, dict]:
    """Paired Wilcoxon signed-rank of each learner against `best` on shared travellers, Holm-corrected, with the
    matched-pairs rank-biserial r as effect size."""
    from scipy.stats import wilcoxon

    raw, eff, n = {}, {}, {}
    for name, vals in others.items():
        common = [t for t in best if t in vals]
        d = np.array([best[t] - vals[t] for t in common])
        d = d[d != 0]
        n[name] = len(common)
        if len(d) < 5:
            raw[name], eff[name] = 1.0, 0.0
            continue
        raw[name] = float(wilcoxon(d).pvalue)
        ranks = np.argsort(np.argsort(np.abs(d))) + 1
        eff[name] = float((ranks[d > 0].sum() - ranks[d < 0].sum()) / ranks.sum())
    adj = holm(raw)
    return {k: {"p": raw[k], "p_holm": adj[k], "r_rb": eff[k], "n": n[k]} for k in raw}


def friedman_nemenyi(table: dict[str, dict[str, float]]) -> dict:
    """Friedman test with travellers as blocks (only travellers every learner has) and average ranks + Nemenyi CD."""
    from scipy.stats import friedmanchisquare, rankdata

    learners = sorted(table)
    blocks = sorted(set.intersection(*[set(v) for v in table.values()])) if table else []
    k, n = len(learners), len(blocks)
    if k < 3 or n < 5:
        return {"ok": False, "reason": f"needs >= 3 learners and >= 5 shared travellers (have {k}, {n})"}
    m = np.array([[table[lr][b] for lr in learners] for b in blocks])  # higher = better
    ranks = np.array([rankdata(-row) for row in m])  # rank 1 = best
    avg = ranks.mean(axis=0)
    stat, p = friedmanchisquare(*[m[:, j] for j in range(k)])
    cd = Q05.get(k, 3.3) * math.sqrt(k * (k + 1) / (6.0 * n))
    return {"ok": True, "learners": learners, "avg_rank": {lr: float(a) for lr, a in zip(learners, avg)},
            "chi2": float(stat), "p": float(p), "cd": float(cd), "n_blocks": n}


def p_win(scores: dict[str, dict[str, float]], weights: dict[str, float], draws: int = 10000,
          concentration: float = 20.0, seed: int = SEED) -> dict[str, float]:
    """P(win) under Dirichlet weight resampling centred on `weights` (α = concentration · w). `scores` is
    {learner: {trial: score 0-100}}; a missing trial score counts as 0 for that learner."""
    trials = [t for t in weights if weights[t] > 0]
    if not trials or not scores:
        return {}
    w0 = np.array([weights[t] for t in trials], dtype=float)
    w0 = w0 / w0.sum()
    rng = np.random.default_rng(seed)
    W = rng.dirichlet(concentration * w0, size=draws)  # α₀ = 20: each weight typically moves by about ±40-50 %
    learners = sorted(scores)
    S = np.array([[scores[lr].get(t, 0.0) for t in trials] for lr in learners])
    totals = W @ S.T
    wins = np.bincount(totals.argmax(axis=1), minlength=len(learners))
    return {lr: float(w) / draws for lr, w in zip(learners, wins)}
