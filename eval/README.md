# eval/ (stub): evaluation harness comes after the skeleton (task T8)

Nothing runs here yet. The skeleton only provides the **hooks** the harness will use (`docs/EVALUATION_PLAN.md`):

| Hook | Where | What it gives the harness |
|---|---|---|
| Saved candidate pool | `data/candidate_pool/<city>/<n>.json` (written for every board, gitignored; freeze one for the demo city with `git add -f`, task T9) | the verified candidates of a round, plus the situation (battery, anchor, constraints, bubbles sent) |
| Seeded RNG | `numpy.random.default_rng([state.seed, board_counter])`, passed to learners as `hist.rng` | identical runs for identical seeds |
| Learner interface | `backend/learners/base.py` (`score` / `select` / `update`, `History` with `sink=None` = in-memory) | run any learner without FastAPI or the event store |
| Board log | `BOARD_SHOWN` events: learner, scores, cost, latency, audit | per-board cost / latency / predictions |
| Usage log | `data/llm_usage.jsonl` | tokens, cost and prompt version per LLM call |
| Shared board helper | `app/selection.py: select_exploit_probe` | 3 exploit + 2 probe, identical across learners |

Planned layout: `eval/run.py` (loop in EVALUATION_PLAN.md), `eval/personas.py`, `eval/metrics.py`, `eval/results/` (gitignored).
