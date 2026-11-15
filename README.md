# Quest Companion (HAICO Milestone 3)

An in-situ AI travel companion: it proposes short real-world **quests** in a city, learns the traveller's
preferences from every interaction, and adapts. Class project for Human–AI Interaction & Collaboration
(CSIE 5648, NTU). Initial city: **Taipei** (Florence is kept as a second config).

**Current phase: skeleton.** The app runs end to end with **no learning method**: only the `passthrough`
placeholder learner (LLM order, no fit estimates, no updates). Every learning method is a plug-in added later
(`docs/LEARNING_METHODS.md`, `docs/HOW_TO_ADD_A_LEARNER.md`). Everything runs in **mock mode**: no OpenRouter key,
no network (except map tiles in the browser).

## Quick start
```bash
# one-off (conda env `quest`, Python 3.11)
cp .env.example backend/.env                      # keep LLM_MOCK=1 and GEO_MOCK=1
cd backend && pip install -r requirements.txt
cd ../frontend && npm install

# run (two terminals)
cd backend && uvicorn app.main:app --reload --port 8000      # API + Swagger UI at http://localhost:8000/docs
cd frontend && npm run dev                                    # app at http://localhost:5173

# test
cd backend && pytest -q                                       # 406 tests
cd frontend && npm test && npm run build                      # 126 tests + type check + production build
```
Runtime data (`data/events.jsonl`, `data/user_state.json`, `data/llm_usage.jsonl`, `data/geo_cache.json`,
`data/candidate_pool/`) is created on first use and is gitignored. Developer Mode → **Reset to seed** archives the log
and starts over. The frontend talks to `http://localhost:8000` (override with `VITE_API_URL`).

## Try it in mock mode (about 3 minutes)
1. **Quests** tab: tap **I'm near…** and pick *Taipei 101*. The first board appears: 5 cards (3 *exploit* + 2 *probe*),
   each with a `Because: …` / `Testing: …` line and "No estimate (no learning method selected)". One probe card tests a
   brand-new interest (it also shows up as a *suggested* bubble in Trip DNA).
2. **Decline** a card → *Too far*. A `Too far` chip appears under the header; **Undo** (toast) removes it and brings the card back.
3. **Replan** → *Raining* (or type anything: "vegetarian only") → **Replan with these**: the new board is all indoor.
4. **Accept** a card → *Active Missions*: tick subquests, open the **book** button (Field Notes): expand a note, 👍 *Helpful*,
   ask "Who built this and why?".
5. **Complete Mission**: 5 stars, note "hot springs, night views", *Save to my preferences*, *Pin*. **Passport** shows the stamp.
6. **Trip DNA**: bubbles are grouped in coloured **theme sections** (food, culture, nature, …). *Keep* a suggestion (it says "Because you like …"),
   *Restore* the avoided one, **drop** one with × (it is only forgotten in this trip; **Undo** brings it back). Type "evening street markets": it
   merges into *Night Markets* (the original keeps its name). Type "board games, ramen" → **Update DNA**, **Create archetype**, change the **Social Battery**. **Create New Trip** → Florence, *Start blank*
   (the Quests tab asks you to add interests first), then create another trip with **Load from: <trip>** and drop what doesn't apply.
   In **Past trip loadouts**, open "What this trip's DNA was" to revisit a finished trip's interests.
7. **Why this quest?** Tap the ⓘ on a quest card: the interests it came from, what the checks said (battery, rain, real place, distance) and why there is no fit estimate yet. Tap ⓘ on an interest pill for what the app knows about it.
8. **Developer Mode** (wrench icon in any header; plain language by default, a *Technical* switch shows θ, v, ids and stage codes): **Overview** (is the AI learning? + how the last board was made: interests sent → quests written → passed the checks → shown), **Interests** (a Liking bar and a Confidence meter per interest, plus a glossary), **Last board** (what passed and what was removed, and why), **Activity** (readable timeline, effects under their cause), **System** (learner and adaptability switch, Undo, Reset, mock/real flags, calls and cost, prompt status).

`backend/tests/test_smoke_flow.py` runs this walkthrough through the API. **The UI itself was only tested with a mocked API
(vitest) and a real-HTTP smoke test of the backend; a human click-through in a browser is still to be done** (`docs/NIGHT_REPORT.md`).

## Features
Status: **done** · **placeholder** · **mock-only** · **planned**.

