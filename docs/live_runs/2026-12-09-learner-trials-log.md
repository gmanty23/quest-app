# Learner trials: overnight progress log (9 Dec 2026)

Plan: commit → pair bandit (F1) → fusion (T7) → harness changes for real runs → free rerun → real ablation → wrap up.
Authorized by the owner (cap $20 for all real trial runs, DECISIONS #138). Commit after every stage.

**Next to run:** Stage 4: `python eval/run.py run --profile full --name full-mock` (resume adds the new learners), then `report full-mock`.

| Stage | Status | Commit / run | Notes |
|---|---|---|---|
| 0 Commit harness | done | 70afdf0 | |
| 1 `bandit_pairs` (F1) | done | (this commit) | small gain on pair tastes: the skeleton writes quests about single top interests (DECISIONS #139) |
| 2 `fusion` (T7) | done | (this commit) | rules gated / linear / logit; rule 4 + Hedge not built (DECISIONS #140) |
| 3 Harness for real runs | done | (this commit) | own usage file + one $20 cap, parallel AI episodes, failure gate (DECISIONS #141); interrupt + resume checked |
| 4 Free rerun + check | todo | `full-mock` (resume) | |
| 5 Real ablation | todo | `measure`, `full-real`, `stability-real`, `actor-real` | |
| 6 Wrap up | todo | | |

## Spend (real trial calls)
| Run | $ |
|---|---:|
| total | 0.00 |

## Resume instructions
Every eval command resumes: re-run it with the same `--name` (finished episodes are skipped, real calls are cached).

## Events
- 01:30 Stage 0 done (70afdf0).
- 01:56 Stage 1 done: bandit_pairs + tests (860 backend tests pass, frontend green).
- 02:10 Stage 2 done: fusion + tests (868 backend tests pass).
- 02:20 Stage 3 done: 874 backend tests pass; smoke run, Ctrl-C in the parallel AI phase and resume checked (no duplicates).
