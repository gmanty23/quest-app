# Quest Companion (HAICO Milestone 3)

An in-situ AI travel companion: it proposes short real-world **quests** in a city, learns the traveller's
preferences from every interaction, and adapts. Class project for Human–AI Interaction & Collaboration
(CSIE 5648, NTU). Initial city: **Taipei** (Florence is kept as a second config).

**Current phase: skeleton.** The app runs end to end with **no learning method**: only the `passthrough`
placeholder learner (LLM order, no fit estimates, no updates). Learning methods are plug-ins added later
(`docs/LEARNING_METHODS.md`). Everything runs in **mock mode** (no OpenRouter key, no network).

## Quick start
```bash
# one-off
cp .env.example backend/.env                      # keep LLM_MOCK=1 and GEO_MOCK=1
cd backend && pip install -r requirements.txt     # conda env `quest` (Python 3.11)
cd ../frontend && npm install

# run (two terminals)
cd backend && uvicorn app.main:app --reload --port 8000     # API + Swagger at /docs
cd frontend && npm run dev                                   # http://localhost:5173

# test
cd backend && pytest -q
cd frontend && npm test && npm run build
```

## Features
Status: **done** · **placeholder** · **mock-only** · **planned**.

| Feature | What it does | Status | Where | How to try |
|---|---|---|---|---|
| Repo scaffold, config, city data | FastAPI app, env settings, `data/cities/{taipei,florence}.json` | done (S0) | `backend/app/config.py`, `data/cities/` | `curl localhost:8000/health` |
| Frontend shell | 3-tab layout (Quests · Passport · Trip DNA), theme copied from the POC | done (S0) | `frontend/src/` | `npm run dev` |
| Data model, event log, replay, Undo | Pydantic models, append-only `events.jsonl`, replay = seed + events, append-only Undo (`UNDO` event) | done (S1) | `backend/app/{models,state}.py` | `POST /undo` in `/docs`; `pytest tests/test_state.py` |
| Feedback signals, user controls | accept/decline/abandon/rate → y or open-ended constraint; Keep/Restore/Mute/typed bubbles (no learning) | done (S1) | `backend/app/{signals,controls}.py`, `routes_core.py` | `/docs`: `/state`, `/settings`, `/bubbles/{id}/{action}`, `/trips` |
| LLM service | 6 calls (quest_batch, bubble_extract, decline_reason, field_note_answer, archetype, bubble_suggest); strict JSON schema, Pydantic validation, 1 retry on the fallback model, safe fallback, usage log `data/llm_usage.jsonl` | **mock-only** (real OpenRouter path implemented, **untested until a key is available**) | `backend/app/{llm,llm_schemas,mock_llm}.py`, `backend/app/prompts/` | `pytest tests/test_llm_*.py`; with `LLM_MOCK=0` and no key you get "OpenRouter key not set — use LLM_MOCK=1" |
| Prompt templates | 6 versioned DRAFT templates, indexed in `docs/PROMPTS.md` | placeholder (drafts pending team review) | `backend/app/prompts/*.v1.txt` | `grep -rn "TODO(prompt-review)" backend` |
| Mock quest bank | 42 Taipei quest templates that the mock `quest_batch` maps to the bubbles in the prompt | mock-only | `backend/tests/fixtures/mock_quests_taipei.json` | |
| Verifier | business checks, hard filters (Social Battery, raining→indoor, budget), geocoding (Nominatim viewbox, 1 req/s, cache `data/geo_cache.json`, landmark fallback), Haversine distance from the anchor (tired/too far ≤ 1 km) | done (S3); Nominatim path tested with mocked HTTP only | `backend/app/verifier.py` | `pytest tests/test_verifier.py`; `backend/scripts/check_landmarks.py taipei` (needs network, not run yet) |
| Board | bubble selection (top-3 favourites + 2 most uncertain probes, avoided → `<avoid_themes>`) → `quest_batch` → verify (1 retry) → `passthrough` → 5 cards (3 exploit + 2 probe), one wildcard probe with a new suggested bubble; cards show `Because:`/`Testing:` text built in code; `p = null` (no estimate) | done (S4), mock LLM | `backend/app/{board,selection,flows,routes_board}.py` | `GET /board`, `POST /feedback` in `/docs` |
| Learner interface + `passthrough` | the team contract `Learner` (score/select/update), registry `LEARNERS`, placeholder learner (LLM order, no estimates, no updates) | done (S4), **placeholder — no learning** | `backend/learners/{base,passthrough,__init__}.py` | `pytest tests/test_learner_contract.py` |
| Full UI wiring | quest board, replan, map, field notes, passport, Trip DNA | planned (S5) | `frontend/src/` | |
| Developer Mode, learner switch | AI internals drawer | planned (S6) | | |
| Candidate pool, pre-generation | evaluation hooks | planned (S7) | | |
| Voice input, photo upload | | planned (later) | | |
| Learning methods (bandit, baselines, …) | plug-ins | planned (after skeleton) | `backend/learners/` | |

## Mock mode and known limits
- `LLM_MOCK=1`: deterministic fixtures, no API call (UI shows a MOCK badge). The real OpenRouter path is
  implemented but **untested until a key is available**.
- `GEO_MOCK=1`: places resolve from the landmark list in `data/cities/<city>.json`. Real Nominatim geocoding
  tells you a place exists and where, **not** opening hours or prices.
- All prompt templates are DRAFTS pending team review (`docs/PROMPTS.md`).
- Taipei landmark coordinates were written from memory and are not yet verified.

## Docs
`docs/PROJECT_OVERVIEW.md`, `docs/SKELETON_SPEC.md` (source of truth), `docs/SKELETON_PLAN.md` (progress),
`docs/DECISIONS.md`, `docs/OPEN_QUESTIONS.md`, `docs/POC_NOTES.md`, `docs/LEARNING_METHODS.md`,
`docs/EVALUATION_PLAN.md`.