| Feature | What it does | Status | Where | How to try |
|---|---|---|---|---|
| Event log, replay, Undo | every state change is an event in `events.jsonl`; state = replay(seed, events); Undo is append-only (an `UNDO` event; skips the feedback and what it caused) | done | `backend/app/{models,state}.py` | `POST /undo`; `pytest tests/test_state.py` |
| Feedback signals | accept → y=1; "not interested" → y=0; rating → (stars−1)/4, "Save to my preferences" → y=1 (one event); situational reasons → no y, a constraint instead | done | `backend/app/signals.py` | decline with different reasons |
| Open-ended constraints | known kinds (raining, tired, too far, budget) are hard filters in code; any other text is a soft hint to the LLM; used ones are remembered as "Frequent constraints" | done | `signals.py`, `verifier.py`, `ReplanSheet.tsx` | Replan |
| Explicit user controls | Keep (θ ≥ 0.4), Restore (θ = 0.2), **Drop** (remove from this trip, no negative meaning, undoable), typed bubbles (θ = 0.8), negative interests → avoided | done | `backend/app/controls.py` | Trip DNA pills |
| LLM service | 7 calls (quest_batch, bubble_extract, decline_reason, field_note_answer, archetype, bubble_suggest, bubble_relate); strict JSON schema, Pydantic validation, 1 retry on the fallback model, safe fallbacks, usage log | **mock-only** (real OpenRouter path implemented, **untested until a key is available**) | `backend/app/{llm,llm_schemas,mock_llm}.py` | `pytest tests/test_llm_*.py`; `LLM_MOCK=0` without a key → "OpenRouter key not set — use LLM_MOCK=1" |
| Prompt templates | 7 versioned DRAFT templates, indexed in `docs/PROMPTS.md` | **placeholder** (drafts pending team review) | `backend/app/prompts/*.v1.txt` | `grep -rn "TODO(prompt-review)" backend` |
| Mock quest banks | 42 Taipei + 13 Florence quest templates the mock `quest_batch` maps to the prompt's bubbles | mock-only | `backend/tests/fixtures/mock_quests_<city>.json` | create a Florence trip |
| Verifier | business checks, hard filters (Social Battery, raining → indoor, budget), geocoding (Nominatim viewbox, 1 req/s, cache, landmark fallback), Haversine from the anchor (tired / too far ≤ 1 km) | done; Nominatim path tested with mocked HTTP only | `backend/app/verifier.py` | Developer Mode → last board; `backend/scripts/check_landmarks.py taipei` (needs network, not run yet) |
| Board | bubble selection (top-3 favourites + 2 most uncertain probes, avoided → `<avoid_themes>`) → quest_batch → verify (1 retry) → learner → 5 cards; wildcard probe creates a *suggested* bubble; cards show `Because:`/`Testing:` built in code | done (mock LLM) | `backend/app/{board,selection,flows}.py` | `GET /board`, Quests tab |
| Learner interface + `passthrough` | the team contract (`score` / `select` / `update`), registry `LEARNERS`, placeholder learner | **placeholder: no learning** | `backend/learners/` | `pytest tests/test_learner_contract.py`, `docs/HOW_TO_ADD_A_LEARNER.md` |
| Background pre-generation | after each accept / decline / abandon / complete the next board is prepared in the background and served instantly on Refresh; dropped if the situation changed | done (costs one extra LLM call per answer with a real key; `PREGEN=0` turns it off) | `backend/app/pregen.py` | answer a card, press Refresh (`pregenerated: true` in `GET /board`) |
| Candidate pool (evaluation hook) | every validated candidate set is saved to `data/candidate_pool/<city>/<n>.json` | done | `backend/app/board.py` | generate a board, look in `data/candidate_pool/` |
| Quest board UI | 5 cards, role, fit estimate or an honest "no estimate", Story & Context, Accept / Decline with reason sheet, Refresh, Undo toast | done | `frontend/src/pages/QuestsPage.tsx`, `components/quests/` | Quests tab |
| "I'm near…" + map | pick a landmark or tap the map; Discovery vs Active pins (react-leaflet + OSM tiles, needs internet for tiles) | done | `AnchorPicker.tsx`, `QuestMap.tsx` | map toggle in the header |
| Active missions | subquest checklist (ticks stay in the browser), Complete, Abandon (optional reason that can teach the learner) | done | `ActiveMissionCard.tsx` | accept a quest |
| Field Notes | colour-coded LORE / HINT / SURVIVAL notes, 👍 Helpful (kept in `helpful_counts`), Ask your guide | done (mock LLM) | `FieldNotesDrawer.tsx`, `/field-notes/*` | Active Missions → book button |
| Passport | stars, note, Save to my preferences, Pin → code-drawn wax-seal stamp; journal entry; Pin to Showcase | done | `components/passport/`, `CompleteDialog.tsx` | complete a mission |
| Similar bubbles + themes | every new bubble goes through one entry point: a **synonym** of an existing bubble is merged into it (the original keeps its name, the other name is remembered as an alias; typing it counts as re-typing the original), a **related** one becomes a suggestion linked "Because you like X", and each bubble gets one of 8 fixed **themes**, only to keep the screen readable (LLM `bubble_relate` picks it; without a key a keyword lookup does, and tags it doesn't know stay in Other; old bubbles are re-themed on replay). No embeddings yet (see `docs/DECISIONS.md` #62) | done (LLM part mock-only, prompt is a draft) | `backend/app/{bubbles,similarity,badges}.py`, `prompts/bubble_relate.v1.txt` | Trip DNA → type "evening street markets" |
| Trips with their own interests | every trip owns its bubble set and archetype (its saved final DNA); a new trip is blank or loads another trip's set (taste kept, confidence reset); switching trips never mixes them; no cap on suggested bubbles, nothing disappears on its own | done | `backend/app/{models,state,controls}.py`, `frontend/src/components/dna/TripList.tsx` | Trip DNA → Create New Trip |
| Trip DNA | name, archetype (only on its button), pinned showcase, social battery, interests in coloured theme sections (collapsible; active, then suggestions with Keep and "Because you like X", then avoided + Restore; × drops it from this trip, Undo toast; "N suggestions to review"), free-text Update DNA, create / load trips, a memory view of each past trip's interests | done (mock LLM) | `frontend/src/pages/TripDnaPage.tsx`, `components/dna/` | Trip DNA tab |
| Background bubble suggestions | every 3rd feedback (≥ 10 min apart) the guide adds up to 2 *suggested* bubbles; they appear when you return to Trip DNA | done (mock LLM) | `backend/app/suggest.py` | `BUBBLE_SUGGEST_MIN_MINUTES=0`, give 3 answers, open Trip DNA |
| Developer Mode | five tabs in plain language with a Simple / Technical switch: is the AI learning?, the last board as a pipeline (sent → written → passed → shown), Liking bars and Confidence meters with a glossary, why each candidate was removed, a readable activity timeline, system status, spend by call, prompt status; learner + adaptability switch, Undo, Reset | done |
| "Why this quest?" and interest info | an ⓘ on each quest card and each interest pill explains, in plain sentences, where it came from, what the checks said and what the fit estimate means (user-facing, not only for developers) | done | `frontend/src/lib/explain.ts`, `components/quests/WhySheet.tsx`, `components/dna/BubbleInfoSheet.tsx` | ⓘ on a card or pill | `frontend/src/components/dev/`, `backend/app/routes_dev.py` | wrench icon; `GET /dev/telemetry` |
| Voice input, photo upload | mic buttons and "Add Photo" are hidden | planned (TODO) | | |
| Opening hours / prices | Nominatim does not know them; not checked | planned | | |
| Learning methods (bandit, baselines, few-shot, CoT, fusion) | plug-ins | planned (after the skeleton) | `backend/learners/` | `docs/LEARNING_METHODS.md` |
| Evaluation harness | personas, metrics, plots | planned (hooks exist) | `eval/` | `eval/README.md` |

## API (Swagger at `/docs`)
`GET /state` · `POST /trips` · `POST /settings` (battery, adaptability, anchor, learner, city, display_name, add/remove constraint) ·
`POST /bubbles/{id}/{keep|restore|drop}` · `POST /dna/text` · `GET /board?refresh=&learner=` · `POST /feedback` (accept, decline) ·
`POST /undo` · `POST /missions/{id}/complete` · `POST /missions/{id}/abandon` · `POST /stamps/{id}/{pin|unpin}` ·
`POST /field-notes/{ask|helpful}` · `POST /archetype` · `GET /dev/telemetry` · `POST /dev/reset`.
After changing the API: `cd frontend && npm run gen:api` (needs the `quest` Python env on PATH) regenerates `src/lib/api-types.ts`.

## Project layout
```
backend/app/        FastAPI app: models, state (events/replay/undo), signals, controls, selection, board, flows, verifier,
                    llm (+ mock_llm, prompts/), suggest, pregen, badges, routes_*.py
backend/learners/   Learner contract (base.py), passthrough.py (placeholder), registry (__init__.py)
backend/tests/      406 pytest tests (+ fixtures/: the mock quest bank)
frontend/src/       React + Vite + Tailwind v4: pages/, components/{quests,passport,dna,dev,layout,ui}, lib/ (api, queries, icons)
data/               cities/*.json (landmarks, viewbox), seed_state.json; runtime files are gitignored
docs/               PROJECT_OVERVIEW, SKELETON_SPEC (source of truth), SKELETON_PLAN, DECISIONS, OPEN_QUESTIONS, POC_NOTES, PROMPTS,
                    LEARNING_METHODS, HOW_TO_ADD_A_LEARNER, EVALUATION_PLAN, NIGHT_REPORT
reference/lovable-poc/   READ-ONLY visual reference (its data and scripted "AI" are fake and were not copied)
eval/               stub: hooks for the evaluation harness
```

## Going real (when the OpenRouter key arrives)
Put the key in `backend/.env`, set `LLM_MOCK=0` (and `GEO_MOCK=0` for Nominatim; set `NOMINATIM_USER_AGENT` to a real contact),
run one board, check `data/llm_usage.jsonl` for cost, then update this README ("real path: tested"). Task T9: freeze the candidate pool.

## Known limits
- The OpenRouter path is implemented but **untested** (no key). All prompts are **drafts**.
- Nominatim says a place exists and where, **not** its opening hours or prices.
- Taipei landmark coordinates were written from memory (not verified yet). The mock banks are small (Taipei 42 quests, Florence 13),
  so after many refreshes quests repeat or become generic ("A Taste of …").
- Fit estimates (when a learner provides them) are estimates, not calibrated probabilities, and are labelled so in the UI.
- With no learner nothing is learned: θ and v only change through explicit user controls.
- No authentication, single user, single process (the event log is guarded by an in-process lock).
