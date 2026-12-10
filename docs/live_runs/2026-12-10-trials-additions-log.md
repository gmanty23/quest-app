# Trials additions (10 Dec 2026): progress log

Plan: the M4 additions approved on 10 Dec (DECISIONS #143). Trials cap raised from $20 to **$25** by the owner
(spent before today: $11.32). Every command runs from the repo root with the `quest` env.

| Step | Status | Command | Spend |
|---|---|---|---:|
| 1 Regret check | done: a metric bug (raw sum over a varying number of exploit cards); fixed per 3 cards | — | $0 |
| code (ablation switch, ECE, power check, weight sensitivity, failures, llm_direct, --ai-mc, --merge) | done, commit 83d94c6 | — | $0 |
| 2 Split ablation | done: `run --profile full --name ablation --conditions storm_nosplit --learners <bandit family + controls + oracle>` (10,250 episodes, 21 s) | free | $0 |
| 6a measure direct learners | done: Terra $0.0098 / board, Flash $0.0030 / board (10 rounds) | `measure --real --cap 25 --learners llm_direct_flash llm_direct` | $0.13 |
| 7+8 fusion power (clean + drift, 25 MC travellers each, seed 0) | done, 56 episodes, 0 failed | `run --profile full --real --cap 25 --name power-real --learners fusion --conditions clean drift --ai-seeds 0 --ai-mc 25 --ai-workers 8` | $2.90 |
| 6 direct baselines (archetypes × 3 seeds, clean) | done, 30 episodes | `run --profile full --real --cap 25 --name direct-real --learners llm_direct_flash llm_direct --conditions clean --ai-workers 8` | $7.67 |
| 3, 4, 5 calibration, failure table, weight sensitivity | done: in the generated report; `docs/M4_FAILURE_CASES.md` | `report full-real --actor actor-real --stability stability-real --merge ablation power-real direct-real` | $0 |

**Total trials spend: $22.02 of the $25 cap.** Fixes made while reporting: Practicality is normalised over ranked
learners only, and the direct baselines are not ranked (`AI_BASELINES`). Results: `docs/LIVE_TRIALS_REPORT.md`.
Weights still provisional (equal): the team has to vote, or the report uses the sensitivity table.
