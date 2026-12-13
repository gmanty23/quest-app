# Quest Companion (HAICO Milestone 3) — instructions for Claude Code

## What this project is
A travel app that acts as an in-situ AI companion: it proposes short real-world "quests" in a city,
learns the traveller's preferences from every interaction, and adapts. Class project for
Human–AI Interaction & Collaboration (CSIE 5648, NTU). Team of 3. Deadline: **2 Dec 2026**.
English only (code, comments, UI, docs).

## Current phase
1. **Done: the SKELETON** (S0–S7 of `docs/SKELETON_SPEC.md`) **and Bubbles v2** (interests, drop, themes, similar-interest merging; one interest set per traveller since #95),
   Developer Mode v2 and the "Why this quest?" sheets. It implemented **no learning method** (only the `passthrough` placeholder); plug-ins so far: `bandit` (T1), `al_none` / `al_random` / `al_entropy` / `al_thompson` (T4, probe strategies on the bandit), `random` / `static` (T2 / T3 control baselines), `fewshot` (T5), `chain_of_thoughts` (T6), `fusion` (T7, bandit + few-shot), `bandit_pairs` (F1, pair likings), `llm_direct` / `llm_direct_flash` (M4 direct-prompting baseline, #143).
   The whole state on one page: `docs/SKELETON_BRIEFING.md`. Build history: `docs/SKELETON_PLAN.md`, `docs/BUBBLES_V2_PLAN.md`, `docs/NIGHT_REPORT.md` (historical).
2. **Now: learning-method plug-ins** picked from the task list in `docs/LEARNING_METHODS.md` (done: the bandit, plug-in A / T1, `backend/learners/bandit_ucb.py`; the active-learning probe strategies, B / T4, `backend/learners/active_learning.py`).
   Recipe and gotchas: `docs/HOW_TO_ADD_A_LEARNER.md`.
3. **Then: Milestone 4 evaluation** (presentation 16 Dec, report 24 Dec 2026): every test, owner and priority in `docs/MILESTONE4_TESTS.md` (learner tournament TE-L, AI-harness tests TE-H, user study vs ChatGPT + a rival app, deliverables); the learner part is designed in `docs/LEARNER_TRIALS.md` and **built** in `eval/` (task T8, DECISIONS #137, #138; how to run: `eval/README.md`).

## Read before working (on demand, not all at once)
- `docs/SKELETON_BRIEFING.md` — the current state of the app on one page: architecture, schemas, flows, algorithms, what is left. Start here.
- `docs/PROJECT_OVERVIEW.md` — product, features, course context, deliverables. Read once at the start.
- `docs/SKELETON_SPEC.md` — the original spec (data model, API, LLM calls); amendment notes at its top list where decisions changed it.
- `docs/HOW_TO_ADD_A_LEARNER.md` — read before adding a learner (note: a new learner object is created per call; state lives in bubbles or `hist.past`).
- `docs/POC_NOTES.md` — text summary of the POC screenshots + comments. Read this instead of the PDF
  (`docs/screenshots/poc-screens.pdf`); open the PDF only for visual details.
- `docs/LEARNING_METHODS.md` — read before touching `backend/learners/`.
- `docs/MILESTONE4_TESTS.md` — the Milestone 4 test list (what to run, baselines, metrics, owners). Brief + lecture in `reference/milestone 4/`.
- `docs/LEARNER_TRIALS.md` — read before touching `eval/` (the evaluation design; `docs/EVALUATION_PLAN.md` is the superseded first proposal).
- `docs/PROMPTS.md` — index and review status of every LLM prompt template.
- `docs/REFERENCES.md` — papers, class notes, verified citations, known corrections.
- `docs/DECISIONS.md` — decisions already taken. Append new ones there; never silently change one.

## Stack and layout
```
frontend/   React 19 + TypeScript + Vite + Tailwind v4 (+ a few shadcn-style components); pages/ components/ lib/ (api.ts is typed from the OpenAPI schema)
reference/lovable-poc/  READ-ONLY Lovable POC export (visual reference). Never edit, import from, or run it as the app.
docs/screenshots/poc-screens.pdf   POC screenshots with the team's comments
backend/    Python 3.11, FastAPI, Pydantic v2, numpy, openai SDK (pointed at OpenRouter), httpx
  app/main.py            FastAPI app; routes in routes_core / routes_board / routes_flows / routes_dev
  app/models.py          Pydantic data model (Bubble, Trip, Candidate, Card, Stamp, the 21 Event types, ...)
  app/state.py           reducer, replay, append-only Undo, Store (events.jsonl + user_state.json cache)
  app/signals.py         feedback → y / session constraints (no learning)
  app/controls.py        Keep / Restore / Drop / copy-a-trip's-interests (explicit user controls)
  app/selection.py       prompt bubbles (3 favourites + 2 probes) and the shared select_exploit_probe board helper
  app/board.py           prepare/commit a board, targeted retry, candidate pool;  app/flows.py: the feedback flow (+ wildcard answers)
  app/wildcard.py        the "Something new" card: tag checks, theme rotation, wildcard_ideas() extension point
  app/details.py         two-stage missions: quest_details on open / accept, stored as an event
  app/verifier.py        interest rules, hard filters, Nominatim geocoding, Haversine, caches
  app/llm.py             OpenRouter client, strict schemas, retry/fallback, usage log;  app/mock_llm.py: offline fixtures
  app/bubbles.py + similarity.py   the single entry point for creating interests (same / related / different, themes)
  app/suggest.py, pregen.py        background interest suggester; next board prepared in the background
  app/badges.py, explain.py        icons/themes lookup; plain-language labels for Developer Mode
  app/proofs.py          BeReal step photos: decode, check, store in data/photos/<trip_id>/ (DECISIONS #117)
  app/timing.py, photo_prompts.py  mission time estimates (#119); rule-based BeReal prompts per step (#120)
  app/trophies.py        tiered trophies derived from stamps and photos (#124)
  app/prompts/           DRAFT prompt templates (<call>.v1.txt)
  learners/              plug-in learners (base.py = Learner interface; passthrough.py = placeholder; __init__.py = registry)
  tests/                 pytest (913) + fixtures (mock quest banks, labelled bubble pairs, the test seed with 9 interests)
data/       cities/, seed_state.json (committed, a blank trip); user_state.json, events.jsonl, geo_cache.json, llm_usage.jsonl, candidate_pool/ (runtime, gitignored)
eval/       learner trials (T8): sim/ (catalogue, candidate generator, traveller), runner.py, trials/, metrics/stats/verdict, report/; assets/ (hand-written catalogue + actors, generated populations); results/ + cache/ gitignored
docs/       context documents (start with SKELETON_BRIEFING.md)
README.md   install, how it works, what the team does next, feature list with status (always up to date)
```

## Commands (keep this section updated as they are created)
- Install Python deps (Python 3.11, any conda env or venv): `pip install -r backend/requirements.lock` (exact tested versions; `requirements.txt` is the readable list). Node ≥ 22.12 for the frontend.
- Backend: `cd backend && uvicorn app.main:app --reload --port 8000`
- Backend tests: `cd backend && pytest -q` (always mock; `backend/.env` cannot change it)
- Live tests (REAL OpenRouter calls, cost money, opt-in): `cd backend && pytest -m live -s` (prints the run's cost; refuses to start below `LIVE_MIN_REMAINING_USD`)
- LLM budget: `LLM_BUDGET_USD` in `backend/.env` (default 5.0); spend = all-time `cost_usd` in `data/llm_usage.jsonl`
- Live smoke run (REAL calls, ~$0.004, writes `docs/LIVE_RUN_REPORT.md`): `cd backend && python scripts/live_smoke.py` (`--boards N`, `--no-write`)
- Real stamp pictures (REAL image calls, ~$0.04 each; stop the backend first, it writes `data/events.jsonl`): `cd backend && LLM_MOCK=0 python scripts/draw_stamps.py --stamps 3` (`--image-model <id>`, `--dry-run`); in the app the Full AI stamp is drawn on Complete (on by default, Developer Mode → System → *AI stamp pictures* turns it off, #128, #131)
- Live learner run (REAL calls, ~$0.06–0.10, every learner × 4 boards with a simulated traveller, writes `docs/LIVE_LEARNERS_REPORT.md`, harvests missions to `data/live_harvest/`): `cd backend && LLM_MOCK=0 GEO_MOCK=0 python scripts/live_learners.py` (`--learners ...`, `--boards N`, `--harvest N`, `--traveller generic|specific`, `--model <id>` / `--mission-model <id>` to A/B the card / full-mission writer, `--reasoning low|medium|high|none` the thinking effort, `--out <file>`, `--no-write`); add reviewed missions to the mock bank: `python scripts/live_learners.py --promote <harvest file> --pick 0 3 ...`
- Blind mission-writer A/B (REAL calls, ~$1.5–2, cap `--cap 3`, DECISIONS #129): `cd backend && LLM_MOCK=0 python scripts/mission_ab.py build` (cards + frozen sources, free), `... run --dry-run` (estimate), `LLM_MOCK=0 GEO_MOCK=0 python scripts/mission_ab.py run`, then `python scripts/mission_ab.py page` (blind rating page `rate.html` + `data.json`, published as an Artifact; picks saved per rater) and `python scripts/mission_ab.py score docs/live_runs/mission_ab/ratings_*.csv` writes `docs/LIVE_MISSIONS_REPORT.md`
- Blind idea-finder A/B (the card writer `quest_batch`; REAL calls, ~$2, cap `--cap 3`, DECISIONS #130): `cd backend && LLM_MOCK=0 python scripts/idea_ab.py build` (5 travellers, frozen prompts, ~$0.01 research), `... run --dry-run`, `LLM_MOCK=0 GEO_MOCK=0 python scripts/idea_ab.py run`, `python scripts/idea_ab.py page` (rating page; the model is revealed after each pick), `python scripts/idea_ab.py score <ratings.csv|db.json>` writes `docs/LIVE_IDEAS_REPORT.md`
- Learner trials (Milestone 4 TE-L, `eval/README.md`; run from the repo root): `python eval/build_assets.py` (check + regenerate assets, free), `python eval/run.py plan|run|status|report` (`--profile smoke|full`, `--name`, `--workers N`); **Ctrl-C stops safely, the same command resumes**. Free without `--real` (the AI learners use the mock and are not ranked). REAL AI-learner calls (fewshot, chain_of_thoughts, fusion): `run --profile full --real --cap 20` (≈ $10; `--ai-workers 6` parallel, `--ai-seeds 0 1` smaller), `stability --real` (≈ $0.45), `actor --learners <top 3> --real` (≈ $2–3), `measure --real` (≈ $0.05); cached in `eval/cache/llm.sqlite`; cap $20 for all trials together, own usage file `eval/results/llm_usage_trials.jsonl` (DECISIONS #138, #141); weights in `eval/weights.json` (equal for now), `report --weights <file>` re-weighs for free; finals anchors: `actor --learners random oracle --real` (L6 is scored random → oracle, #142); results of the 9–10 Dec real runs: `docs/LIVE_TRIALS_REPORT.md`; the trials cap was raised to **$25** on 10 Dec (`--cap 25`). Additions (#143): `run ... --ai-mc N` (the AI learners also play N Monte Carlo travellers per stratum), `--conditions storm_nosplit` (the situational/taste-split ablation, free), the direct-prompting baseline learners `llm_direct` / `llm_direct_flash` (≈ $0.015 / $0.004 per board), `measure --real --learners ...`, and the full report `python eval/run.py report full-real --actor actor-real --stability stability-real --merge ablation power-real direct-real` (free); failure table `docs/M4_FAILURE_CASES.md`
- Harness tests (Milestone 4 TE-H H1/H2/H5, DECISIONS #144; REAL calls, ≈ $3, cap `--cap 5`): `cd backend && LLM_MOCK=0 GEO_MOCK=0 python scripts/harness_eval.py build` (8 frozen cases, research ≈ $0.01), `... run --dry-run` (estimate), `LLM_MOCK=0 GEO_MOCK=0 python scripts/harness_eval.py run --cap 5` (resumable; 3 arms × k 3 + independent judge + 40 decline reasons), `... rejudge` (new judge prompt version, old labels kept), `python scripts/harness_eval.py report` (free) writes `docs/LIVE_HARNESS_REPORT.md` + CSVs in `docs/live_runs/harness/`
- Scenario tests (M4 TE-S, the teammate's §2.1 cases through the real app, DECISIONS #145; REAL calls ≈ $2.6, cap `--cap 3`): `cd backend && python scripts/scenario_eval.py run --dry-run`, `LLM_MOCK=0 GEO_MOCK=0 python scripts/scenario_eval.py run --cap 3` (resumable; one child process + data folder per run in `docs/live_runs/scenarios/work/`, gitignored), `python scripts/scenario_eval.py report` writes `docs/LIVE_SCENARIOS_REPORT.md`
- H3 place check (free, map calls only, #145): `cd backend && GEO_MOCK=0 python scripts/place_check_eval.py run` (then `report`) writes `docs/LIVE_PLACE_CHECK_REPORT.md`; grounding check of the stored harness cards (≈ $0.4): `LLM_MOCK=0 python scripts/harness_eval.py grounding` (`--dry-run`), then `harness_eval.py report`
- Frontend: `cd frontend && npm install && npm run dev`
- Frontend tests / build: `cd frontend && npm test && npm run build`
- Regenerate the TypeScript API types after changing a backend route: `cd frontend && npm run gen:api` (needs the Python env active)
- Real mode is the default (DECISIONS #131): `LLM_MOCK=0`, `GEO_MOCK=0` (with a real contact in `NOMINATIM_USER_AGENT`); models: `LLM_CARD_MODEL` / `LLM_MISSION_MODEL` = `openai/gpt-5.6-terra`, `LLM_MODEL` (every other call) = `google/gemini-3.8-flash`; `PREGEN=0` turns background pre-generation off; `STAMP_ART=full|off` (the Full AI stamp drawn on Complete, ~$0.034 each in real mode, DECISIONS #126, #131)
- Mock mode (no API key, no network; no longer the default since #131): `LLM_MOCK=1` and `GEO_MOCK=1` in `backend/.env`
- Add or rebuild a curated city (needs network; Wikipedia + Photon, User-Agent from `NOMINATIM_USER_AGENT`):
  add a row to `backend/scripts/cities.json` (hand-picked `include` list, or `auto_picks` from Wikipedia's nearby search),
  then `python backend/scripts/build_city.py <key>` (`--dry-run` to preview, `--all`)
- Add or refresh the landmark photos of a city file (also hand-written Taipei; Wikipedia + Commons, credited):
  `python backend/scripts/build_city.py taipei tokyo --photos`

## Non-negotiable rules
- **The OpenRouter key lives only in `backend/.env`** (Phase 2). Never read, print, log or copy `.env` or the key; code reads
  it from the environment. Everything must still run with `LLM_MOCK=1` (tests always force it; teammates develop in mock mode).
  Real calls are capped by `LLM_BUDGET_USD`; announce the estimated cost before any real-API run.
- **Learning lives only in plug-in learners** (one file in `backend/learners/` + one registry line; tasks T1–T7 in
  `docs/LEARNING_METHODS.md`). The skeleton itself learns nothing: feedback is logged and passed to `learner.update`,
  which is a no-op for `passthrough`. Do not put learning logic anywhere else.
- **LLM vs code split.** The LLM only does language: writing quests, extracting bubbles from text,
  classifying free-text decline reasons, Field Notes answers, archetype text. Everything that is maths,
  memory, rules, distances or verification is deterministic Python. Never ask the LLM for distances,
  explanation badges or icon names.
- **Prompts are DRAFT templates.** Every prompt file starts with `# STATUS: DRAFT — TEMPLATE TO REVIEW
  (TODO(prompt-review))`; code that builds a prompt has a `# TODO(prompt-review)` comment; every prompt is
  listed in `docs/PROMPTS.md`. Changing a prompt = new version file, not a silent edit.
- **Hard constraints are enforced in code** (Social Battery, Raining→indoor, budget, distance), never
  trusted to the prompt alone.
- **Every LLM call** uses `response_format` json_schema + Pydantic validation, one retry on failure,
  then a safe fallback. Log tokens, cost and prompt version per call to `data/llm_usage.jsonl`.
- **Every state change** is appended to `data/events.jsonl`; state must be reproducible by replay.
- **Randomness is seeded** (`numpy.random.Generator`) so runs are reproducible.
- **The Learner interface in `backend/learners/base.py` is a team contract.** Do not change its
  signature without asking and recording it in `docs/DECISIONS.md`.
- **Board = 6 cards: the learner's 3 exploit + 2 probe, plus 1 wildcard added by the skeleton after `select`. LLM generates 12 short candidates (5 exploit + 5 probe + 2 wildcard).** Bubbles per prompt K = 5 (3 + 2). (Phase 2, DECISIONS #74, #105.)
- **City is configuration** (`data/cities/<city>.json`, `CITY` env = the fallback city of a fresh install). The curated
  destinations are **Taipei** (hand-written) and **Tokyo** (hand-picked places in `backend/scripts/cities.json`, built by
  `backend/scripts/build_city.py`) (DECISIONS #96, #99). A trip in a city without a file asks for a destination again.
  Check new or rebuilt files by hand.
- **One interest set per traveller** (DECISIONS #95, replaces "per trip"): the current trip holds it in `Trip.bubbles` and it is
  carried to every trip the traveller creates or switches to (θ/v/d/status/dropped included); the archetype stays per trip.
  Dropping a bubble is not a dislike and not a learning signal.
- **Secrets:** never commit `.env` or keys. Keep `.env.example` up to date.
- **Frontend:** `reference/lovable-poc/` is a visual reference only. All its hard-coded data and scripted
  interactions (fixed missions, scripted bubbles, fake fit %, timers, mock arrays) are fake: never copy or extend
  them, never treat them as the spec. Copy layout, styles and UI components into `frontend/`; all data comes from
  the API. If the reference and `docs/SKELETON_SPEC.md` disagree, the spec wins.
- **README is the feature record.** `README.md` lists every feature (existing and new) with a one-line
  explanation, status (done / placeholder / mock-only / planned), where it lives, and how to try it. Update it
  in the same commit as any feature change. Teammates' plug-ins add their own section.
- Probabilities shown in the UI are "fit estimates", not calibrated probabilities. Label them so.

## How to work
- Use plan mode for anything touching more than ~3 files; propose the plan, then implement.
- One task per branch (`learner/<name>` or `task/<id>`); keep `master` green (both test suites) before merging.
- After each task: run tests, update the README feature table and this Commands section, record decisions in `docs/DECISIONS.md`, summarise what changed.
- Prefer small pure functions with unit tests.
- When the spec is ambiguous, ask instead of guessing; then record the answer in `docs/DECISIONS.md`.

