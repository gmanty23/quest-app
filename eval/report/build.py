"""`python eval/run.py report RUN`: summary.json + REPORT.md + figures/ + dashboard.html in the run directory.
Re-weighing is free: pass another weights file; nothing is re-run."""
from __future__ import annotations

import json
import math
from pathlib import Path

from eval import RESULTS, store

from .. import verdict as V
from ..runner import ORACLE
from ..trials import AI_LEARNERS

PLAIN = {"bandit": "bandit (UCB)", "al_none": "bandit, no exploration", "al_random": "bandit, random probes",
         "al_entropy": "bandit, entropy probes", "al_thompson": "bandit, Thompson probes", "fewshot": "few-shot AI",
         "chain_of_thoughts": "chain-of-thought AI", "random": "random (floor)", "static": "static prior",
         "passthrough": "passthrough", ORACLE: "oracle (ceiling)", "bandit_pairs": "bandit + pair likings",
         "fusion": "fusion (bandit + AI)", "llm_direct": "direct prompting, GPT-5.6 Terra (ChatGPT-style)",
         "llm_direct_flash": "direct prompting, Gemini 3.8 Flash"}


def _f(x, nd=3) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    if isinstance(x, float):
        out = f"{x:.{nd}f}"
        return out[1:] if out.startswith("-") and float(out) == 0 else out
    return str(x)


def _clean(o):
    """JSON-safe (NaN → None, tuples → lists)."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    return o


def companion(run: store.Run, kind: str, name: str | None = None) -> list[dict]:
    """Records of the actor / stability run: the one named, else the one matching this run's mode ('actor-real' for a
    real run, else 'actor')."""
    real = run.load_config().get("real")
    for name in ([name] if name else ([f"{kind}-real"] if real else []) + [kind]):
        r = store.Run(name, RESULTS)
        if r.exists():
            return r.records()
    return []


def merged_records(run: store.Run, merge: list[str]) -> list[dict]:
    """This run's episodes + those of the `merge` runs; on the same (condition, learner, traveller, seed) the first wins."""
    recs = run.records()
    seen = {store.unit_key(r["condition"], r["learner"], r["traveller"], r["seed"]) for r in recs}
    for name in merge:
        other = store.Run(name, RESULTS)
        if not other.exists():
            raise SystemExit(f"--merge: no run named '{name}'")
        for r in other.records():
            k = store.unit_key(r["condition"], r["learner"], r["traveller"], r["seed"])
            if k not in seen:
                seen.add(k)
                recs.append(r)
    return recs


