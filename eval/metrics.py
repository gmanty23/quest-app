"""Per-episode metrics over the runner's compact records (docs/LEARNER_TRIALS.md §3). Pure functions; unit-tested.

Every value is per episode; `per_traveller` averages the seeds of a traveller first (the unit of analysis, §5).
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

COLD = 5  # rounds 1-5 are the cold start; the League's primary metric uses rounds 6+
RECOVERY_SHARE = 0.8
RECOVERY_MAX = 18  # more rounds than this after the switch = did not recover (censored at RECOVERY_MAX + 1)
ROLL = 3  # rolling window for the noisy per-round hit rate


def _rate(rows, acc: str, ans: str) -> float | None:
    a, n = sum(r[acc] for r in rows), sum(r[ans] for r in rows)
    return a / n if n else None


def hit_rate(rec: dict, start: int = COLD + 1, end: int | None = None) -> float | None:
    """Accepted exploit cards / answered exploit cards (taste answers only) in rounds start..end."""
    rows = [r for r in rec["rounds"] if r["r"] >= start and (end is None or r["r"] <= end)]
    return _rate(rows, "ex_acc", "ex_ans")


def cold_start(rec: dict) -> float | None:
    return hit_rate(rec, 1, COLD)


def board_accept(rec: dict, start: int = COLD + 1) -> float | None:
    rows = [r for r in rec["rounds"] if r["r"] >= start]
    a = sum(r["ex_acc"] + r["pr_acc"] for r in rows)
    n = sum(r["ex_ans"] + r["pr_ans"] for r in rows)
    return a / n if n else None


EXPLOIT_CARDS = 3  # config.BOARD_EXPLOIT: regret is per board of 3 exploit cards


def exploit_quality(row: dict) -> float:
    """Expected accepts of a board's exploit cards, normalised to 3 cards: 3 × mean p* per exploit card. A board can
    carry more than 3 exploit-labelled cards (fillers when the probe pool is short, `select_exploit_probe`), so the raw
    sum `ex_pstar` is not comparable between learners (the 9 Dec report summed it: fusion's regret looked negative,
    DECISIONS #143)."""
    return EXPLOIT_CARDS * row["ex_pstar"] / row["ex_n"] if row.get("ex_n") else 0.0


def regret(rec: dict, oracle: dict) -> float:
    """Σ over rounds of (oracle's − this learner's exploit quality): expected accepts lost to the oracle, per 3 cards."""
    o = {r["r"]: exploit_quality(r) for r in oracle["rounds"]}
    return float(sum(o.get(r["r"], 0.0) - exploit_quality(r) for r in rec["rounds"]))


def regret_curve(rec: dict, oracle: dict) -> list[float]:
    o = {r["r"]: exploit_quality(r) for r in oracle["rounds"]}
    return list(np.cumsum([o.get(r["r"], 0.0) - exploit_quality(r) for r in rec["rounds"]]))


def brier(rec: dict) -> float | None:
    n = sum(r["n_cal"] for r in rec["rounds"])
    return sum(r["brier"] for r in rec["rounds"]) / n if n else None


def logloss(rec: dict) -> float | None:
    n = sum(r["n_cal"] for r in rec["rounds"])
    return sum(r["logloss"] for r in rec["rounds"]) / n if n else None


def ndcg(rec: dict) -> float | None:
    vals = [r["ndcg"] for r in rec["rounds"] if r.get("ndcg") is not None]
    return float(np.mean(vals)) if vals else None


def coverage(rec: dict) -> int:
    return len({t for r in rec["rounds"] for t in r["themes"]})


def discovery_round(rec: dict) -> float | None:
    """Round of the first accepted card about a secret love; censored at R + 1. None = the traveller has no secret."""
    if not rec.get("secret"):
        return None
    first = min(rec["secret_accept"].values(), default=None)
    return float(first) if first is not None else float(len(rec["rounds"]) + 1)


def discovered_by(rec: dict, k: int = 15) -> float | None:
    d = discovery_round(rec)
    return None if d is None else float(d <= k)


def promotion_round(rec: dict) -> float | None:
    """First round a secret love became active (bandit family only can do this); censored at R + 1."""
    if not rec.get("secret"):
        return None
    first = min(rec["secret_active"].values(), default=None)
    return float(first) if first is not None else float(len(rec["rounds"]) + 1)


def probe_waste(rec: dict) -> float | None:
    return _rate(rec["rounds"], "pr_waste", "pr_n")


def per_round_hits(rec: dict) -> list[float | None]:
    return [r["ex_acc"] / r["ex_ans"] if r["ex_ans"] else None for r in rec["rounds"]]


def recovery_time(rec: dict) -> float | None:
    """Rounds after the taste switch until the rolling 3-round exploit hit rate is back to 80 % of the 6 rounds before."""
    sw = rec.get("drift_round")
    if not sw:
        return None
    pre = hit_rate(rec, sw - 6, sw - 1)
    if not pre:
        return None
    rows = {r["r"]: r for r in rec["rounds"]}
    last = max(rows)
    for k in range(0, RECOVERY_MAX + 1):
        win = [rows[x] for x in range(sw + k, sw + k + ROLL) if x in rows]
        if len(win) < ROLL or sw + k + ROLL - 1 > last:
            break
        h = _rate(win, "ex_acc", "ex_ans")
        if h is not None and h >= RECOVERY_SHARE * pre:
            return float(k)
    return float(RECOVERY_MAX + 1)


def area_after_switch(rec: dict, oracle: dict) -> float | None:
    sw = rec.get("drift_round")
    if not sw:
        return None
    o = {r["r"]: exploit_quality(r) for r in oracle["rounds"]}
    rows = [r for r in rec["rounds"] if r["r"] >= sw]
    return float(np.mean([o.get(r["r"], 0.0) - exploit_quality(r) for r in rows])) if rows else None


def invariance(rec: dict) -> float | None:
    """Mean |Δθ| caused by one situational decline (must be 0)."""
    n = rec.get("situational_n", 0)
    return rec["situational_dtheta"] / n if n else None


def kendall_tau(a: list[float], b: list[float]) -> float:
    """Kendall τ-b; 0 when either side is constant (no ranking at all)."""
    from scipy.stats import kendalltau

    if len(a) < 2 or len(set(a)) == 1 or len(set(b)) == 1:
        return 0.0
    t = kendalltau(a, b).statistic
    return 0.0 if t is None or math.isnan(t) else float(t)


def mirror_tau(rec: dict) -> float | None:
    m, truth = rec.get("mirror") or {}, rec.get("true_end") or {}
    ids = [b for b in m if b in truth]
    if len(ids) < 3:
        return None
    return kendall_tau([m[b] for b in ids], [truth[b] for b in ids])


def cost_per_board(rec: dict) -> float:
    return float(np.mean([r["cost"] for r in rec["rounds"]])) if rec["rounds"] else 0.0


def latencies(rec: dict) -> list[float]:
    return [r["lat"] for r in rec["rounds"]]


def failure_rate(rec: dict) -> float:
    """Share of boards where the learner returned no fit estimates."""
    return float(np.mean([not r["scored"] for r in rec["rounds"]])) if rec["rounds"] else 0.0


def explained(rec: dict) -> bool:
    return any(r.get("explained") for r in rec["rounds"])


def actor_accept(rec: dict, start: int = 4) -> float | None:
    return hit_rate(rec, start)


def actor_fit(rec: dict) -> float | None:
    n = sum(r.get("fit_n", 0) for r in rec["rounds"])
    return sum(r.get("fit_sum", 0) for r in rec["rounds"]) / n if n else None


def calibration_bins(recs: list[dict]) -> tuple[list[int], list[int]]:
    n, y = [0] * 10, [0] * 10
    for r in recs:
        for i in range(10):
            n[i] += r["cal_bins_n"][i]
            y[i] += r["cal_bins_y"][i]
    return n, y


def ece(recs: list[dict]) -> tuple[float | None, int]:
    """Expected calibration error of the shown fit estimates (10 bins): Σ_k n_k/N · |mean p_k − accept rate_k|.
    Uses each bin's mean p when logged (`cal_bins_p`), else the bin centre. Returns (ECE, N answered cards)."""
    n, y = calibration_bins(recs)
    p = [0.0] * 10
    exact = all("cal_bins_p" in r for r in recs)
    for r in recs:
        for i in range(10):
            p[i] += r.get("cal_bins_p", [0.0] * 10)[i]
    total = sum(n)
    if not total:
        return None, 0
    err = 0.0
    for i in range(10):
        if n[i]:
            mp = p[i] / n[i] if exact else (i + 0.5) / 10
            err += n[i] / total * abs(mp - y[i] / n[i])
    return float(err), total


# ---- aggregation ----------------------------------------------------------------------------------------------------
def per_traveller(recs: list[dict], fn) -> dict[str, float]:
    """{traveller: mean over its seeds of fn(rec)} (None values skipped)."""
    acc: dict[str, list[float]] = defaultdict(list)
    for r in recs:
        v = fn(r)
        if v is not None:
            acc[r["traveller"]].append(float(v))
    return {t: float(np.mean(v)) for t, v in acc.items() if v}


def paired(recs: list[dict], other: dict[tuple, dict], fn2) -> list[float]:
    """fn2(rec, other_rec) for records that have a partner with the same (traveller, seed)."""
    out = []
    for r in recs:
        o = other.get((r["traveller"], r["seed"]))
        if o is not None:
            v = fn2(r, o)
            if v is not None:
                out.append(v)
    return out
