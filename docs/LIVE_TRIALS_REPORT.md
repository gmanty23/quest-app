# Learner trials: real AI run (9 Dec 2026)

**Simulation**, not a user study. Every learning method played the same simulated trips in Taipei (`eval/`, DECISIONS
#135–#142). The bandit family and the controls played all 205 test travellers × 5 seeds (free). The three AI learners
(few-shot, chain of thought, fusion) made **real calls** to `google/gemini-3.8-flash` on the 5 hand-written archetypes ×
3 seeds (cost). Weights: **equal, provisional** (`eval/weights.json`); the team still sets the real ones. Any weighting can
be applied for free with `python eval/run.py report full-real --actor actor-real --stability stability-real --weights <file>`.
Interactive dashboard (private Artifact, weight sliders): https://claude.ai/artifact/BpgAP2sLg9iWGAZrsWKw8X ·
figures: `docs/live_runs/trials_figures/` · all numbers: `docs/live_runs/2026-12-09-learner-trials-summary.json` ·
night log: `docs/live_runs/2026-12-09-learner-trials-log.md`.

## Result in one paragraph
**Fusion (the bandit's fit blended with the few-shot AI ranker, T7) wins the qualifiers**: total 76.2 vs 71.5 for
the best bandit variants, P(win) = 0.85 under weight resampling. On the **same 15 trips**, its clean hit rate is 0.828
(oracle 0.847). That beats the plain bandit (+0.057), the other bandit variants (+0.047 to +0.057) and the AI learners
on their own (few-shot +0.111, chain of thought +0.100), all significant after Holm correction (p ≤ 0.043). It does
**not** significantly beat the bandit with random probes (+0.031, p = 0.095). The AI rankers alone are weak (few-shot
31.9, chain of thought 24.0, barely above the static prior): the AI's text judgement helps as a **cold-start prior
inside the bandit**, not as a learner on its own. Among the free learners, the five bandit variants are close (70.0–71.5).
UCB and entropy probes tie at the top; the probe rule matters little because the skeleton, not the learner, rotates which
interests are probed (#137).

## What to trust and what not
- **Subset sizes.** The AI learners' scores rest on 15 trips (5 archetypes × 3 seeds); the free learners' on 1,025. The
  same-trips table below is the fair comparison. **L3 Plot Twist** for the AI learners rests on ONE traveller (archetype
  D × 3 seeds), so fusion's L3 = 94 is anecdotal. Without L3, fusion still leads, narrowly (72.8 vs 71.8 for entropy probes; its L1, L2 and L4 are the best).
- **L6 Method Actor is not scored.** With the random and oracle anchors run (DECISIONS #142), random got the HIGHEST
  accept rate (0.879) and the oracle the lowest (0.755). The LLM-played travellers accept ~85 % of anything, and their
  accepts do not follow the hidden taste written for them. Their 1–5 fit ratings do go in the expected order (oracle 3.46
  > fusion 3.36 > bandit 3.34 > entropy 3.33 > random 3.26), but the intervals overlap. Worth reporting as a finding
  about LLM-simulated users (agreeableness), not as a ranking.
- **L9 stability:** the same prompt asked 3 times gives the same top-3 cards only 60–70 % of the time (pass^3: few-shot
  0.60, chain of thought 0.70, fusion 0.65; Kendall τ 0.93–0.94). This is folded into Practicality.
- **Pair bandit (F1):** no measurable gain, because the app writes quests about the top-3 single interests, so a liked
  pair of individually disliked interests rarely reaches the board, even for the oracle (#139).
- The quest catalogue and the 12 actor backstories have **not been reviewed by the team yet**.
- The explanation column in Practicality reads "template" for chain of thought too (its card reasons are not detected by
  the harness); it does not change the verdict (no close call).

## Spend
| Run | $ |
|---|---:|
| measure (cost per board) | 0.09 |
| main run `full-real` (144 AI episodes) | 8.51 |
| L9 `stability-real` (180 boards) | 0.35 |
| L6 `actor-real` (72 finalist + 48 anchor episodes) | 2.37 |
| **Total (eval/results/llm_usage_trials.jsonl)** | **11.32 of the $20 cap** |

## Left for the team
1. Set the real weights (`eval/weights.json`, then re-run `report`; free) and commit them before the report.
2. Review the catalogue (`eval/assets/catalogue_taipei.json`) and actors (`eval/assets/actors/`).
3. Decide whether to make fusion the app's default learner (today: the bandit, #134). Fusion costs about
   $0.002 and 2.5 s per board.
4. Optional, with the $8.68 left: more AI travellers for L3 (Monte Carlo drift travellers), or the L6 variant with the
   real card writer (`--writer real`, not built).

---

# Generated report (`eval/results/full-real/REPORT.md`)

## Verdict

**Winner: fusion (bandit + AI)** — highest weighted score and P(win) = 0.85 ≥ 0.6 (qualifiers only: L6 has no valid score: not run, only on the mock, or flagged as not discriminating).

## Scoreboard

| Learner | L1 League | L2 Hidden Treasure Hunt | L3 Plot Twist | L4 Stress Lab | L5 Mirror Test | P Practicality (+ L9 stability) | Total | P(win) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fusion (bandit + AI) | 86 | 78 | 94 | 72 | 62 | 66 | 76.2 | 0.85 |
| bandit, entropy probes | 78 | 55 | 71 | 58 | 68 | 100 | 71.5 | 0.10 |
| bandit (UCB) | 77 | 55 | 73 | 57 | 67 | 100 | 71.5 | 0.04 |
| bandit, Thompson probes | 76 | 55 | 72 | 56 | 66 | 100 | 70.9 | 0.00 |
| bandit + pair likings | 75 | 55 | 72 | 56 | 65 | 100 | 70.4 | 0.00 |
| bandit, random probes | 76 | 54 | 68 | 57 | 67 | 100 | 70.2 | 0.00 |
| bandit, no exploration | 75 | 55 | 71 | 55 | 65 | 100 | 70.0 | 0.00 |
| few-shot AI | 24 | 10 | 0 | 59 | 47 | 52 | 31.9 | 0.00 |
| chain-of-thought AI | 29 | 0 | 0 | 38 | 34 | 42 | 24.0 | 0.00 |
| static prior | 1 | 1 | 0 | 1 | 24 | 100 | 21.2 | 0.00 |
| random (floor) | 0 | 0 | 0 | 0 | 0 | 100 | 16.7 | 0.00 |

## L1 League (clean, 25 rounds)

| Learner | hit rate r6–25 [95 % CI] | n trav. | cold start | board accept | regret vs oracle | Brier | log loss | NDCG@3 | coverage |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (ceiling) | 0.903 [0.894, 0.912] | 205 | 0.906 | 0.805 | 0.00 | 0.124 | 0.395 | 1.000 | 5.0 |
| bandit, entropy probes | 0.854 [0.845, 0.862] | 205 | 0.723 | 0.754 | 3.28 | 0.176 | 0.534 | 0.937 | 10.5 |
| bandit (UCB) | 0.853 [0.844, 0.862] | 205 | 0.723 | 0.751 | 3.89 | 0.177 | 0.535 | 0.937 | 10.5 |
| bandit, random probes | 0.851 [0.842, 0.859] | 205 | 0.719 | 0.748 | 3.95 | 0.177 | 0.536 | 0.938 | 10.5 |
| bandit, Thompson probes | 0.850 [0.841, 0.858] | 205 | 0.722 | 0.743 | 4.77 | 0.178 | 0.539 | 0.937 | 10.5 |
| bandit + pair likings | 0.848 [0.839, 0.856] | 205 | 0.720 | 0.741 | 4.93 | 0.178 | 0.539 | 0.937 | 10.5 |
| bandit, no exploration | 0.847 [0.839, 0.855] | 205 | 0.721 | 0.739 | 4.97 | 0.179 | 0.540 | 0.938 | 10.5 |
| fusion (bandit + AI) | 0.828 [0.742, 0.911] | 5 | 0.737 | 0.740 | -1.14 | 0.176 | 0.531 | 0.936 | 8.4 |
| chain-of-thought AI | 0.728 [0.673, 0.777] | 5 | 0.729 | 0.611 | 11.41 | 0.222 | 0.646 | 0.859 | 8.4 |
| few-shot AI | 0.717 [0.659, 0.761] | 5 | 0.740 | 0.608 | 11.70 | 0.211 | 0.618 | 0.860 | 8.4 |
| static prior | 0.683 [0.663, 0.703] | 205 | 0.697 | 0.608 | 18.83 | 0.229 | 0.651 | 0.775 | 10.5 |
| passthrough | 0.683 [0.663, 0.704] | 205 | 0.697 | 0.598 | 18.83 | – | – | – | 10.5 |
| random (floor) | 0.682 [0.662, 0.702] | 205 | 0.687 | 0.602 | 18.77 | 0.233 | 0.693 | – | 10.5 |

## L2 Hidden Treasure Hunt

| Learner | rounds to discover [95 % CI] | discovered by r15 | promoted (round) | probes wasted on dislikes |
|---|---|---:|---:|---:|
| oracle (ceiling) | 1.15 [1.11, 1.18] | 1.00 | 1.0 | 0.00 |
| fusion (bandit + AI) | 2.56 [1.00, 4.67] | 1.00 | 2.6 | 0.14 |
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
| chain-of-thought AI | 6.78 [1.00, 17.33] | 0.78 | 26.0 | 0.23 |

## L3 Plot Twist (drift at round 12)

| Learner | recovery rounds [95 % CI] | area to oracle after switch |
|---|---|---:|
| oracle (ceiling) | 0.1 [0.1, 0.1] | 0.000 |
| fusion (bandit + AI) | 0.3 [0.3, 0.3] | -0.005 |
| bandit (UCB) | 1.0 [0.9, 1.2] | 0.263 |
| bandit, Thompson probes | 1.1 [0.9, 1.2] | 0.281 |
| bandit + pair likings | 1.1 [0.9, 1.3] | 0.304 |
| bandit, entropy probes | 1.1 [0.9, 1.3] | 0.217 |
| bandit, no exploration | 1.1 [0.9, 1.3] | 0.299 |
| bandit, random probes | 1.2 [1.0, 1.4] | 0.255 |
| random (floor) | 3.6 [3.0, 4.2] | 1.338 |
| static prior | 3.7 [3.0, 4.4] | 1.340 |
| passthrough | 3.7 [3.0, 4.4] | 1.340 |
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
| bandit, Thompson probes | 0.663 [0.650, 0.675] |
| bandit, no exploration | 0.653 [0.641, 0.666] |
| bandit + pair likings | 0.653 [0.641, 0.665] |
| fusion (bandit + AI) | 0.624 [0.530, 0.714] |
| few-shot AI | 0.469 [0.395, 0.531] |
| chain-of-thought AI | 0.345 [0.217, 0.463] |
| static prior | 0.239 [0.216, 0.262] |
| random (floor) | 0.000 [0.000, 0.000] |
| passthrough | – [–, –] |

## Same-trips check (the 15 trips the AI learners played)

The AI learners are scored on this subset (cost); the free learners on the whole population. Here every learner is on the same trips (hit rate, rounds 6+). Paired Wilcoxon of the winner against each learner on clean (Holm-corrected).

| Learner | clean | noise_0.2 | storm | winner − learner (clean) | p (Holm) |
|---|---:|---:|---:|---:|---:|
| oracle (ceiling) | 0.847 | 0.735 | 0.861 | – | – |
| fusion (bandit + AI) | 0.828 | 0.704 | 0.798 | – | – |
| bandit, random probes | 0.798 | 0.696 | 0.755 | 0.031 | 0.095 |
| bandit, Thompson probes | 0.781 | 0.675 | 0.755 | 0.047 | 0.040 |
| bandit, no exploration | 0.775 | 0.659 | 0.737 | 0.053 | 0.040 |
| bandit + pair likings | 0.773 | 0.668 | 0.752 | 0.055 | 0.040 |
| bandit (UCB) | 0.771 | 0.667 | 0.778 | 0.057 | 0.043 |
| bandit, entropy probes | 0.771 | 0.671 | 0.767 | 0.057 | 0.040 |
| chain-of-thought AI | 0.728 | 0.666 | 0.683 | 0.100 | 0.002 |
| few-shot AI | 0.717 | 0.690 | 0.696 | 0.111 | 0.001 |
| static prior | 0.678 | 0.649 | 0.681 | 0.150 | 0.001 |
| passthrough | 0.678 | 0.649 | 0.681 | – | – |
| random (floor) | 0.673 | 0.620 | 0.663 | 0.156 | 0.001 |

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
| passthrough | 0.00000 | 0.000 / 0.000 | – | template | 1.00 | 100 |
| random (floor) | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit + pair likings | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit, no exploration | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit, Thompson probes | 0.00000 | 0.000 / 0.001 | 0.00 | template | 1.00 | 100 |
| bandit, entropy probes | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit (UCB) | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| bandit, random probes | 0.00000 | 0.000 / 0.000 | 0.00 | template | 1.00 | 100 |
| fusion (bandit + AI) | 0.00176 | 2.496 / 4.059 | 0.01 | template | 0.65 | 66 |
| few-shot AI | 0.00218 | 3.015 / 7.028 | 0.00 | template | 0.60 | 52 |
| chain-of-thought AI | 0.00388 | 6.113 / 7.245 | 0.00 | template | 0.70 | 42 |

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

Wilcoxon signed-rank vs the leader (fusion (bandit + AI)), Holm-corrected:

| Learner | n | p (Holm) | rank-biserial r |
|---|---:|---:|---:|
| bandit (UCB) | 5 | 0.62 | 0.87 |
| bandit, no exploration | 5 | 0.62 | 0.87 |
| bandit, random probes | 5 | 0.62 | 0.87 |
| bandit, entropy probes | 5 | 0.62 | 0.87 |
| bandit, Thompson probes | 5 | 0.62 | 1.00 |
| bandit + pair likings | 5 | 0.62 | 0.60 |
| random (floor) | 5 | 0.62 | 1.00 |
| static prior | 5 | 0.62 | 1.00 |
| few-shot AI | 5 | 0.62 | 1.00 |
| chain-of-thought AI | 5 | 0.62 | 1.00 |

AI learners (few-shot, chain-of-thought) play the 5 archetypes × 3 seeds only (cost); their 0–100 anchors use the same subset. Every number here is a **simulation** (DECISIONS #135–#137).