def build_report(run: store.Run, weights_path=None, figures: bool = True, actor: str | None = None,
                 stability: str | None = None, merge: list[str] | None = None) -> str:
    recs = merged_records(run, merge or [])
    if not recs:
        raise SystemExit("this run has no finished episodes yet")
    actor_recs, stab_recs = companion(run, "actor", actor), companion(run, "stability", stability)
    T = V.trial_tables(recs, actor_recs or None, stab_recs or None)
    wdoc = V.load_weights(weights_path)
    verdict = V.verdict(T, wdoc)
    fried = V.friedman_l1(recs)
    pair = V.pairwise_l1(recs, verdict["ranking"][0]) if verdict["ranking"] else {}
    subset = V.subset_check(recs, verdict.get("winner"))
    focus = "fusion" if any(r["learner"] == "fusion" and not r.get("mock") for r in recs) else verdict.get("winner")
    power = V.power_check(recs, focus) if focus else {}
    power_drift = V.power_check(recs, focus, cond="drift") if focus else {}
    direct = V.power_check(recs, "llm_direct") if any(r["learner"] == "llm_direct" and not r.get("mock") for r in recs) else {}
    ablation = V.split_ablation(recs)
    calib = V.calibration(recs)
    sens = V.weight_sensitivity(T, wdoc)
    fails = V.failure_cases(recs, T)
    cfg = run.load_config()
    cfg = {**cfg, "merged": list(merge or [])}
    strip = {t: ({lr: {k: v for k, v in row.items() if k != "values"} for lr, row in blk.items()}
                 if isinstance(blk, dict) and all(isinstance(r, dict) for r in blk.values()) else blk)
             for t, blk in T.items()}
    summary = _clean({"run": run.name, "config": cfg, "n_episodes": len(recs), "trials": strip, "verdict": verdict,
                      "friedman_l1": fried, "pairwise_l1": pair, "subset_check": subset, "power_check": power,
                      "power_check_drift": power_drift, "direct_check": direct, "split_ablation": ablation, "calibration": calib,
                      "weight_sensitivity": sens, "failure_cases": fails, "weights_doc": wdoc, "plain_names": PLAIN,
                      "companions": {"actor": len(actor_recs), "stability": len(stab_recs)},
                      "curves": curves(recs)})
    (run.dir / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    md = markdown(summary)
    (run.dir / "REPORT.md").write_text(md, encoding="utf-8")
    out = [f"wrote {run.dir / 'summary.json'}", f"wrote {run.dir / 'REPORT.md'}"]
    if figures:
        from . import figures as F

        out += [f"wrote {p}" for p in F.all_figures(summary, recs, run.dir / "figures")]
    from . import dashboard as D

    out.append(f"wrote {D.write(summary, run.dir / 'dashboard.html')}")
    return "\n".join(out) + "\n\n" + md.split("## Scoreboard", 1)[-1][:3000]


def curves(recs: list[dict]) -> dict:
    """Mean per-round exploit hit rate per learner for clean and drift (dashboard + F1/F6)."""
    import numpy as np

    from .. import metrics as M

    out: dict = {}
    for cond in ("clean", "drift"):
        by_lr: dict[str, list[list]] = {}
        for r in recs:
            if r["condition"] == cond and not r.get("mock"):
                by_lr.setdefault(r["learner"], []).append(M.per_round_hits(r))
        out[cond] = {}
        for lr, rows in by_lr.items():
            n = max(len(x) for x in rows)
            mean = []
            for i in range(n):
                v = [x[i] for x in rows if i < len(x) and x[i] is not None]
                mean.append(round(float(np.mean(v)), 4) if v else None)
            out[cond][lr] = mean
    return out


def markdown(s: dict) -> str:
    v, T, cfg = s["verdict"], s["trials"], s["config"]
    names = s["weights_doc"].get("names", {})
    lines = [f"# Learner trials: run `{s['run']}`", "",
             f"**Simulation** ({'REAL AI-learner calls' if cfg.get('real') else 'mock: the AI learners are pipeline checks, not ranked'}). "
             f"Profile `{cfg.get('profile')}`, {s['n_episodes']} episodes, commit `{cfg.get('commit')}`. "
             f"Weights: {s['weights_doc'].get('status', '')}.", "",
             "Scores run from 0 = `random` to 100 = an oracle that knows the hidden taste (L6 too when its anchors were run; "
             "Practicality: min-max across the learners).", ""]
    lines += ["## Verdict", "", f"**Winner: {PLAIN.get(v.get('winner'), v.get('winner'))}** — {v.get('rule')}.", ""]
    trials = list(v["weights"])
    lines += ["## Scoreboard", "", "| Learner | " + " | ".join(f"{t} {names.get(t, '')}" for t in trials) + " | Total | P(win) |",
              "|---|" + "---:|" * (len(trials) + 2)]
    for lr in sorted(v["totals"], key=lambda x: -v["totals"][x]):
        row = [_f(v["scores"].get(lr, {}).get(t), 0) for t in trials]
        lines.append(f"| {PLAIN.get(lr, lr)} | " + " | ".join(row) + f" | {_f(v['totals'][lr], 1)} | "
                     f"{_f(v['p_win'].get(lr), 2) if lr in v['p_win'] else 'n/r'} |")
    if v.get("mock"):
        lines.append(f"\nNot ranked (mock runs): {', '.join(v['mock'])}.")
    if v.get("incomplete"):
        lines.append(f"Not ranked overall (missing a weighted trial): {', '.join(v['incomplete'])}.")
    if "L1" in T:
        sec = T.get("_L1_secondary", {})
        lines += ["", "## L1 League (clean, 25 rounds)", "",
                  "| Learner | hit rate r6–25 [95 % CI] | n trav. | cold start | board accept | regret vs oracle | Brier | log loss | NDCG@3 | coverage |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for lr, row in sorted(T["L1"].items(), key=lambda kv: -(kv[1]["mean"] or 0)):
            x = sec.get(lr, {})
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(row['mean'])} [{_f(row['lo'])}, {_f(row['hi'])}] | {row['n']} | "
                         f"{_f(x.get('cold_start'))} | {_f(x.get('board_accept'))} | {_f(x.get('regret'), 2)} | {_f(x.get('brier'))} | "
                         f"{_f(x.get('logloss'))} | {_f(x.get('ndcg3'))} | {_f(x.get('coverage'), 1)} |")
    if "L2" in T:
        sec = T.get("_L1_secondary", {})
        lines += ["", "## L2 Hidden Treasure Hunt", "",
                  "| Learner | rounds to discover [95 % CI] | discovered by r15 | promoted (round) | probes wasted on dislikes |",
                  "|---|---|---:|---:|---:|"]
        for lr, row in sorted(T["L2"].items(), key=lambda kv: kv[1]["mean"] or 99):
            x = sec.get(lr, {})
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(row['mean'], 2)} [{_f(row['lo'], 2)}, {_f(row['hi'], 2)}] | "
                         f"{_f(x.get('discovered_by_15'), 2)} | {_f(x.get('promotion_round'), 1)} | {_f(x.get('probe_waste'), 2)} |")
    if "L3" in T:
        lines += ["", "## L3 Plot Twist (drift at round 12)", "", "| Learner | recovery rounds [95 % CI] | area to oracle after switch |",
                  "|---|---|---:|"]
        for lr, row in sorted(T["L3"].items(), key=lambda kv: kv[1]["mean"] or 99):
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(row['mean'], 1)} [{_f(row['lo'], 1)}, {_f(row['hi'], 1)}] | "
                         f"{_f(T.get('_L3_area', {}).get(lr), 3)} |")
    if "L4" in T:
        conds = sorted({c for row in T["L4"].values() for c in row["hit"]})
        lines += ["", "## L4 Stress Lab", "", "| Learner | score | robustness ratio | " + " | ".join(conds) + " |",
                  "|---|---:|---:|" + "---:|" * len(conds)]
        for lr, row in sorted(T["L4"].items(), key=lambda kv: -(kv[1]["score"] or 0)):
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(row['score'], 0)} | {_f(row['robustness_ratio'])} | "
                         + " | ".join(_f(row["hit"].get(c)) for c in conds) + " |")
        inv = T.get("_invariance", {})
        if inv:
            bad = {lr: x for lr, x in inv.items() if x not in (None, 0.0) and x > 1e-9}
            lines += ["", "**Situational invariance** (mean |Δθ| per tired / raining / too-far decline, must be 0): "
                      + ("all learners 0 ✔" if not bad else "VIOLATED by " + ", ".join(f"{k} ({_f(x, 4)})" for k, x in bad.items()))]
    if "L5" in T:
        lines += ["", "## L5 Mirror Test", "", "| Learner | Kendall τ [95 % CI] |", "|---|---|"]
        for lr, row in sorted(T["L5"].items(), key=lambda kv: -(kv[1]["mean"] or -9)):
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(row['mean'])} [{_f(row['lo'])}, {_f(row['hi'])}] |")
    sc = s.get("subset_check") or {}
    if sc.get("conditions"):
        conds = list(sc["conditions"])
        lines += ["", f"## Same-trips check (the {sc['n']} trips the AI learners played)", "",
                  "The AI learners are scored on this subset (cost); the free learners on the whole population. Here every "
                  "learner is on the same trips (hit rate, rounds 6+). Paired Wilcoxon of the winner against each learner "
                  "on clean (Holm-corrected).", "",
                  "| Learner | " + " | ".join(conds) + " | trips | winner − learner (clean) | p (Holm) |",
                  "|---|" + "---:|" * len(conds) + "---:|---:|---:|"]
        order = sorted(sc["conditions"]["clean"], key=lambda lr: -sc["conditions"]["clean"][lr]) if "clean" in sc["conditions"] else []
        for lr in order:
            pr = sc.get("paired", {}).get(lr)
            diff = sc["conditions"]["clean"].get(v.get("winner"), float("nan")) - sc["conditions"]["clean"][lr]
            lines.append(f"| {PLAIN.get(lr, lr)} | " + " | ".join(_f(sc["conditions"][c].get(lr)) for c in conds)
                         + f" | {sc.get('n_by', {}).get(lr, '–')} | {_f(diff) if pr else '–'} | {_f(pr['p_holm']) if pr else '–'} |")
    for key, label in (("power_check", "clean"), ("power_check_drift", "drift")):
        pc = s.get(key) or {}
        if pc.get("n", 0) > (sc.get("n") or 0):
            w = pc["learner"]
            lines += ["", f"## Power check, {label}: {PLAIN.get(w, w)} on all {pc['n']} trips it played", "",
                      f"Every trip {PLAIN.get(w, w)} played in `{label}` (archetypes × seeds + Monte Carlo travellers), "
                      "each learner on the same trips; paired Wilcoxon, Holm-corrected; difference = "
                      f"{PLAIN.get(w, w)} − learner, mean hit rate rounds 6+ with a 95 % bootstrap CI.", "",
                      f"{PLAIN.get(w, w)}: {_f(pc['mean'])}", "",
                      "| Learner | hit rate | difference [95 % CI] | p (Holm) | r (rank-biserial) |", "|---|---:|---|---:|---:|"]
            for lr in sorted(pc["means"], key=lambda x: -pc["means"][x]):
                pr, ci = pc["paired"].get(lr), pc["diff_ci"].get(lr) or (None, None)
                lines.append(f"| {PLAIN.get(lr, lr)} | {_f(pc['means'][lr])} | {_f(pc['diff'][lr])} [{_f(ci[0])}, {_f(ci[1])}] | "
                             f"{_f(pr['p_holm']) if pr else '–'} | {_f(pr['r_rb'], 2) if pr else '–'} |")
    dc = s.get("direct_check") or {}
    if dc:
        lines += ["", f"## The direct-prompting (\"ChatGPT-style\") baseline on its {dc['n']} trips", "",
                  "GPT-5.6 Terra reads the typed interests and the WHOLE answer history and scores the cards; no learning "
                  "method (DECISIONS #143). Each learner on the same trips; difference = learner − baseline (hit rate, "
                  "rounds 6+, 95 % bootstrap CI); paired Wilcoxon, Holm-corrected.", "",
                  f"Direct prompting (GPT-5.6 Terra): {_f(dc['mean'])}", "",
                  "| Learner | hit rate | learner − baseline [95 % CI] | p (Holm) |", "|---|---:|---|---:|"]
        for lr in sorted(dc["means"], key=lambda x: -dc["means"][x]):
            pr, ci = dc["paired"].get(lr), dc["diff_ci"].get(lr) or (None, None)
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(dc['means'][lr])} | {_f(-dc['diff'][lr])} "
                         f"[{_f(-ci[1] if ci[1] is not None else None)}, {_f(-ci[0] if ci[0] is not None else None)}] | "
                         f"{_f(pr['p_holm']) if pr else '–'} |")
    ab = s.get("split_ablation") or {}
    if ab:
        lines += ["", "## Ablation: the situational / taste split", "",
                  "`storm` (half the answers are situational declines: tired, raining, too far) as the app runs it "
                  "(they teach nothing) vs `storm_nosplit` (the same answers reach the learner as \"not interested\"). "
                  "Same travellers, seeds and answers; the hit rate counts taste answers only in both.", "",
                  "| Learner | trips | hit rate, split | hit rate, no split | Δ [95 % CI] | p | |Δθ| per situational decline (split / no split) | Mirror τ (split / no split) | true loves ended avoided (split / no split) |",
                  "|---|---:|---:|---:|---|---:|---|---|---|"]
        for lr in sorted(ab, key=lambda x: -(ab[x]["hit_split"] or 0)):
            x = ab[lr]
            ci = x["diff_ci"] or (None, None)
            lines.append(f"| {PLAIN.get(lr, lr)} | {x['n']} | {_f(x['hit_split'])} | {_f(x['hit_nosplit'])} | "
                         f"{_f(x['diff'])} [{_f(ci[0])}, {_f(ci[1])}] | {_f(x['p'], 3) if x['p'] is not None else '–'} | "
                         f"{_f(x['dtheta_split'], 3)} / {_f(x['dtheta_nosplit'], 3)} | {_f(x['tau_split'])} / {_f(x['tau_nosplit'])} | "
                         f"{_f(x['loves_avoided_split'], 3)} / {_f(x['loves_avoided_nosplit'], 3)} |")
    cal = s.get("calibration") or {}
    if cal:
        lines += ["", "## Calibration of the fit estimates (clean)", "",
                  "The app shows each card's fit estimate. ECE = Σ_k (n_k / N) · |mean estimate in bin k − accept rate in "
                  "bin k| over 10 bins (0 = perfectly calibrated); Brier = mean (p − y)². Answered cards with an estimate.", "",
                  "| Learner | ECE | Brier | answered cards |", "|---|---:|---:|---:|"]
        for lr in sorted(cal, key=lambda x: cal[x]["ece"]):
            x = cal[lr]
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(x['ece'])}{'' if x['exact'] else ' ≈'} | {_f(x['brier'])} | {x['n']} |")
        if not all(x["exact"] for x in cal.values()):
            lines.append("\n≈: episodes run before the bin means were logged; their bins use the bin centre.")
    ws = s.get("weight_sensitivity") or {}
    if ws:
        lines += ["", "## Weight sensitivity (is the winner an artefact of the weights?)", "",
                  "| Weights | winner | P(win) | top 3 (total) |", "|---|---|---:|---|"]
        for name, x in ws.items():
            lines.append(f"| {name} | {PLAIN.get(x['winner'], x['winner'])} | {_f(x['p_win'], 2)} | "
                         + ", ".join(f"{PLAIN.get(lr, lr)} ({_f(x['totals'][lr], 1)})" for lr in x["top3"]) + " |")
    fc = s.get("failure_cases") or {}
    if fc:
        lines += ["", "## Script-detected failure cases (clean)", "",
                  "| Learner | trips worse than the random board on the same trip | by stratum | themes shown (learner / random, same trips) | boards without estimates |",
                  "|---|---:|---|---|---:|"]
        wr = fc.get("worse_than_random", {})
        for lr in sorted(wr, key=lambda x: wr[x]["n"] / max(1, wr[x]["of"])):
            x, nar, ne = wr[lr], fc["narrowing"].get(lr, {}), fc["no_estimates"].get(lr)
            lines.append(f"| {PLAIN.get(lr, lr)} | {x['n']} / {x['of']} ({100 * x['n'] / max(1, x['of']):.0f} %) | "
                         + ", ".join(f"{k} {v}" for k, v in sorted(x["by_stratum"].items())) + " | "
                         f"{_f(nar.get('coverage'), 1)} / {_f(nar.get('coverage_random_same_trips'), 1)} | "
                         f"{(str(ne['failed']) + ' / ' + str(ne['boards'])) if ne else '–'} |")
        if fc.get("invariance"):
            lines.append("\nSituational invariance VIOLATED: " + ", ".join(f"{k} ({_f(v, 4)})" for k, v in fc["invariance"].items()))
    if "L6" in T:
        scale = next(iter(T["L6"].values())).get("scale", "min-max over finalists")
        lines += ["", "## L6 Method Actor", "", f"Scale: {scale}.", "",
                  "| Learner | exploit accept r4–10 [95 % CI] | actor fit 1–5 [95 % CI] | score | episodes | mock |",
                  "|---|---|---|---:|---:|---|"]
        for lr, row in sorted(T["L6"].items(), key=lambda kv: -(kv[1]["fit"] or 0)):
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(row['mean'])} [{_f(row['lo'])}, {_f(row['hi'])}] | "
                         f"{_f(row['fit'], 2)} [{_f(row.get('fit_lo'), 2)}, {_f(row.get('fit_hi'), 2)}] | "
                         f"{_f(row['score'], 0) if row.get('score') is not None else '–'} | {row['n']} | {row['mock']} |")
    if "L8" in T:
        lines += ["", "## L8 Adaptability sweep (TUNE population, not scored)", "", "| Condition | Learner | hit rate | recovery |", "|---|---|---:|---:|"]
        for c, d in sorted(T["L8"].items()):
            for lr, x in d.items():
                lines.append(f"| {c} | {PLAIN.get(lr, lr)} | {_f(x['hit'][0])} | {_f(x['recovery'][0], 1)} |")
    if "L9" in T:
        lines += ["", "## L9 LLM-learner stability", "", "| Learner | mean Kendall τ between repeats | pass^3 (same top-3) | boards | mock |", "|---|---:|---:|---:|---|"]
        for lr, x in T["L9"].items():
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(x['tau'])} | {_f(x['pass_k'], 2)} | {x['boards']} | {x['mock']} |")
    if "P" in T:
        lines += ["", "## Practicality", "", "| Learner | $ / board | latency p50 / p95 (s) | failure | explanation | pass^k | score |",
                  "|---|---:|---|---:|---|---:|---:|"]
        for lr, x in sorted(T["P"].items(), key=lambda kv: -(kv[1]["score"] or 0)):
            lines.append(f"| {PLAIN.get(lr, lr)} | {_f(x['cost'], 5)} | {_f(x['lat_p50'], 3)} / {_f(x['lat_p95'], 3)} | "
                         f"{_f(x['failure'], 2)} | {x['explanation']} | {_f(x['pass_k'], 2)} | {_f(x['score'], 0)} |")
    f = s.get("friedman_l1", {})
    if f.get("ok"):
        lines += ["", "## Statistics (L1, travellers as blocks)", "",
                  f"Friedman χ² = {f['chi2']:.1f}, p = {f['p']:.2g}, {f['n_blocks']} travellers; Nemenyi CD = {f['cd']:.2f} ranks.", "",
                  "| Learner | average rank |", "|---|---:|"]
        for lr, rk in sorted(f["avg_rank"].items(), key=lambda kv: kv[1]):
            lines.append(f"| {PLAIN.get(lr, lr)} | {rk:.2f} |")
    if s.get("pairwise_l1"):
        lines += ["", f"Wilcoxon signed-rank vs the leader ({PLAIN.get(v['ranking'][0], v['ranking'][0])}), Holm-corrected:", "",
                  "| Learner | n | p (Holm) | rank-biserial r |", "|---|---:|---:|---:|"]
        for lr, x in sorted(s["pairwise_l1"].items(), key=lambda kv: kv[1]["p_holm"]):
            lines.append(f"| {PLAIN.get(lr, lr)} | {x['n']} | {x['p_holm']:.2g} | {x['r_rb']:.2f} |")
    lines += ["", "AI learners play the 5 archetypes × 3 seeds (cost; + the Monte Carlo travellers of `--ai-mc` where run); "
              "their 0–100 anchors use the same trips. Regret is per board of 3 exploit cards (DECISIONS #143). "
              "Every number here is a **simulation** (DECISIONS #135–#137, #143)."
              + (f" Merged runs: {', '.join(cfg['merged'])}." if cfg.get("merged") else "")]
    return "\n".join(lines) + "\n"
