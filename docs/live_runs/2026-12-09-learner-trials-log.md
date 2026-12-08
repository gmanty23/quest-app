# Learner trials: overnight progress log (9 Dec 2026)

Plan: commit → pair bandit (F1) → fusion (T7) → harness changes for real runs → free rerun → real ablation → wrap up.
Authorized by the owner (cap $20 for all real trial runs, DECISIONS #138). Commit after every stage.

**Next to run (if stopped):** Stage 5.3 `python eval/run.py run --profile full --real --name full-real --cap 20 --ai-workers 6` (resumes).

| Stage | Status | Commit / run | Notes |
|---|---|---|---|
| 0 Commit harness | done | 70afdf0 | |
| 1 `bandit_pairs` (F1) | done | (this commit) | small gain on pair tastes: the skeleton writes quests about single top interests (DECISIONS #139) |
| 2 `fusion` (T7) | done | (this commit) | rules gated / linear / logit; rule 4 + Hedge not built (DECISIONS #140) |
| 3 Harness for real runs | done | (this commit) | own usage file + one $20 cap, parallel AI episodes, failure gate (DECISIONS #141); interrupt + resume checked |
| 4 Free rerun + check | done | `full-mock` (92,994 episodes) | qualifiers (free, AI learners mock): bandit 71.5 = entropy 71.5 (P(win) .50 each) > Thompson 70.8 > pairs 70.4 > random probes 70.2 > no exploration 70.0; pairs on conj .781 vs bandit .780 (oracle .849) |
| 5 Real ablation | todo | `measure`, `full-real`, `stability-real`, `actor-real` | |
| 6 Wrap up | todo | | |

## Spend (real trial calls)
| Run | $ |
|---|---:|
| measure (11 boards × 3 AI learners) | 0.087 |
| total | 0.087 |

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
