# eval/: the learner trials (Milestone 4, TE-L, task T8)

Every learning method plays the same simulated trips. The scores give a weighted verdict. Design: `docs/LEARNER_TRIALS.md`.
Decisions: `docs/DECISIONS.md` #135 (design), #136 (M4 plan) and #137 (as built: what changed and why). Everything here is
a **simulation** and is labelled as such.

## Run it (from the repo root, quest env active)

```bash
python eval/build_assets.py                      # check the catalogue + actors, regenerate populations and L9 boards (free)
python eval/run.py plan --profile full           # episodes per condition × learner, time and cost estimate
python eval/run.py run  --profile full           # FREE: every learner; the AI learners use the offline mock (not ranked)
python eval/run.py status full                   # progress per condition × learner, spend, ETA
python eval/run.py report full                   # REPORT.md, summary.json, figures/, dashboard.html in eval/results/full/

# real AI-learner calls (costs money; announce the estimate first, cap per run, cached on disk):
python eval/run.py measure --real                                    # ≈ $0.05: real $ and seconds per board
python eval/run.py run --profile full --real --cap 20                # the 3 AI learners on the archetypes subset (≈ $10)
python eval/run.py stability --real --cap 20                         # L9: 20 boards × 3 repeats × 3 AI learners (≈ $0.45)
python eval/run.py actor --learners <top 3> --real --cap 20          # L6 Method Actor (≈ $2–3)
python eval/run.py report full-real                                  # picks up actor-real / stability-real

# additions of 10 Dec (DECISIONS #143)
python eval/run.py run --profile full --name ablation --conditions storm_nosplit --learners bandit al_none al_random al_entropy al_thompson bandit_pairs random static passthrough oracle   # free
python eval/run.py run --profile full --real --cap 25 --name power-real --learners fusion --conditions clean drift --ai-seeds 0 --ai-mc 25   # ≈ $2.9
python eval/run.py run --profile full --real --cap 25 --name direct-real --learners llm_direct_flash llm_direct --conditions clean          # ≈ $7.7
python eval/run.py report full-real --actor actor-real --stability stability-real --merge ablation power-real direct-real            # all together
```

**Money safety (real runs, DECISIONS #141).** `--cap` (default $20) is for ALL real trial runs together: every real run
logs to `eval/results/llm_usage_trials.jsonl` (not `data/llm_usage.jsonl`) and runs with `LLM_BUDGET_USD` = the cap.
An episode starts only if spend + in-flight estimates + its estimate stay under the cap; a run stops itself when more
than 10 % of its fresh calls fail. AI-learner episodes run in parallel threads (`--ai-workers 6`); `--ai-seeds 0 1`
shrinks the AI subset.

**Stop and resume.** Ctrl-C at any time: finished episodes are on disk (`eval/results/<run>/units/*.jsonl`, one line per
episode); run the same command again and it skips them. A changed config (profile, seeds, assets, mock/real) is refused
for the same run name unless `--force`. Real calls are cached in `eval/cache/llm.sqlite`, so nothing is paid twice.
`--profile smoke` is a 1-minute end-to-end check.

**Re-weigh for free.** `eval/weights.json` holds the trial weights (equal for now; the team decides the real ones).
`python eval/run.py report <run> --weights other.json` recomputes the verdict, and the dashboard has live sliders.

## What runs

| Trial | Question | Conditions (eval/trials/__init__.py) | Primary metric |
|---|---|---|---|
| L1 League | who recommends best? | clean, 25 rounds | exploit hit rate, rounds 6–25 |
| L2 Hidden Treasure Hunt | who finds a love the traveller never typed? | clean (same episodes) | rounds to the first accepted card about a secret love |
| L3 Plot Twist | who notices a change of taste? | drift (switch at round 12), 30 rounds | recovery time to 80 % of the pre-switch hit rate |
| L4 Stress Lab | who breaks under messy answers? | noise 0.1/0.2/0.4, sparse, fussy, conj; storm = invariance check | stress hit rate on the 0–100 scale, averaged |
| L5 Mirror Test | does it know the traveller at the end? | clean (same episodes) | Kendall τ, learned vs true interest ranking |
| L6 Method Actor | does it hold when an AI traveller reads the card text? | 12 backstories × 10 boards × 2 seeds, top 3 | exploit accept rate, boards 4–10 |
| L8 Adaptability | which Steady / Balanced / Quick default? | bandit family on the held-out TUNE population | hit rate and recovery (not scored) |
| L9 Stability | do the AI learners choose the same twice? | 20 frozen boards × 3 | τ between repeats, pass^3 (into Practicality) |
| P Practicality | can we ship it? | from every run | cost, latency p95, failures, pass^3 |
| Ablation | does the situational / taste split matter? | `storm_nosplit` vs `storm` (not scored) | hit rate, |Δθ|, Mirror τ, true loves avoided |
| Baseline | does a strong LLM with the whole history do as well? | `llm_direct` / `llm_direct_flash`, clean (reported, never ranked) | hit rate on the same trips |
| Extras in the report | — | power check (fusion on all its trips), ECE, weight sensitivity, failure cases | — |

Scores run from 0 = `random` to 100 = an oracle that knows the hidden taste. The AI learners play the 5 archetypes ×
3 seeds only (cost), and their anchors use the same subset. Verdict: qualifiers (L1–L5 + P) rank everyone; finals add
L6 for the learners that played it; winner = highest total with P(win) ≥ 0.6 (Dirichlet weight resampling), else the
cheaper and better-explained of the close ones.

## Layout

```
assets/catalogue_taipei.json   hand-written experimental quests (16 interests, 173 quests; checked by check_catalogue)
assets/actors/                 12 backstories for L6 (+ index.json: typed interests, analysis-only hidden taste)
assets/population_*.json       generated travellers (test: verdict; tune: L8 only)   assets/boards_stability_*.jsonl  L9 boards
sim/       catalogue, candidate generator (pool.py), traveller answer model, population builder
runner.py  one episode = the app's loop (select_prompt_bubbles → candidates → score → select → answers → update)
trials/    conditions + profiles (__init__), actor.py (L6), stability.py (L9)
metrics.py, stats.py, verdict.py   per-episode metrics, CIs / Wilcoxon / Friedman-Nemenyi / P(win), scores and verdict
report/    build.py (REPORT.md + summary.json), figures.py (F1–F16, matplotlib), dashboard.py (+ template)
store.py, llm_cache.py   run directory + resume ledger; disk cache and spend meter for real calls
results/, cache/         gitignored
```

Tests: `cd backend && pytest -q tests/test_eval_harness.py`.

Not built yet: the `--writer real` variant of L6 (the real card writer in the loop, ≈ $7) and the replay of real logs (§3.9).
