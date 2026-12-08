# Learner trials: overnight progress log (9 Dec 2026)

Plan: commit → pair bandit (F1) → fusion (T7) → harness changes for real runs → free rerun → real ablation → wrap up.
Authorized by the owner (cap $20 for all real trial runs, DECISIONS #138). Commit after every stage.

**Status: ALL STAGES DONE.** Next for the team: weights, catalogue / actor review, default learner (see `docs/LIVE_TRIALS_REPORT.md`).

| Stage | Status | Commit / run | Notes |
|---|---|---|---|
| 0 Commit harness | done | 70afdf0 | |
| 1 `bandit_pairs` (F1) | done | e0d0d21 | small gain on pair tastes: the skeleton writes quests about single top interests (DECISIONS #139) |
| 2 `fusion` (T7) | done | 0b3974b | rules gated / linear / logit; rule 4 + Hedge not built (DECISIONS #140) |
| 3 Harness for real runs | done | 8b64fbd | own usage file + one $20 cap, parallel AI episodes, failure gate (DECISIONS #141); interrupt + resume checked |
| 4 Free rerun + check | done | `full-mock` (92,994 episodes) | qualifiers (free, AI learners mock): bandit 71.5 = entropy 71.5 (P(win) .50 each) > Thompson 70.8 > pairs 70.4 > random probes 70.2 > no exploration 70.0; pairs on conj .781 vs bandit .780 (oracle .849) |
| 5 Real ablation | done | `measure`, `full-real`, `stability-real`, `actor-real` | fusion wins the qualifiers; L6 invalid (random > oracle), not scored (#142) |
| 6 Wrap up | done | (this commit) | `docs/LIVE_TRIALS_REPORT.md`, dashboard republished, figures in `docs/live_runs/trials_figures/` |

## Spend (real trial calls)
| Run | $ |
|---|---:|
| measure (11 boards × 3 AI learners) | 0.087 |
| full-real (144 AI episodes, 43 min) | 8.511 |
| stability-real (180 boards) | 0.349 |
| actor-real (72 finalist + 48 anchor episodes) | 2.368 |
| **total** (eval/results/llm_usage_trials.jsonl) | **11.315** |

## Resume instructions
Every eval command resumes: re-run it with the same `--name` (finished episodes are skipped, real calls are cached).

## Events
- 01:30 Stage 0 done (70afdf0).
- 01:56 Stage 1 done: bandit_pairs + tests (860 backend tests pass, frontend green).
- 02:10 Stage 2 done: fusion + tests (868 backend tests pass).
- 02:20 Stage 3 done: 874 backend tests pass; smoke run, Ctrl-C in the parallel AI phase and resume checked (no duplicates).
- 02:25 Stage 4 done: full-mock resumed (+10,233 episodes: bandit_pairs, fusion), report rebuilt.
- 02:30 Stage 5.1 measure done: fewshot $0.00207 / 3.0 s, chain_of_thoughts $0.00398 / 6.3 s, fusion $0.00185 / 2.6 s per board; 32 fresh calls, 0 failed. COST_PER_BOARD updated to these values.
- 02:31 Stage 5.2 budget gate: projected main $9.98 + L9 ≈ $0.47 + L6 ≈ $3.4 + spent $0.09 ≈ $14 < $18 → no reduction (AI seeds 0–2 kept).
- 02:32 Stage 5.3 started: full-real (all learners; the free ones rerun for free, the AI ones real).
- 03:20 Stage 5.3 done: full-real, $8.51, 0 stops. Stage 5.4 qualifiers: **fusion 76.3 (P(win) .86)** > entropy 71.5 = bandit 71.5 > Thompson 70.9 > pairs 70.4 > random probes 70.2 > no exploration 70.0 > few-shot 31.4 > CoT 22.5 > static 21.2. Check on the SAME subset (5 archetypes × seeds 0–2, 15 paired episodes): clean hit rate fusion .828 vs al_random .798, bandit .771, CoT .728, few-shot .717 (oracle .847); Wilcoxon fusion − bandit +.057, 12/15 wins, p = .022; fusion − al_random +.031, p = .095 (n.s.); fusion − few-shot +.111, p < .001. Drift has only 3 AI episodes (traveller D): anecdotal. Finalists for L6 (qualifier top 3): fusion, al_entropy, bandit.
- 03:05 Stage 5.5 stability-real done: 180/180 boards, $0.35.
- 03:20 Stage 5.6 actor-real finalists done (72 episodes, $1.52). Min-max scoring flipped the verdict on a statistical tie → anchors run (random + oracle, 48 episodes, $0.85): random 0.879 > oracle 0.755 on accepts → L6 flagged INVALID, not scored (DECISIONS #142).
- 03:30 Stage 6: same-trips check added to the report, F1 split (F1 / F1b), dashboard republished (https://claude.ai/artifact/BpgAP2sLg9iWGAZrsWKw8X), `docs/LIVE_TRIALS_REPORT.md` written. 876 backend tests pass. Total spend $11.32 of $20.
