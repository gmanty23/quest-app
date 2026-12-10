# Learner trials: real AI runs (9 Dec 2026, extended 10 Dec 2026)

**Simulation**, not a user study. Every learning method played the same simulated trips in Taipei (`eval/`, DECISIONS
#135–#143). The bandit family and the controls played all 205 test travellers × 5 seeds (free). The AI learners made
**real calls**: few-shot and chain of thought on the 5 hand-written archetypes × 3 seeds; **fusion** on the archetypes × 3
seeds plus 25 Monte Carlo travellers (clean) and 25 drift travellers (drift), seed 0 (10 Dec, for statistical power);
the **direct-prompting baseline** on the archetypes × 3 seeds, clean (both models) and storm (Gemini Flash, 11 Dec). Weights: **equal, provisional**
(`eval/weights.json`); the team has not voted. A sensitivity table below shows how the verdict moves with them.
Rebuild everything (free): `python eval/run.py report full-real --actor actor-real --stability stability-real --merge ablation power-real direct-real direct-storm`.
Figures: `docs/live_runs/trials_figures/` · all numbers: `docs/live_runs/2026-12-10-learner-trials-summary.json`
(9 Dec: `…-12-09-…`) · logs: `docs/live_runs/2026-12-09-learner-trials-log.md`, `docs/live_runs/2026-12-10-trials-additions-log.md`.

## Result in one paragraph (10 Dec)
**No single winner.** Under equal weights the scoreboard is a close call between the bandit with entropy probes (71.5,
P(win) 0.40), the plain UCB bandit (71.5, 0.35) and fusion (68.7, 0.25). The tie-break rule picks the cheaper,
better-explained learner: **bandit, entropy probes**. Fusion is the best **recommender**. On all 40 clean trips it
played, its hit rate (0.865) beats every bandit variant by +0.024 to +0.045, and every gap is significant (Holm p ≤
0.013). It also has the best Stress Lab score (L4). It costs Practicality, though (AI calls: $0.002 and ~3 s per board),
and with more trips its earlier leads on hidden interests (L2) and taste drift (L3) shrank to the bandits' level: on 28
drift trips it is within ±0.01 of every bandit. **The "ChatGPT-style" baseline** (GPT-5.6 Terra given the whole answer
history, no learning method) reaches 0.702. That is barely above the static prior (0.678, n.s.), and below fusion
(0.126 lower, Holm p = 0.002) and the bandits (0.069 to 0.095 lower; significant for 4 of 6 variants, p ≤ 0.034). A stronger model does not help: the Gemini Flash version gets
0.708. **The ablation proves the situational/taste split matters.** When "tired / raining / too far" declines are taught
as dislikes, every bandit loses 0.04 hit rate (p < 0.001), its learned ranking collapses (Mirror τ 0.62 → 0.33), and
**97 % of the traveller's true loves end up "avoided"** (1 % with the split).

## What changed since the 9 Dec report (DECISIONS #143)
- **Regret bug fixed.** Regret summed the exploit p* over a varying number of exploit cards (a board gets filler
  "exploit" cards when the probe pool is short; fusion averaged 3.22 per board, the oracle 3.0). That made fusion
  look better than the oracle (−1.14). Regret is now per board of 3 exploit cards: fusion 4.19 on the 15 archetype
  trips, close to the bandits (4.6–4.8). Hit rates and scores were not affected.
- **Fusion on 50 more trips** (`power-real`, $2.90). Its L2 score fell from 78 to 52, its L3 score from 94 to 78, and
  its P(win) from 0.85 to 0.25. The 9 Dec lead rested on 15 trips (L3 on one traveller). Its Practicality also fell
  (66 → 57), because the p95 latency rose from 4.1 to 6.2 s: the new episodes ran 8 at a time, so this measures
  latency under parallel load, not a change in the learner.
- **New baseline** `llm_direct` / `llm_direct_flash` (`direct-real`, $7.67): reported, never ranked. On 11 Dec
  Flash also played the storm trips (`direct-storm`, $1.80), a 6th test case: hit rate 0.691, level with static
  (0.681) and below every bandit (0.737–0.778) and fusion (0.798) on the same trips.
- **New ablation** `storm_nosplit` (`ablation`, free), **calibration (ECE)**, **weight sensitivity**,
  **script-detected failure cases** and a **power check** were added to the generated report.
- Practicality is min-max normalised over the ranked learners only, so adding a baseline does not move them.

## What to trust and what not
- **Subset sizes.** Few-shot, chain of thought and the direct baselines rest on 15 trips (5 archetypes × 3 seeds);
  fusion on 40 (clean) and 28 (drift); the free learners on 1,025. Compare learners with the same-trips table, the
  power check (fusion) and the direct-baseline table: each pairs every learner on the same trips.
- **The 0–100 scores of the AI learners use the anchors on their own trips.** Fusion's L2 score fell to 52 even though
  it still discovers a secret love fastest of all learners (2.74 rounds vs 2.92 for UCB). The anchor gap is smaller on
  the Monte Carlo travellers, so the same lead counts for fewer points.
- **The verdict depends on the weights.** Accuracy-first ties fusion and entropy probes (73.1). Robustness-first and
  no-Practicality weights make fusion win (P(win) 0.78 and 1.00). Discovery-first, understanding-first and cost-first
  weights make a bandit win. Report this table rather than a single winner, unless the team votes the weights.
- **L6 Method Actor is not scored.** Random got the HIGHEST accept rate (0.879) and the oracle the lowest (0.755): the
  LLM-played travellers accept ~85 % of anything (DECISIONS #142).
- **Calibration.** ECE: fusion 0.055, the bandits ≈ 0.08, few-shot 0.085, chain of thought 0.11, the direct baselines
  0.11–0.13. Random and static score low ECE (≈ 0.04) only because they always predict close to the base rate
  (calibrated but useless: see their Brier 0.23). The ECE values are approximate (bin centres) for episodes run before
  10 Dec.
- **L9 stability:** the same prompt gives the same top-3 cards only 60–70 % of the time (pass^3 0.60–0.70).
- The quest catalogue and the 12 actor backstories have **not been reviewed by the team yet**.

## Spend
| Run | $ |
|---|---:|
| 9 Dec: measure, main run, L9, L6 (+ anchors) | 11.32 |
| 10 Dec: measure of the direct learners | 0.13 |
| 10 Dec: `power-real` (fusion, 50 Monte Carlo trips) | 2.90 |
| 10 Dec: `direct-real` (both direct baselines, 30 episodes) | 7.67 |
| 11 Dec: `direct-storm` (Flash direct baseline, storm, 15 episodes) | 1.80 |
| **Total (eval/results/llm_usage_trials.jsonl)** | **23.82 of the $25 cap** (raised from $20 by the owner, 10 Dec) |

## Left for the team
1. **Vote the weights** (`eval/weights.json`), or report the sensitivity table and say that the weights were not fixed
   before the run (Lecture 10: metrics are fixed before running; the trials and metrics were, the weights were not).
2. Review the catalogue (`eval/assets/catalogue_taipei.json`) and actors (`eval/assets/actors/`).
3. Default learner of the app (today the bandit, #134): fusion recommends better on clean trips; the bandit
   variants are free and as good under drift and discovery.
4. Failure cases for the report: `docs/M4_FAILURE_CASES.md`.

---

# Generated report (`eval/results/full-real/REPORT.md`)

**Simulation** (REAL AI-learner calls). Profile `full`, 103339 episodes, commit `4bdf0cd`. Weights: provisional: equal weights (owner, 9 Dec 2026); the team sets the real weights before the final verdict.

Scores run from 0 = `random` to 100 = an oracle that knows the hidden taste (L6 too when its anchors were run; Practicality: min-max across the learners).

## Verdict

**Winner: bandit, entropy probes** — close call (top P(win) = 0.40 < 0.6): among al_entropy, bandit, fusion the cheaper and better-explained one (qualifiers only: L6 has no valid score: not run, only on the mock, or flagged as not discriminating).

## Scoreboard

| Learner | L1 League | L2 Hidden Treasure Hunt | L3 Plot Twist | L4 Stress Lab | L5 Mirror Test | P Practicality (+ L9 stability) | Total | P(win) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bandit, entropy probes | 78 | 55 | 71 | 58 | 68 | 100 | 71.5 | 0.40 |
| bandit (UCB) | 77 | 55 | 73 | 57 | 67 | 100 | 71.5 | 0.35 |
| bandit, Thompson probes | 76 | 55 | 72 | 56 | 66 | 100 | 70.9 | 0.00 |
| bandit + pair likings | 75 | 55 | 72 | 56 | 65 | 100 | 70.4 | 0.00 |
| bandit, random probes | 76 | 54 | 68 | 57 | 67 | 100 | 70.2 | 0.00 |
| bandit, no exploration | 75 | 55 | 71 | 55 | 65 | 100 | 70.0 | 0.00 |
| fusion (bandit + AI) | 86 | 52 | 78 | 72 | 66 | 57 | 68.7 | 0.25 |
| few-shot AI | 24 | 10 | 0 | 59 | 47 | 52 | 31.9 | 0.00 |
| chain-of-thought AI | 29 | 0 | 0 | 38 | 34 | 42 | 24.0 | 0.00 |
| static prior | 1 | 1 | 0 | 1 | 24 | 100 | 21.2 | 0.00 |
| random (floor) | 0 | 0 | 0 | 0 | 0 | 100 | 16.7 | 0.00 |

## L1 League (clean, 25 rounds)

| Learner | hit rate r6–25 [95 % CI] | n trav. | cold start | board accept | regret vs oracle | Brier | log loss | NDCG@3 | coverage |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (ceiling) | 0.903 [0.894, 0.912] | 205 | 0.906 | 0.805 | 0.00 | 0.124 | 0.395 | 1.000 | 5.0 |
| fusion (bandit + AI) | 0.877 [0.854, 0.900] | 30 | 0.696 | 0.779 | 5.05 | 0.166 | 0.509 | 0.938 | 10.0 |
| bandit, entropy probes | 0.854 [0.845, 0.862] | 205 | 0.723 | 0.754 | 5.90 | 0.176 | 0.534 | 0.937 | 10.5 |
| bandit (UCB) | 0.853 [0.844, 0.862] | 205 | 0.723 | 0.751 | 5.97 | 0.177 | 0.535 | 0.937 | 10.5 |
| bandit, random probes | 0.851 [0.842, 0.859] | 205 | 0.719 | 0.748 | 6.04 | 0.177 | 0.536 | 0.938 | 10.5 |
| bandit, Thompson probes | 0.850 [0.841, 0.858] | 205 | 0.722 | 0.743 | 6.22 | 0.178 | 0.539 | 0.937 | 10.5 |
| bandit + pair likings | 0.848 [0.839, 0.856] | 205 | 0.720 | 0.741 | 6.38 | 0.178 | 0.539 | 0.937 | 10.5 |
| bandit, no exploration | 0.847 [0.839, 0.855] | 205 | 0.721 | 0.739 | 6.33 | 0.179 | 0.540 | 0.938 | 10.5 |
| chain-of-thought AI | 0.728 [0.673, 0.777] | 5 | 0.729 | 0.611 | 11.41 | 0.222 | 0.646 | 0.859 | 8.4 |
| few-shot AI | 0.717 [0.659, 0.761] | 5 | 0.740 | 0.608 | 11.70 | 0.211 | 0.618 | 0.860 | 8.4 |
| direct prompting, Gemini 3.8 Flash | 0.708 [0.657, 0.758] | 5 | 0.745 | 0.610 | 11.07 | 0.213 | 0.642 | 0.876 | 8.4 |
| direct prompting, GPT-5.6 Terra (ChatGPT-style) | 0.702 [0.638, 0.766] | 5 | 0.734 | 0.606 | 11.33 | 0.224 | 0.687 | 0.856 | 8.4 |
| static prior | 0.683 [0.663, 0.703] | 205 | 0.697 | 0.608 | 16.94 | 0.229 | 0.651 | 0.775 | 10.5 |
| passthrough | 0.683 [0.663, 0.704] | 205 | 0.697 | 0.598 | 16.94 | – | – | – | 10.5 |
| random (floor) | 0.682 [0.662, 0.702] | 205 | 0.687 | 0.602 | 16.98 | 0.233 | 0.693 | – | 10.5 |

## L2 Hidden Treasure Hunt

| Learner | rounds to discover [95 % CI] | discovered by r15 | promoted (round) | probes wasted on dislikes |
|---|---|---:|---:|---:|
| oracle (ceiling) | 1.15 [1.11, 1.18] | 1.00 | 1.0 | 0.00 |
| fusion (bandit + AI) | 2.74 [2.24, 3.25] | 1.00 | 2.7 | 0.14 |
| bandit (UCB) | 2.92 [2.75, 3.09] | 1.00 | 3.0 | 0.16 |
| bandit, Thompson probes | 2.93 [2.75, 3.10] | 1.00 | 3.6 | 0.18 |
| bandit, entropy probes | 2.93 [2.76, 3.11] | 1.00 | 3.0 | 0.15 |
| bandit, no exploration | 2.94 [2.77, 3.10] | 1.00 | 3.9 | 0.19 |
| bandit + pair likings | 2.95 [2.78, 3.11] | 1.00 | 3.9 | 0.19 |
| bandit, random probes | 2.98 [2.81, 3.16] | 1.00 | 3.3 | 0.16 |
| passthrough | 4.99 [4.43, 5.57] | 0.96 | 26.0 | 0.22 |
| static prior | 5.08 [4.50, 5.68] | 0.95 | 26.0 | 0.22 |
| random (floor) | 5.13 [4.58, 5.72] | 0.96 | 26.0 | 0.22 |
| few-shot AI | 5.44 [1.00, 13.33] | 1.00 | 26.0 | 0.23 |
| direct prompting, GPT-5.6 Terra (ChatGPT-style) | 5.67 [1.00, 13.33] | 1.00 | 26.0 | 0.23 |
| direct prompting, Gemini 3.8 Flash | 5.78 [2.00, 13.00] | 1.00 | 26.0 | 0.23 |
| chain-of-thought AI | 6.78 [1.00, 17.33] | 0.78 | 26.0 | 0.23 |

## L3 Plot Twist (drift at round 12)

| Learner | recovery rounds [95 % CI] | area to oracle after switch |
|---|---|---:|
| oracle (ceiling) | 0.1 [0.1, 0.1] | 0.000 |
| fusion (bandit + AI) | 0.8 [0.4, 1.2] | 0.388 |
| bandit (UCB) | 1.0 [0.9, 1.2] | 0.359 |
| bandit, Thompson probes | 1.1 [0.9, 1.2] | 0.365 |
| bandit + pair likings | 1.1 [0.9, 1.3] | 0.384 |
| bandit, entropy probes | 1.1 [0.9, 1.3] | 0.343 |
| bandit, no exploration | 1.1 [0.9, 1.3] | 0.376 |
| bandit, random probes | 1.2 [1.0, 1.4] | 0.366 |
| random (floor) | 3.6 [3.0, 4.2] | 1.298 |
| static prior | 3.7 [3.0, 4.4] | 1.300 |
| passthrough | 3.7 [3.0, 4.4] | 1.300 |
| chain-of-thought AI | 6.3 [6.3, 6.3] | 0.626 |
| few-shot AI | 8.3 [8.3, 8.3] | 0.605 |

## L4 Stress Lab

| Learner | score | robustness ratio | conj | fussy | noise_0.1 | noise_0.2 | noise_0.4 | sparse |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (ceiling) | 100 | 0.863 | 0.849 | 0.725 | 0.822 | 0.741 | 0.578 | 0.903 |
| fusion (bandit + AI) | 72 | 0.853 | – | – | – | 0.704 | – | – |
| few-shot AI | 59 | 0.961 | – | – | – | 0.690 | – | – |
| bandit, entropy probes | 58 | 0.848 | 0.786 | 0.701 | 0.770 | 0.679 | 0.532 | 0.802 |
| bandit (UCB) | 57 | 0.847 | 0.780 | 0.698 | 0.769 | 0.679 | 0.532 | 0.800 |
| bandit, random probes | 57 | 0.848 | 0.779 | 0.702 | 0.768 | 0.679 | 0.528 | 0.798 |
| bandit, Thompson probes | 56 | 0.849 | 0.775 | 0.697 | 0.765 | 0.678 | 0.531 | 0.800 |
| bandit + pair likings | 56 | 0.849 | 0.781 | 0.700 | 0.762 | 0.677 | 0.527 | 0.799 |
| bandit, no exploration | 55 | 0.849 | 0.770 | 0.699 | 0.764 | 0.674 | 0.532 | 0.798 |
| chain-of-thought AI | 38 | 0.916 | – | – | – | 0.666 | – | – |
| static prior | 1 | 0.894 | 0.548 | 0.452 | 0.649 | 0.612 | 0.538 | 0.686 |
| passthrough | 1 | 0.894 | 0.548 | 0.452 | 0.649 | 0.612 | 0.538 | 0.686 |
| random (floor) | 0 | 0.895 | 0.574 | 0.450 | 0.646 | 0.610 | 0.537 | 0.686 |

**Situational invariance** (mean |Δθ| per tired / raining / too-far decline, must be 0): all learners 0 ✔

## L5 Mirror Test

| Learner | Kendall τ [95 % CI] |
|---|---|
| oracle (ceiling) | 1.000 [1.000, 1.000] |
| bandit, entropy probes | 0.679 [0.667, 0.692] |
| bandit (UCB) | 0.670 [0.658, 0.682] |
| bandit, random probes | 0.667 [0.654, 0.680] |
| fusion (bandit + AI) | 0.664 [0.618, 0.705] |
| bandit, Thompson probes | 0.663 [0.650, 0.675] |
| bandit, no exploration | 0.653 [0.641, 0.666] |
| bandit + pair likings | 0.653 [0.641, 0.665] |
| direct prompting, GPT-5.6 Terra (ChatGPT-style) | 0.607 [0.498, 0.698] |
| direct prompting, Gemini 3.8 Flash | 0.517 [0.394, 0.649] |
| few-shot AI | 0.469 [0.395, 0.531] |
| chain-of-thought AI | 0.345 [0.217, 0.463] |
| static prior | 0.239 [0.216, 0.262] |
| random (floor) | 0.000 [0.000, 0.000] |
| passthrough | – [–, –] |

## Same-trips check (the 15 trips the AI learners played)

The AI learners are scored on this subset (cost); the free learners on the whole population. Here every learner is on the same trips (hit rate, rounds 6+). Paired Wilcoxon of the winner against each learner on clean (Holm-corrected).

| Learner | clean | noise_0.2 | storm | trips | winner − learner (clean) | p (Holm) |
|---|---:|---:|---:|---:|---:|---:|
| oracle (ceiling) | 0.847 | 0.735 | 0.861 | 15 | – | – |
| fusion (bandit + AI) | 0.828 | 0.704 | 0.798 | 15 | -0.057 | 0.060 |
| bandit, random probes | 0.798 | 0.696 | 0.755 | 15 | -0.026 | 0.289 |
| bandit, Thompson probes | 0.781 | 0.675 | 0.755 | 15 | -0.009 | 1.000 |
| bandit, no exploration | 0.775 | 0.659 | 0.737 | 15 | -0.004 | 1.000 |
| bandit + pair likings | 0.773 | 0.668 | 0.752 | 15 | -0.002 | 1.000 |
| bandit (UCB) | 0.771 | 0.667 | 0.778 | 15 | 0.000 | 1.000 |
| bandit, entropy probes | 0.771 | 0.671 | 0.767 | 15 | – | – |
| chain-of-thought AI | 0.728 | 0.666 | 0.683 | 15 | 0.043 | 0.863 |
| few-shot AI | 0.717 | 0.690 | 0.696 | 15 | 0.054 | 0.382 |
| direct prompting, Gemini 3.8 Flash | 0.708 | – | 0.691 | 15 | – | – |
| direct prompting, GPT-5.6 Terra (ChatGPT-style) | 0.702 | – | – | 15 | – | – |
| static prior | 0.678 | 0.649 | 0.681 | 15 | 0.093 | 0.060 |
| passthrough | 0.678 | 0.649 | 0.681 | 15 | – | – |
| random (floor) | 0.673 | 0.620 | 0.663 | 15 | 0.099 | 0.002 |

## Power check, clean: fusion (bandit + AI) on all 40 trips it played

Every trip fusion (bandit + AI) played in `clean` (archetypes × seeds + Monte Carlo travellers), each learner on the same trips; paired Wilcoxon, Holm-corrected; difference = fusion (bandit + AI) − learner, mean hit rate rounds 6+ with a 95 % bootstrap CI.

fusion (bandit + AI): 0.865

| Learner | hit rate | difference [95 % CI] | p (Holm) | r (rank-biserial) |
|---|---:|---|---:|---:|
| oracle (ceiling) | 0.902 | -0.037 [-0.051, -0.023] | – | – |
| bandit, random probes | 0.841 | 0.024 [0.009, 0.041] | 0.013 | 0.46 |
| bandit, Thompson probes | 0.832 | 0.033 [0.016, 0.051] | 0.003 | 0.56 |
| bandit + pair likings | 0.824 | 0.041 [0.021, 0.058] | 0.001 | 0.63 |
| bandit, no exploration | 0.823 | 0.042 [0.023, 0.061] | 0.001 | 0.63 |
| bandit, entropy probes | 0.821 | 0.044 [0.027, 0.063] | 0.000 | 0.70 |
| bandit (UCB) | 0.820 | 0.045 [0.024, 0.067] | 0.001 | 0.65 |
| static prior | 0.692 | 0.173 [0.141, 0.206] | 0.000 | 0.99 |
| random (floor) | 0.678 | 0.187 [0.155, 0.219] | 0.000 | 0.99 |

## Power check, drift: fusion (bandit + AI) on all 28 trips it played

Every trip fusion (bandit + AI) played in `drift` (archetypes × seeds + Monte Carlo travellers), each learner on the same trips; paired Wilcoxon, Holm-corrected; difference = fusion (bandit + AI) − learner, mean hit rate rounds 6+ with a 95 % bootstrap CI.

fusion (bandit + AI): 0.803

| Learner | hit rate | difference [95 % CI] | p (Holm) | r (rank-biserial) |
|---|---:|---|---:|---:|
| oracle (ceiling) | 0.937 | -0.134 [-0.164, -0.107] | – | – |
| bandit, entropy probes | 0.811 | -0.008 [-0.035, 0.020] | 1.000 | -0.19 |
| bandit, no exploration | 0.808 | -0.005 [-0.026, 0.016] | 1.000 | -0.09 |
| bandit, random probes | 0.808 | -0.005 [-0.028, 0.020] | 1.000 | -0.13 |
| bandit + pair likings | 0.800 | 0.003 [-0.020, 0.027] | 1.000 | 0.02 |
| bandit, Thompson probes | 0.799 | 0.004 [-0.019, 0.029] | 1.000 | 0.03 |
| bandit (UCB) | 0.797 | 0.006 [-0.017, 0.031] | 1.000 | 0.01 |
| static prior | 0.574 | 0.229 [0.187, 0.275] | 0.000 | 1.00 |
| random (floor) | 0.559 | 0.244 [0.195, 0.294] | 0.000 | 1.00 |

## The direct-prompting ("ChatGPT-style") baseline on its 15 trips

GPT-5.6 Terra reads the typed interests and the WHOLE answer history and scores the cards; no learning method (DECISIONS #143). Each learner on the same trips; difference = learner − baseline (hit rate, rounds 6+, 95 % bootstrap CI); paired Wilcoxon, Holm-corrected.

Direct prompting (GPT-5.6 Terra): 0.702

| Learner | hit rate | learner − baseline [95 % CI] | p (Holm) |
|---|---:|---|---:|
| oracle (ceiling) | 0.847 | 0.145 [0.118, 0.171] | – |
| fusion (bandit + AI) | 0.828 | 0.126 [0.092, 0.151] | 0.002 |
| bandit, random probes | 0.798 | 0.095 [0.052, 0.138] | 0.034 |
| bandit, Thompson probes | 0.781 | 0.079 [0.041, 0.120] | 0.034 |
| bandit, no exploration | 0.775 | 0.073 [0.044, 0.102] | 0.007 |
| bandit + pair likings | 0.773 | 0.071 [0.041, 0.102] | 0.007 |
| bandit (UCB) | 0.771 | 0.069 [0.014, 0.122] | 0.181 |
| bandit, entropy probes | 0.771 | 0.069 [0.025, 0.113] | 0.106 |
| chain-of-thought AI | 0.728 | 0.026 [-0.004, 0.055] | 0.675 |
| few-shot AI | 0.717 | 0.015 [-0.017, 0.048] | 0.715 |
| direct prompting, Gemini 3.8 Flash | 0.708 | 0.005 [-0.023, 0.032] | 0.720 |
| static prior | 0.678 | -0.024 [-0.057, 0.009] | 0.675 |
| random (floor) | 0.673 | -0.030 [-0.062, -0.002] | 0.365 |

## Ablation: the situational / taste split

`storm` (half the answers are situational declines: tired, raining, too far) as the app runs it (they teach nothing) vs `storm_nosplit` (the same answers reach the learner as "not interested"). Same travellers, seeds and answers; the hit rate counts taste answers only in both.

| Learner | trips | hit rate, split | hit rate, no split | Δ [95 % CI] | p | |Δθ| per situational decline (split / no split) | Mirror τ (split / no split) | true loves ended avoided (split / no split) |
|---|---:|---:|---:|---|---:|---|---|---|
| oracle (ceiling) | 1025 | 0.905 | 0.905 | 0.000 [0.000, 0.000] | – | – / – | 1.000 / 1.000 | 0.000 / 0.000 |
| bandit, entropy probes | 1025 | 0.804 | 0.760 | 0.045 [0.033, 0.058] | 0.000 | 0.000 / 0.199 | 0.627 / 0.334 | 0.011 / 0.967 |
| bandit (UCB) | 1025 | 0.804 | 0.761 | 0.044 [0.030, 0.056] | 0.000 | 0.000 / 0.199 | 0.622 / 0.331 | 0.010 / 0.967 |
| bandit, random probes | 1025 | 0.804 | 0.758 | 0.046 [0.032, 0.061] | 0.001 | 0.000 / 0.197 | 0.616 / 0.332 | 0.011 / 0.970 |
| bandit, Thompson probes | 1025 | 0.799 | 0.752 | 0.047 [0.032, 0.063] | 0.000 | 0.000 / 0.196 | 0.601 / 0.334 | 0.012 / 0.968 |
| bandit, no exploration | 1025 | 0.798 | 0.757 | 0.042 [0.028, 0.058] | 0.009 | 0.000 / 0.194 | 0.601 / 0.339 | 0.009 / 0.968 |
| bandit + pair likings | 1025 | 0.798 | 0.763 | 0.036 [0.022, 0.050] | 0.061 | 0.000 / 0.194 | 0.600 / 0.341 | 0.008 / 0.971 |
| static prior | 1025 | 0.684 | 0.684 | 0.000 [0.000, 0.000] | – | 0.000 / 0.000 | 0.239 / 0.239 | 0.000 / 0.000 |
| passthrough | 1025 | 0.684 | 0.684 | 0.000 [0.000, 0.000] | – | 0.000 / 0.000 | – / – | 0.000 / 0.000 |
| random (floor) | 1025 | 0.681 | 0.681 | 0.000 [0.000, 0.000] | – | 0.000 / 0.000 | 0.000 / 0.000 | 0.000 / 0.000 |

## Calibration of the fit estimates (clean)

The app shows each card's fit estimate. ECE = Σ_k (n_k / N) · |mean estimate in bin k − accept rate in bin k| over 10 bins (0 = perfectly calibrated); Brier = mean (p − y)². Answered cards with an estimate.

| Learner | ECE | Brier | answered cards |
|---|---:|---:|---:|
| oracle (ceiling) | 0.005 ≈ | 0.124 | 103469 |
| random (floor) | 0.038 ≈ | 0.233 | 103419 |
| static prior | 0.040 ≈ | 0.229 | 103557 |
| fusion (bandit + AI) | 0.055 ≈ | 0.166 | 3892 |
| bandit, entropy probes | 0.080 ≈ | 0.176 | 100505 |
| bandit, Thompson probes | 0.081 ≈ | 0.178 | 101460 |
| bandit (UCB) | 0.081 ≈ | 0.177 | 101017 |
| bandit, no exploration | 0.081 ≈ | 0.179 | 101792 |
| bandit, random probes | 0.082 ≈ | 0.177 | 101024 |
| bandit + pair likings | 0.082 ≈ | 0.178 | 101792 |
| few-shot AI | 0.085 ≈ | 0.211 | 1489 |
| direct prompting, Gemini 3.8 Flash | 0.111 | 0.213 | 1505 |
| chain-of-thought AI | 0.112 ≈ | 0.222 | 1480 |
| direct prompting, GPT-5.6 Terra (ChatGPT-style) | 0.133 | 0.224 | 1497 |

≈: episodes run before the bin means were logged; their bins use the bin centre.

## Weight sensitivity (is the winner an artefact of the weights?)

| Weights | winner | P(win) | top 3 (total) |
|---|---|---:|---|
| equal | bandit, entropy probes | 0.40 | bandit, entropy probes (71.5), bandit (UCB) (71.5), bandit, Thompson probes (70.9) |
| accuracy first (L1 ×3) | bandit, entropy probes | 0.31 | fusion (bandit + AI) (73.1), bandit, entropy probes (73.1), bandit (UCB) (73.0) |
| discovery first (L2 ×3) | bandit (UCB) | 0.53 | bandit (UCB) (67.5), bandit, entropy probes (67.4), bandit, Thompson probes (67.0) |
| robustness first (L3, L4 ×3) | fusion (bandit + AI) | 0.78 | fusion (bandit + AI) (71.3), bandit (UCB) (68.8), bandit, entropy probes (68.6) |
| understanding first (L5 ×3) | bandit, entropy probes | 0.66 | bandit, entropy probes (70.6), bandit (UCB) (70.4), bandit, Thompson probes (69.7) |
| cost first (P ×3) | bandit, entropy probes | 0.55 | bandit, entropy probes (78.7), bandit (UCB) (78.6), bandit, Thompson probes (78.1) |
| no practicality (P = 0) | fusion (bandit + AI) | 1.00 | fusion (bandit + AI) (71.0), bandit, entropy probes (65.8), bandit (UCB) (65.8) |
| no plot twist (L3 = 0) | bandit, entropy probes | 0.87 | bandit, entropy probes (71.6), bandit (UCB) (71.3), bandit, random probes (70.7) |

## Script-detected failure cases (clean)

| Learner | trips worse than the random board on the same trip | by stratum | themes shown (learner / random, same trips) | boards without estimates |
|---|---:|---|---|---:|
| fusion (bandit + AI) | 1 / 40 (2 %) | mc_typical 1 | 9.6 / 9.6 | 2 / 1000 |
| bandit, entropy probes | 104 / 1025 (10 %) | E 1, mc_typical 103 | 10.5 / 10.5 | – |
| bandit (UCB) | 106 / 1025 (10 %) | D 1, E 1, mc_typical 104 | 10.5 / 10.5 | – |
| bandit, Thompson probes | 108 / 1025 (11 %) | mc_typical 108 | 10.5 / 10.5 | – |
| bandit, random probes | 126 / 1025 (12 %) | C 1, D 1, mc_typical 124 | 10.5 / 10.5 | – |
| bandit + pair likings | 126 / 1025 (12 %) | mc_typical 126 | 10.5 / 10.5 | – |
| bandit, no exploration | 127 / 1025 (12 %) | mc_typical 127 | 10.5 / 10.5 | – |
| chain-of-thought AI | 2 / 15 (13 %) | A 1, B 1 | 8.4 / 8.4 | 0 / 375 |
| few-shot AI | 3 / 15 (20 %) | A 1, B 1, D 1 | 8.4 / 8.4 | 0 / 375 |
| direct prompting, Gemini 3.8 Flash | 4 / 15 (27 %) | A 2, B 1, E 1 | 8.4 / 8.4 | 0 / 375 |
| direct prompting, GPT-5.6 Terra (ChatGPT-style) | 4 / 15 (27 %) | A 1, D 1, E 2 | 8.4 / 8.4 | 0 / 375 |
| static prior | 500 / 1025 (49 %) | A 4, B 2, C 1, E 3, mc_typical 490 | 10.5 / 10.5 | – |

## L6 Method Actor

Scale: INVALID: the oracle (0.755) does not beat random (0.879) on accepts, so the actor's decisions do not follow the written taste; not scored.

| Learner | exploit accept r4–10 [95 % CI] | actor fit 1–5 [95 % CI] | score | episodes | mock |
|---|---|---|---:|---:|---|
| oracle (ceiling) | 0.755 [0.670, 0.827] | 3.46 [3.27, 3.62] | – | 24 | False |
| fusion (bandit + AI) | 0.851 [0.800, 0.901] | 3.36 [3.19, 3.52] | – | 24 | False |
| bandit (UCB) | 0.855 [0.801, 0.903] | 3.34 [3.15, 3.52] | – | 24 | False |
| bandit, entropy probes | 0.838 [0.782, 0.892] | 3.33 [3.14, 3.51] | – | 24 | False |
| random (floor) | 0.879 [0.837, 0.924] | 3.26 [3.06, 3.43] | – | 24 | False |

## L8 Adaptability sweep (TUNE population, not scored)

| Condition | Learner | hit rate | recovery |
|---|---|---:|---:|
| adapt_balanced_clean | bandit (UCB) | 0.855 | – |
| adapt_balanced_clean | bandit, no exploration | 0.849 | – |
| adapt_balanced_clean | bandit, random probes | 0.851 | – |
| adapt_balanced_clean | bandit, entropy probes | 0.855 | – |
| adapt_balanced_clean | bandit, Thompson probes | 0.850 | – |
| adapt_balanced_clean | bandit + pair likings | 0.852 | – |
| adapt_balanced_drift | bandit (UCB) | 0.793 | 1.2 |
| adapt_balanced_drift | bandit, no exploration | 0.785 | 1.2 |
| adapt_balanced_drift | bandit, random probes | 0.790 | 1.2 |
| adapt_balanced_drift | bandit, entropy probes | 0.797 | 1.2 |
| adapt_balanced_drift | bandit, Thompson probes | 0.792 | 1.2 |
| adapt_balanced_drift | bandit + pair likings | 0.788 | 1.2 |
| adapt_flexible_clean | bandit (UCB) | 0.866 | – |
| adapt_flexible_clean | bandit, no exploration | 0.863 | – |
| adapt_flexible_clean | bandit, random probes | 0.866 | – |
| adapt_flexible_clean | bandit, entropy probes | 0.867 | – |
| adapt_flexible_clean | bandit, Thompson probes | 0.865 | – |
| adapt_flexible_clean | bandit + pair likings | 0.863 | – |
| adapt_flexible_drift | bandit (UCB) | 0.814 | 1.1 |
| adapt_flexible_drift | bandit, no exploration | 0.807 | 1.1 |
| adapt_flexible_drift | bandit, random probes | 0.811 | 1.0 |
| adapt_flexible_drift | bandit, entropy probes | 0.815 | 1.0 |
| adapt_flexible_drift | bandit, Thompson probes | 0.808 | 1.2 |
| adapt_flexible_drift | bandit + pair likings | 0.811 | 1.0 |
| adapt_rigid_clean | bandit (UCB) | 0.833 | – |
| adapt_rigid_clean | bandit, no exploration | 0.828 | – |
| adapt_rigid_clean | bandit, random probes | 0.830 | – |
| adapt_rigid_clean | bandit, entropy probes | 0.839 | – |
| adapt_rigid_clean | bandit, Thompson probes | 0.831 | – |
| adapt_rigid_clean | bandit + pair likings | 0.831 | – |
| adapt_rigid_drift | bandit (UCB) | 0.762 | 1.4 |
| adapt_rigid_drift | bandit, no exploration | 0.755 | 1.4 |
| adapt_rigid_drift | bandit, random probes | 0.761 | 1.3 |
| adapt_rigid_drift | bandit, entropy probes | 0.770 | 1.3 |
| adapt_rigid_drift | bandit, Thompson probes | 0.761 | 1.6 |
| adapt_rigid_drift | bandit + pair likings | 0.756 | 1.5 |

## L9 LLM-learner stability

| Learner | mean Kendall τ between repeats | pass^3 (same top-3) | boards | mock |
|---|---:|---:|---:|---|
| few-shot AI | 0.925 | 0.60 | 20 | False |
| chain-of-thought AI | 0.927 | 0.70 | 20 | False |
| fusion (bandit + AI) | 0.943 | 0.65 | 20 | False |

## Practicality

| Learner | $ / board | latency p50 / p95 (s) | failure | explanation | pass^k | score |
|---|---:|---|---:|---|---:|---:|
| static prior | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| random (floor) | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit + pair likings | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit, no exploration | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit, Thompson probes | 0.00000 | 0.000 / 0.001 | 0.00 | template | 1.00 | 100 |
| bandit, entropy probes | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit (UCB) | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit, random probes | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| fusion (bandit + AI) | 0.00196 | 2.798 / 6.209 | 0.00 | template | 0.65 | 57 |
| few-shot AI | 0.00218 | 3.015 / 7.028 | 0.00 | template | 0.60 | 52 |
| chain-of-thought AI | 0.00388 | 6.113 / 7.245 | 0.00 | template | 0.70 | 42 |
| passthrough | 0.00000 | 0.000 / 0.000 | – | template | 1.00 | – |
| direct prompting, Gemini 3.8 Flash | 0.00431 | 2.962 / 4.007 | 0.00 | template | – | – |
| direct prompting, GPT-5.6 Terra (ChatGPT-style) | 0.01490 | 3.543 / 4.798 | 0.00 | template | – | – |

## Statistics (L1, travellers as blocks)

Friedman χ² = 624.6, p = 1.2e-130, 205 travellers; Nemenyi CD = 0.73 ranks.

| Learner | average rank |
|---|---:|
| bandit, entropy probes | 3.25 |
| bandit (UCB) | 3.38 |
| bandit, Thompson probes | 3.64 |
| bandit, random probes | 3.65 |
| bandit + pair likings | 3.93 |
| bandit, no exploration | 3.97 |
| static prior | 7.02 |
| random (floor) | 7.15 |

Wilcoxon signed-rank vs the leader (bandit, entropy probes), Holm-corrected:

| Learner | n | p (Holm) | rank-biserial r |
|---|---:|---:|---:|
| random (floor) | 205 | 2.5e-33 | 0.98 |
| static prior | 205 | 7.7e-33 | 0.98 |
| bandit, no exploration | 205 | 0.00068 | 0.32 |
| fusion (bandit + AI) | 30 | 0.0029 | -0.70 |
| bandit + pair likings | 205 | 0.0056 | 0.27 |
| bandit, Thompson probes | 205 | 0.17 | 0.17 |
| bandit, random probes | 205 | 0.24 | 0.15 |
| bandit (UCB) | 205 | 0.38 | 0.09 |
| few-shot AI | 5 | 0.38 | 0.73 |
| chain-of-thought AI | 5 | 0.38 | 0.87 |

AI learners play the 5 archetypes × 3 seeds (cost; + the Monte Carlo travellers of `--ai-mc` where run); their 0–100 anchors use the same trips. Regret is per board of 3 exploit cards (DECISIONS #143). Every number here is a **simulation** (DECISIONS #135–#137, #143). Merged runs: ablation, power-real, direct-real, direct-storm.
