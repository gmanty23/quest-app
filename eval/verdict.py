"""From episode records to trial scores (0-100) and the verdict (docs/LEARNER_TRIALS.md §4, DECISIONS #137).

    score = clip(100 · (m(learner) − m(random)) / (m(oracle) − m(random)), 0, 100)
on the travellers × seeds the learner actually played (the AI learners play a subset, so their anchors use the same
subset). The formula works for lower-is-better metrics too, as long as the oracle beats random. L6 and Practicality have
no oracle: min-max across the learners that played them (best = 100).
Trials and primary metrics (deviations from the design are DECISIONS #137):
    L1 exploit hit rate, rounds 6-25 (clean)          L2 rounds to discover a secret love (clean; rate by round 15 saturates)
    L3 recovery time after the switch (drift)         L4 stress hit rate per condition, scaled, averaged (6 conditions)
    L5 Kendall τ, learned vs true interest ranking    L6 actor exploit accept rate, boards 4-10
    P  mean of: cost, latency p95, failure rate, L9 pass^3 (stability)
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from eval import EVAL_DIR

from . import metrics as M
from . import stats as S
from .runner import ORACLE
from .trials import AI_BASELINES, AI_CORE, AI_LEARNERS, RANKED, STRESS

DEFAULT_WEIGHTS = EVAL_DIR / "weights.json"
WIN_P = 0.6
CLOSE_P = 0.25


def load_weights(path: str | Path | None = None) -> dict:
    return json.loads(Path(path or DEFAULT_WEIGHTS).read_text(encoding="utf-8"))


def by(recs: list[dict]) -> dict[str, dict[str, list[dict]]]:
    """{condition: {learner: [records]}}"""
    out: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in recs:
        out[r["condition"]][r["learner"]].append(r)
    return out


def index(recs: list[dict]) -> dict[tuple, dict]:
    return {(r["traveller"], r["seed"]): r for r in recs}


def scaled(vx: dict, vr: dict, vo: dict) -> tuple[float | None, int]:
    """0-100 on the travellers the three share."""
    common = [t for t in vx if t in vr and t in vo]
    if not common:
        return None, 0
    mx, mr, mo = (float(np.mean([v[t] for t in common])) for v in (vx, vr, vo))
    if abs(mo - mr) < 1e-9:
        return None, len(common)
    return float(np.clip(100.0 * (mx - mr) / (mo - mr), 0.0, 100.0)), len(common)


def minmax(values: dict[str, float], higher_better: bool = True) -> dict[str, float]:
    vals = {k: v for k, v in values.items() if v is not None}
    if not vals:
        return {}
    lo, hi = min(vals.values()), max(vals.values())
    if hi - lo < 1e-12:
        return {k: 100.0 for k in vals}
    return {k: 100.0 * ((v - lo) / (hi - lo) if higher_better else (hi - v) / (hi - lo)) for k, v in vals.items()}


def _metric_block(cond_recs: dict[str, list[dict]], fn, lower_better: bool = False, regret_like=None) -> dict:
    """Per learner: per-traveller values, mean + CI, n, and the 0-100 score against random/oracle."""
    vals = {lr: M.per_traveller(rs, fn) for lr, rs in cond_recs.items()}
    out = {}
    for lr, v in vals.items():
        m, lo, hi = S.mean_ci(list(v.values()))
        score, n = scaled(v, vals.get("random", {}), vals.get(ORACLE, {}))
        out[lr] = {"mean": m, "lo": lo, "hi": hi, "n": len(v), "score": score, "values": v}
    return out


def trial_tables(recs: list[dict], actor_recs: list[dict] | None = None, stab_recs: list[dict] | None = None) -> dict:
    C = by(recs)
    T: dict[str, dict] = {}
    if "clean" in C:
        clean = C["clean"]
        T["L1"] = _metric_block(clean, M.hit_rate)
        T["L2"] = _metric_block(clean, M.discovery_round)
        T["L5"] = _metric_block(clean, M.mirror_tau)
        oracle = index(clean.get(ORACLE, []))
        T["_L1_secondary"] = {}
        for lr, rs in clean.items():
            reg = M.paired(rs, oracle, M.regret)
            T["_L1_secondary"][lr] = {
                "regret": S.mean_ci(reg)[0] if reg else None,
                "cold_start": S.mean_ci(list(M.per_traveller(rs, M.cold_start).values()))[0],
                "board_accept": S.mean_ci(list(M.per_traveller(rs, M.board_accept).values()))[0],
                "brier": S.mean_ci(list(M.per_traveller(rs, M.brier).values()))[0],
                "logloss": S.mean_ci(list(M.per_traveller(rs, M.logloss).values()))[0],
                "ndcg3": S.mean_ci(list(M.per_traveller(rs, M.ndcg).values()))[0],
                "coverage": S.mean_ci(list(M.per_traveller(rs, M.coverage).values()))[0],
                "discovered_by_15": S.mean_ci(list(M.per_traveller(rs, M.discovered_by).values()))[0],
                "promotion_round": S.mean_ci(list(M.per_traveller(rs, M.promotion_round).values()))[0],
                "probe_waste": S.mean_ci(list(M.per_traveller(rs, M.probe_waste).values()))[0],
            }
    if "drift" in C:
        T["L3"] = _metric_block(C["drift"], M.recovery_time)
        oracle = index(C["drift"].get(ORACLE, []))
        T["_L3_area"] = {lr: (S.mean_ci(M.paired(rs, oracle, M.area_after_switch))[0]) for lr, rs in C["drift"].items()}
    stress = {c: _metric_block(C[c], M.hit_rate) for c in STRESS if c in C}
    if stress:
        L4: dict[str, dict] = {}
        clean_hits = {lr: M.per_traveller(rs, M.hit_rate) for lr, rs in C.get("clean", {}).items()}
        for lr in sorted({lr for blk in stress.values() for lr in blk}):
            per = {c: blk[lr]["score"] for c, blk in stress.items() if lr in blk and blk[lr]["score"] is not None}
            ratios = []
            for c, blk in stress.items():
                if lr in blk and lr in clean_hits:
                    v, cl = blk[lr]["values"], clean_hits[lr]
                    common = [t for t in v if t in cl and cl[t] > 0]
                    if common:
                        ratios.append(float(np.mean([v[t] / cl[t] for t in common])))
            L4[lr] = {"score": float(np.mean(list(per.values()))) if per else None, "per_condition": per,
                      "robustness_ratio": float(np.mean(ratios)) if ratios else None,
                      "hit": {c: blk[lr]["mean"] for c, blk in stress.items() if lr in blk}}
        T["L4"] = L4
    if "storm" in C:
        T["_invariance"] = {lr: S.mean_ci(list(M.per_traveller(rs, M.invariance).values()))[0] for lr, rs in C["storm"].items()}
    adapt = {c: C[c] for c in C if c.startswith("adapt_")}
    if adapt:
        T["L8"] = {c: {lr: {"hit": S.mean_ci(list(M.per_traveller(rs, M.hit_rate).values())),
                            "recovery": S.mean_ci(list(M.per_traveller(rs, M.recovery_time).values()))}
                       for lr, rs in d.items()} for c, d in adapt.items()}
    if actor_recs:
        A = by(actor_recs).get("actor", {})
        acc = {lr: S.mean_ci(list(M.per_traveller(rs, M.actor_accept).values())) for lr, rs in A.items()}
        fit_ci = {lr: S.mean_ci(list(M.per_traveller(rs, M.actor_fit).values())) for lr, rs in A.items()}
        fit = {lr: v[0] for lr, v in fit_ci.items()}
        anchors = ("random", ORACLE)
        if all(a in A for a in anchors):
            # same 0-100 scale as L1-L5: random (floor) and the oracle on the actor's written hidden taste (ceiling),
            # on the actors × seeds they share (DECISIONS #142); the anchors themselves are not finalists
            per = {lr: {f"{r['traveller']}|{r['seed']}": M.actor_accept(r) for r in rs} for lr, rs in A.items()}
            per = {lr: {k: v for k, v in d.items() if v is not None} for lr, d in per.items()}
            mr = float(np.mean(list(per["random"].values()))) if per["random"] else 0.0
            mo = float(np.mean(list(per[ORACLE].values()))) if per[ORACLE] else 0.0
            if mo > mr:
                sc = {lr: scaled(per[lr], per["random"], per[ORACLE])[0] for lr in A if lr not in anchors}
                scale = "random → oracle"
            else:  # the trial does not discriminate: never turn noise or an inverted scale into a score
                sc = {}
                scale = (f"INVALID: the oracle ({mo:.3f}) does not beat random ({mr:.3f}) on accepts, so the actor's "
                         "decisions do not follow the written taste; not scored")
        else:  # no anchors run: min-max over the finalists (exaggerates small gaps; flagged in the report)
            sc = minmax({lr: a[0] for lr, a in acc.items()})
            scale = "min-max over finalists"
        T["L6"] = {lr: {"mean": acc[lr][0], "lo": acc[lr][1], "hi": acc[lr][2], "fit": fit[lr], "score": sc.get(lr),
                        "n": len(A[lr]), "mock": any(r.get("mock") for r in A[lr]), "scale": scale,
                        "fit_lo": fit_ci[lr][1], "fit_hi": fit_ci[lr][2],
                        "anchor": lr in ("random", ORACLE) and scale != "min-max over finalists"} for lr in A}
    T["P"] = practicality(C.get("clean", {}), stab_recs)
    if stab_recs:
        T["L9"] = stability_table(stab_recs)
    return T


def stability_table(stab_recs: list[dict]) -> dict:
    out = {}
    groups: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in stab_recs:
        groups[r["learner"]][r["traveller"]].append(r)
    for lr, boards in groups.items():
        taus, passes = [], []
        for reps in boards.values():
            if len(reps) < 2:
                continue
            qs = sorted(set.intersection(*[set(x["scores"]) for x in reps]))
            for i in range(len(reps)):
                for j in range(i + 1, len(reps)):
                    if qs:
                        taus.append(M.kendall_tau([reps[i]["scores"][q] for q in qs], [reps[j]["scores"][q] for q in qs]))
            passes.append(float(all(sorted(x["exploit"]) == sorted(reps[0]["exploit"]) for x in reps)))
        out[lr] = {"tau": float(np.mean(taus)) if taus else None, "pass_k": float(np.mean(passes)) if passes else None,
                   "boards": len(boards), "cost_per_board": float(np.mean([x["cost"] for b in boards.values() for x in b])),
                   "mock": any(x.get("mock") for b in boards.values() for x in b)}
    return out


def practicality(clean: dict[str, list[dict]], stab_recs: list[dict] | None) -> dict:
    stab = stability_table(stab_recs) if stab_recs else {}
    raw = {}
    for lr, rs in clean.items():
        if lr == ORACLE:
            continue
        lat = [x for r in rs for x in M.latencies(r)]
        raw[lr] = {"cost": float(np.mean([M.cost_per_board(r) for r in rs])),
                   "lat_p50": float(np.percentile(lat, 50)) if lat else 0.0,
                   "lat_p95": float(np.percentile(lat, 95)) if lat else 0.0,
                   "failure": float(np.mean([M.failure_rate(r) for r in rs])) if lr != "passthrough" else None,
                   "explanation": "reasoned" if any(M.explained(r) for r in rs) else "template",
                   "pass_k": (stab.get(lr, {}).get("pass_k") if lr in AI_LEARNERS else 1.0),
                   "mock": any(r.get("mock") for r in rs)}
    # min-max over the contestants only: a baseline that is not ranked (passthrough, llm_direct*) must not move the
    # contestants' scores (DECISIONS #143); the others get no Practicality score
    ranked = {k: v for k, v in raw.items() if k in RANKED}
    cost = minmax({k: v["cost"] for k, v in ranked.items()}, higher_better=False)
    lat = minmax({k: v["lat_p95"] for k, v in ranked.items()}, higher_better=False)
    out = {}
    for lr, v in raw.items():
        if lr not in RANKED:
            out[lr] = {**v, "score": None}
            continue
        parts = [cost.get(lr), lat.get(lr)]
        if v["failure"] is not None:
            parts.append(100.0 * (1.0 - v["failure"]))
        if v["pass_k"] is not None:
            parts.append(100.0 * v["pass_k"])
        parts = [p for p in parts if p is not None]
        out[lr] = {**v, "score": float(np.mean(parts)) if parts else None}
    return out


FINALS_ONLY = ("L6",)  # trials only the finalists play (LEARNER_TRIALS §0)


def _decide(ranking: list[str], totals: dict, pw: dict, P: dict) -> dict:
    if not ranking:
        return {"winner": None, "rule": "no learner has every weighted trial"}
    top = ranking[0]
    if pw.get(top, 0.0) >= WIN_P:
        return {"winner": top, "rule": f"highest weighted score and P(win) = {pw[top]:.2f} ≥ {WIN_P}"}
    close = [lr for lr in ranking if pw.get(lr, 0.0) >= CLOSE_P] or [top]
    pick = sorted(close, key=lambda lr: (P.get(lr, {}).get("cost", 0.0),
                                          0 if P.get(lr, {}).get("explanation") == "reasoned" else 1, -totals[lr]))[0]
    among = (f"among {', '.join(close)} the cheaper and better-explained one" if len(close) > 1
             else f"no other learner reaches P(win) ≥ {CLOSE_P}, so the leader stays")
    return {"winner": pick, "rule": f"close call (top P(win) = {pw.get(top, 0.0):.2f} < {WIN_P}): {among}"}


def verdict(T: dict, weights_doc: dict, include_mock: bool = False, n_finalists: int = 3) -> dict:
    """Two stages (LEARNER_TRIALS §0): the Qualifiers rank every learner on the trials all of them play; the Finals add
    the finals-only trials (L6) for the learners that played them. A mock trial result is dropped (the learner stays);
    an AI learner whose main run was mock is a pipeline check and is not ranked at all."""
    weights = {t: float(w) for t, w in weights_doc["weights"].items() if t in T and float(w) > 0}
    scores: dict[str, dict[str, float]] = {}
    dropped_mock: dict[str, list[str]] = {}
    for t in weights:
        for lr, row in T[t].items():
            if row.get("score") is None:
                continue
            if row.get("mock") and not include_mock:
                dropped_mock.setdefault(t, []).append(lr)
                continue
            scores.setdefault(lr, {})[t] = row["score"]
    mock = sorted(lr for lr in AI_LEARNERS if T.get("P", {}).get(lr, {}).get("mock") and not include_mock)
    eligible = [lr for lr in scores if lr in RANKED and lr not in mock]
    P = T.get("P", {})

    q_weights = {t: w for t, w in weights.items() if t not in FINALS_ONLY}
    q_complete = [lr for lr in eligible if all(t in scores[lr] for t in q_weights)]
    qsum = sum(q_weights.values()) or 1.0
    q_totals = {lr: sum(q_weights[t] * scores[lr].get(t, 0.0) for t in q_weights) / qsum for lr in eligible}
    q_ranking = sorted(q_complete, key=lambda lr: -q_totals[lr])

    f_weights = {t: w for t, w in weights.items() if any(t in scores[lr] for lr in eligible)}
    finals = [lr for lr in eligible if all(t in scores[lr] for t in f_weights)] if set(f_weights) - set(q_weights) else []
    if finals:
        fsum = sum(f_weights.values())
        totals = {lr: sum(f_weights[t] * scores[lr].get(t, 0.0) for t in f_weights) / fsum for lr in finals}
        ranking = sorted(finals, key=lambda lr: -totals[lr])
        pw = S.p_win({lr: scores[lr] for lr in finals}, f_weights)
        stage, used = "finals", f_weights
    else:
        totals, ranking, stage, used = q_totals, q_ranking, "qualifiers", q_weights
        pw = S.p_win({lr: scores[lr] for lr in q_ranking}, q_weights) if q_ranking else {}
    decision = _decide(ranking, totals, pw, P)
    missing = [t for t in FINALS_ONLY if t in weights_doc["weights"] and t not in f_weights]
    if stage == "qualifiers" and missing:
        decision["rule"] += (f" (qualifiers only: {', '.join(missing)} has no valid score: not run, only on the mock, "
                             "or flagged as not discriminating)")
    return {"stage": stage, "weights": used, "all_weights": weights, "scores": scores, "totals": totals,
            "qualifier_totals": q_totals, "qualifier_ranking": q_ranking, "finalists_suggested": q_ranking[:n_finalists],
            "complete": ranking, "ranking": ranking, "p_win": pw, "mock": mock, "dropped_mock": dropped_mock,
            "incomplete": sorted(set(eligible) - set(q_complete)), **decision}


def friedman_l1(recs: list[dict]) -> dict:
    """Friedman + Nemenyi on the League's per-traveller hit rate, learners that played every traveller (not the AI
    subset), ranked learners only."""
    clean = by(recs).get("clean", {})
    table = {lr: M.per_traveller(rs, M.hit_rate) for lr, rs in clean.items() if lr in RANKED and lr not in AI_LEARNERS}
    return S.friedman_nemenyi(table) if table else {"ok": False, "reason": "no clean records"}


def pairwise_l1(recs: list[dict], best: str) -> dict:
    clean = by(recs).get("clean", {})
    vals = {lr: M.per_traveller(rs, M.hit_rate) for lr, rs in clean.items() if lr in RANKED}
    if best not in vals:
        return {}
    return S.wilcoxon_vs(vals[best], {k: v for k, v in vals.items() if k != best})


def subset_check(recs: list[dict], winner: str | None) -> dict:
    """Every learner on the SAME trips the AI learners played (archetypes × AI seeds), so AI learners (scored on that
    subset) and free learners (scored on the whole population) can be compared directly; paired Wilcoxon (Holm) of the
    winner against each learner on clean, per (traveller, seed)."""
    C = by(recs)
    trips = [{(r["traveller"], r["seed"]) for r in rs if not r.get("mock")}
             for lr, rs in C.get("clean", {}).items() if lr in AI_CORE]
    trips = [t for t in trips if t]
    keys = set.intersection(*trips) if trips else set()  # the archetype trips every main-run AI learner played
    if not keys:
        return {}
    out: dict = {"n": len(keys), "conditions": {}, "paired": {}, "n_by": {}}
    per: dict[str, dict[str, float]] = {}
    for cond in ("clean", "noise_0.2", "storm"):
        for lr, rs in C.get(cond, {}).items():
            v = {f"{r['traveller']}|{r['seed']}": M.hit_rate(r) for r in rs if (r["traveller"], r["seed"]) in keys}
            v = {k: x for k, x in v.items() if x is not None}
            if v:
                out["conditions"].setdefault(cond, {})[lr] = float(np.mean(list(v.values())))
                if cond == "clean":
                    per[lr] = v
                    out["n_by"][lr] = len(v)
    if winner in per:
        out["paired"] = S.wilcoxon_vs(per[winner], {lr: v for lr, v in per.items() if lr != winner and lr in RANKED})
    return out


def power_check(recs: list[dict], learner: str = "fusion", cond: str = "clean") -> dict:
    """`learner` against every ranked learner on ALL the trips it played in `cond` (archetypes × seeds + the Monte Carlo
    travellers of `--ai-mc`), paired per (traveller, seed), Holm-corrected: the same-trips check with more trips
    (DECISIONS #143)."""
    C = by(recs).get(cond, {})
    mine = {f"{r['traveller']}|{r['seed']}": M.hit_rate(r) for r in C.get(learner, []) if not r.get("mock")}
    mine = {k: v for k, v in mine.items() if v is not None}
    if not mine:
        return {}
    means, others = {}, {}
    for lr, rs in C.items():
        if lr == learner or (lr not in RANKED and lr not in AI_BASELINES and lr != ORACLE):
            continue
        v = {f"{r['traveller']}|{r['seed']}": M.hit_rate(r) for r in rs if f"{r['traveller']}|{r['seed']}" in mine}
        v = {k: x for k, x in v.items() if x is not None}
        if len(v) >= 0.9 * len(mine):
            others[lr] = v
            means[lr] = float(np.mean(list(v.values())))
    paired = S.wilcoxon_vs(mine, {k: v for k, v in others.items() if k != ORACLE})  # Holm over every comparison shown
    diffs = {lr: float(np.mean([mine[k] - v[k] for k in v])) for lr, v in others.items()}
    cis = {lr: S.mean_ci([mine[k] - v[k] for k in v])[1:] for lr, v in others.items()}
    return {"learner": learner, "n": len(mine), "mean": float(np.mean(list(mine.values()))), "means": means,
            "diff": diffs, "diff_ci": cis, "paired": paired}


def split_ablation(recs: list[dict]) -> dict:
    """Ablation of the situational / taste split (DECISIONS #143): `storm` (situational declines teach nothing, the app)
    vs `storm_nosplit` (they reach the learner as "not interested"), paired per (traveller, seed): exploit hit rate,
    mean |Δθ| per situational decline, Mirror τ and how many TRUE loves end up avoided."""
    C = by(recs)
    if "storm_nosplit" not in C or "storm" not in C:
        return {}
    out = {}
    for lr, rs in C["storm_nosplit"].items():
        base = index(C["storm"].get(lr, []))
        pairs = [(base[(r["traveller"], r["seed"])], r) for r in rs if (r["traveller"], r["seed"]) in base]
        if not pairs:
            continue

        def m(fn, side):
            vals = [fn(p[side]) for p in pairs]
            vals = [v for v in vals if v is not None]
            return float(np.mean(vals)) if vals else None

        def lost_loves(rec):
            loves = [b for b, th in (rec.get("true_end") or {}).items() if th >= 1.0]
            return sum(rec["status_end"].get(b) == "avoided" for b in loves) / len(loves) if loves else None

        d = [M.hit_rate(b) - M.hit_rate(a) for b, a in pairs if M.hit_rate(a) is not None and M.hit_rate(b) is not None]
        out[lr] = {"n": len(pairs), "hit_split": m(M.hit_rate, 0), "hit_nosplit": m(M.hit_rate, 1),
                   "diff": float(np.mean(d)) if d else None, "diff_ci": S.mean_ci(d)[1:] if d else None,
                   "p": (float(__import__("scipy.stats", fromlist=["wilcoxon"]).wilcoxon(d).pvalue)
                         if len([x for x in d if x != 0]) >= 5 else None),
                   "dtheta_split": m(M.invariance, 0), "dtheta_nosplit": m(M.invariance, 1),
                   "tau_split": m(M.mirror_tau, 0), "tau_nosplit": m(M.mirror_tau, 1),
                   "loves_avoided_split": m(lost_loves, 0), "loves_avoided_nosplit": m(lost_loves, 1)}
    return out


def calibration(recs: list[dict], cond: str = "clean") -> dict:
    """ECE (10 bins) + Brier of the shown fit estimates per learner (the UI shows them as "fit estimates")."""
    out = {}
    for lr, rs in by(recs).get(cond, {}).items():
        rs = [r for r in rs if not r.get("mock")]
        e, n = M.ece(rs)
        if e is None:
            continue
        bn, by_ = M.calibration_bins(rs)
        out[lr] = {"ece": e, "n": n, "brier": S.mean_ci(list(M.per_traveller(rs, M.brier).values()))[0],
                   "bins_n": bn, "bins_rate": [y / k if k else None for y, k in zip(by_, bn)],
                   "exact": all("cal_bins_p" in r for r in rs)}
    return out


WEIGHT_PRESETS = {  # sensitivity of the verdict to the weights (the team had not voted them before the run)
    "equal": {}, "accuracy first (L1 ×3)": {"L1": 3}, "discovery first (L2 ×3)": {"L2": 3},
    "robustness first (L3, L4 ×3)": {"L3": 3, "L4": 3}, "understanding first (L5 ×3)": {"L5": 3},
    "cost first (P ×3)": {"P": 3}, "no practicality (P = 0)": {"P": 0}, "no plot twist (L3 = 0)": {"L3": 0},
}


def weight_sensitivity(T: dict, weights_doc: dict) -> dict:
    out = {}
    for name, over in WEIGHT_PRESETS.items():
        doc = {**weights_doc, "weights": {t: over.get(t, 1) for t in weights_doc["weights"]}}
        v = verdict(T, doc)
        top = v["ranking"][:3]
        out[name] = {"winner": v.get("winner"), "p_win": v["p_win"].get(v.get("winner")), "top3": top,
                     "totals": {lr: v["totals"][lr] for lr in top}}
    return out


def failure_cases(recs: list[dict], T: dict) -> dict:
    """Script-detected failures for the failure table (Lecture 10 §2 / §4.7): trips where a learner does worse than the
    random board on the same trip, boards without estimates, situational-invariance violations, and a reward-hacking
    check (does a learner earn its hit rate by showing few themes?)."""
    C = by(recs)
    clean = C.get("clean", {})
    rnd = index(clean.get("random", []))
    out: dict = {"worse_than_random": {}, "no_estimates": {}, "invariance": {}, "narrowing": {}}
    for lr, rs in clean.items():
        if lr in ("random", ORACLE, "passthrough"):
            continue
        rs = [r for r in rs if not r.get("mock")]
        pairs = [(r, rnd[(r["traveller"], r["seed"])]) for r in rs if (r["traveller"], r["seed"]) in rnd]
        worse = [(r["traveller"], r["seed"], M.hit_rate(r), M.hit_rate(o)) for r, o in pairs
                 if M.hit_rate(r) is not None and M.hit_rate(o) is not None and M.hit_rate(r) < M.hit_rate(o) - 1e-9]
        by_stratum: dict[str, int] = defaultdict(int)
        for r, o in pairs:
            if M.hit_rate(r) is not None and M.hit_rate(o) is not None and M.hit_rate(r) < M.hit_rate(o) - 1e-9:
                by_stratum[r["stratum"]] += 1
        out["worse_than_random"][lr] = {"n": len(worse), "of": len(pairs), "by_stratum": dict(by_stratum),
                                        "worst": sorted(worse, key=lambda x: x[2] - x[3])[:3]}
        if lr in AI_LEARNERS:
            boards = sum(len(r["rounds"]) for r in rs)
            out["no_estimates"][lr] = {"boards": boards, "failed": sum(not x["scored"] for r in rs for x in r["rounds"])}
        cov = [M.coverage(r) for r, _ in pairs]
        cov_r = [M.coverage(o) for _, o in pairs]
        out["narrowing"][lr] = {"coverage": float(np.mean(cov)) if cov else None,
                                "coverage_random_same_trips": float(np.mean(cov_r)) if cov_r else None}
    out["invariance"] = {k: v for k, v in (T.get("_invariance") or {}).items() if v is not None and v > 1e-9}
    return out
