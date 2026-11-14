# Quest Companion (HAICO Milestone 3) — instructions for Claude Code

## What this project is
A travel app that acts as an in-situ AI companion: it proposes short real-world "quests" in a city,
learns the traveller's preferences from every interaction, and adapts. Class project for
Human–AI Interaction & Collaboration (CSIE 5648, NTU). Team of 3. Deadline: **2 Dec 2026**.
English only (code, comments, UI, docs).

## Current phase
1. **Now: build the SKELETON** (owner: the person running this session). Spec: `docs/SKELETON_SPEC.md`.
   The skeleton implements **no learning method**: only the `passthrough` placeholder learner.
2. **Next: learning-method plug-ins** picked from the task list in `docs/LEARNING_METHODS.md`
   (the bandit, plug-in A, is the first one, by the skeleton owner).
3. **Then: evaluation harness and comparison**: `docs/EVALUATION_PLAN.md`.

## Read before working (on demand, not all at once)
- `docs/PROJECT_OVERVIEW.md` — product, features, course context, deliverables. Read once at the start.
- `docs/SKELETON_SPEC.md` — the source of truth for what to build now (data model, API, LLM calls).
- `docs/POC_NOTES.md` — text summary of the POC screenshots + comments (created in the first session from
  `docs/screenshots/poc-screens.pdf`). Read this instead of the PDF; open the PDF only for visual details.
- `docs/LEARNING_METHODS.md` — read before touching `backend/learners/`.
- `docs/EVALUATION_PLAN.md` — read before touching `eval/`.
- `docs/PROMPTS.md` — index and review status of every LLM prompt template.
- `docs/REFERENCES.md` — papers, class notes, verified citations, known corrections.
- `docs/DECISIONS.md` — decisions already taken. Append new ones there; never silently change one.

## Stack and layout
```
frontend/   React + TypeScript + Vite + Tailwind + shadcn/ui, built fresh, copying look/components from the reference
reference/lovable-poc/  READ-ONLY Lovable POC export (visual reference). Never edit, import from, or run it as the app.
docs/screenshots/poc-screens.pdf   POC screenshots with the team's comments
backend/    Python 3.11+, FastAPI, Pydantic v2, numpy, openai SDK (pointed at OpenRouter), httpx
  app/main.py            FastAPI routes
  app/models.py          Pydantic data model (Bubble, Trip, Candidate, Card, Event, ...)
  app/state.py           load/save user_state.json, event log, replay, undo
  app/signals.py         feedback → y / session constraints (no learning)
  app/selection.py       K=5 bubble selection and board selection helper
  app/verifier.py        hard filters, Nominatim geocoding, Haversine, caches
  app/llm.py             OpenRouter client, schemas, mock mode, usage logging
  app/prompts/           DRAFT prompt templates (<call>.v1.txt)
  learners/              plug-in learners (base.py = Learner interface; passthrough.py = placeholder)
  tests/                 pytest
data/       user_state.json, events.jsonl, geo_cache.json, llm_usage.jsonl, candidate_pool/, cities/
eval/       evaluation harness (later)
docs/       context documents
README.md   feature list with status + how to run/test (always up to date)
```

## Commands (keep this section updated as they are created)
- Backend: `cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000`
- Backend tests: `cd backend && pytest -q`
- Frontend: `cd frontend && npm install && npm run dev`
- Frontend tests / build: `cd frontend && npm test && npm run build`
- Regenerate the TypeScript API types after changing a backend route: `cd frontend && npm run gen:api` (needs the `quest` env on PATH)
- Real-mode switches (later, with a key): `LLM_MOCK=0`, `GEO_MOCK=0`; `PREGEN=0` turns background pre-generation off
- Mock mode (default; no API key, no network): `LLM_MOCK=1` and `GEO_MOCK=1` in `backend/.env`
- Python here is the conda env `quest`; if `python` is not on PATH use `~/miniconda3/envs/quest/bin/python -m pytest -q`

## Non-negotiable rules
- **No OpenRouter key yet.** `OPENROUTER_API_KEY` is a placeholder. Everything must run with `LLM_MOCK=1`.
  Implement the real-call path but mark it "untested until key available" in the README. Never ask for or
  print a key.
- **No learning in the skeleton.** Do not implement the bandit, baselines or any other learner now, even if it
  looks easy. Feedback is logged and passed to `learner.update`, which is a no-op for `passthrough`.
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
- **Board = 5 cards: 3 exploit + 2 probe. LLM generates 8 candidates.** Bubbles per prompt K = 5 (3 + 2).
- **City is configuration** (`CITY` env + `data/cities/<city>.json`). POC data is Florence; demo city will be Taipei.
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
- Work in the milestone order of `docs/SKELETON_SPEC.md` §12. One milestone per branch/commit.
- After each milestone: run tests, update README and the Commands section, summarise what changed.
- Prefer small pure functions with unit tests.
- When the spec is ambiguous, ask instead of guessing; then record the answer in `docs/DECISIONS.md`.

