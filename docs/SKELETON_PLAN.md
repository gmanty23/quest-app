# Skeleton implementation plan: S0–S7 (SKELETON_SPEC §12)

> **Historical document** (how the work was planned and built; all milestones are done). For the current state read `README.md` and `docs/SKELETON_BRIEFING.md`.

## Progress
Tick a milestone as `[x]` with date and commit hash when done. Milestone summaries are appended at the end.

- [x] S0 Repo, docs, shells (2026-11-15, 6f6cb28)
- [x] S1 Core backend (models, events, replay, Undo, signals, controls) (2026-11-15, 1f32b46)
- [x] S2 LLM service (mock first) (2026-11-15, 8891b7b)
- [x] S3 Verifier (2026-11-15, ba17123)
- [x] S4 Board end to end (2026-11-15, 6044480)
- [x] S5 Remaining endpoints + frontend wiring (2026-11-15, c15a645)
- [x] S6 Developer Mode, learner switch, Undo/Keep/Restore UI (2026-11-15, fe266fc)
- [x] S7 Hooks + hand-off (2026-11-15, 4352436)

## Context
The orientation is done and all 32 questions are answered. This plan builds the full app with **no learning
method**, only the `passthrough` placeholder.
- Everything runs in mock mode, because there is no OpenRouter key yet.
- Taipei is the initial city.
- The Learner interface stays **exactly** as in §11.
- Decisions #24–#44 come from your answers (summary in the appendix). #45–#47 below are new implementation
  choices, which I'll record too.
- **This run is unattended** (you'll be away for several hours). The protocol below replaces "wait for review
  between milestones".

## Unattended run protocol
1. **First action:** copy this plan to `docs/SKELETON_PLAN.md`, with a checkbox per milestone. Tick each
   milestone (`[x]` + date + commit hash) when it is done.
2. **Git:**
   - Create a local branch `skeleton` from `master`. `master` is the main branch here; it is never touched.
   - One local commit per milestone, only with tests passing. The commit message ends with the
     Co-Authored-By line.
   - Never push. Never delete files outside the repo.
   - Your pending CLAUDE.md and .gitignore edits go into the S0 commit.
3. **Checkpoint after every milestone** (your "stop", run without waiting for an OK):
   - run `pytest -q` (and `npm test` + `npm run build` from S0 on);
   - update README.md (feature table + how to run/test) and the CLAUDE.md Commands section;
   - add a short summary of the milestone to `docs/SKELETON_PLAN.md`;
   - commit, then continue with the next milestone.
   - If tests can't be made green after reasonable effort: commit with a "WIP:" prefix, mark the failing tests
     `xfail(reason=…)` with an entry in OPEN_QUESTIONS, and continue. Never fake a pass.
4. **Ambiguity:** don't ask. Choose the simplest option consistent with the spec, then record it in
   `docs/DECISIONS.md` marked **"PROVISIONAL — review"** and list it in `docs/OPEN_QUESTIONS.md`.
   - #45–#47 are recorded this way.
   - So are decisions I made from your answers that went beyond what you said: the constraint keyword table,
     the suggester cadence, the cap of 8 suggested bubbles, the Taipei seed bubbles, and
     `seen_places` + the one-round exclusion.
5. **Blocked items:** mock or stub them, note them in OPEN_QUESTIONS, and move on. Known ones:
   - the OpenRouter key: real path untested;
   - checking landmarks against Nominatim: the script is written but **not run** (no network calls in mock-only mode);
   - badge art: drawn in code;
   - the team contact email for `NOMINATIM_USER_AGENT`.
6. **Hard limits:**
   - S0–S7 only: no learners, not even bandit or baselines.
   - Mock mode only: `LLM_MOCK=1`, `GEO_MOCK=1`, and no calls to OpenRouter or Nominatim.
   - No global installs:
     - Python: `~/miniconda3/envs/quest/bin/python -m pip install -r backend/requirements.txt`, and run tests
       with that interpreter (`python` is not on this shell's PATH).
     - Node: `npm` only inside `frontend/`. `npm create vite` runs via npx without a global install.
   - Network is used only for pip/npm package downloads.
7. **End after S7** with `docs/NIGHT_REPORT.md`:
   - what was done per milestone (commit hashes);
   - test results (counts + any failures/xfails);
   - how to run it;
   - provisional decisions;
   - open questions;
   - "what I would check first".

**New implementation choices (recorded as decisions #45–#47):**
- **#45 Undo is append-only.** Undo appends an `UNDO {target_event_id}` event, and replay skips the target and
  every event whose `caused_by` points at it (LEARNER_UPDATE, CONSTRAINT_ADDED, BUBBLE_EXTRACTED). The log is
  never rewritten.
  - This matches "every state change is appended" and gives the same result as "remove and replay".
  - The source of truth is seed + `events.jsonl`. `user_state.json` is only a snapshot cache, rebuilt on startup.
- **#46 RNG per board:** `np.random.default_rng([state.seed, board_counter])`. Boards are reproducible under
  replay, and also from a cached pre-generated board.
- **#47 Frontend types are generated** from FastAPI's `/openapi.json` with `openapi-typescript`
  (`npm run gen:api`), so the TypeScript and Pydantic models can't drift apart.

## What is mocked
| Switch | On (default) | Off |
|---|---|---|
| `LLM_MOCK=1` | `MockLLM` backend: deterministic, seeded, no network. quest_batch maps the prompt's bubbles to about 40 Taipei templates in `backend/tests/fixtures/mock_quests_taipei.json` (place_query = landmark names). The other 5 calls use small rule-based generators. Usage is logged with model `mock` and cost 0. The UI shows a **MOCK** badge. | Real OpenRouter call through the openai SDK. With no key → clear error "OpenRouter key not set — use LLM_MOCK=1". **Untested until the key arrives.** |
| `GEO_MOCK=1` | Geocoding resolves only from `data/cities/<city>.json` landmarks (normalised and fuzzy-matched). No HTTP at all. | Nominatim: viewbox, `bounded=1`, 1 request/s, cached; the landmark file is the fallback. |
| Tests | Always force both mocks. HTTP goes through `httpx.MockTransport`; a fake OpenAI client tests the retry and fallback paths. | — |

---

## S0 — Repo, docs, shells
**Docs first** (the approved orientation actions):
1. Create the `skeleton` branch.
2. `git mv docs/screenshots/*.md docs/`.
3. Write `docs/SKELETON_PLAN.md` (this plan).
4. Write `docs/POC_NOTES.md` from the per-figure draft written in the orientation, amended per the appendix.
5. Append #24–#44 (agreed) and #45+ (PROVISIONAL — review) to `docs/DECISIONS.md`.
6. Create `docs/OPEN_QUESTIONS.md`.
7. Add "› Changed by #n" notes in `SKELETON_SPEC.md`.

**Repo files:**
- `.gitignore`:
  - fix the `geo_cache.json` typo;
  - add `user_state.json`, `llm_usage.jsonl`, `data/events*.jsonl`, `data/photos/`, `frontend/node_modules`.
- `.env.example`:
  - `CITY=taipei`, `DATA_DIR=../data`, `SEED=42`, `BUBBLE_SUGGEST_EVERY=3`;
  - keep the existing keys.
- `README.md`: overview, quick start, feature table (feature · one line · status · where · how to try), known limits.

**Backend:**
- `backend/requirements.txt`: fastapi, uvicorn, pydantic 2, pydantic-settings, numpy, openai, httpx, pytest, pytest-asyncio.
- `backend/pytest.ini`.
- `backend/app/__init__.py`.
- `app/config.py`: settings from env, plus every §4 constant (learner constants included but unused).
- `app/main.py`: FastAPI app, CORS for `http://localhost:5173`, `GET /health`.

**City data:**
- `data/cities/taipei.json`: name, viewbox, centre, about 40 landmarks with lat/lng/aliases/indoor hint.
- `data/cities/florence.json`: the same, smaller.
- Taipei coordinates come from my knowledge. In S3 I'll offer a one-off script (`backend/scripts/check_landmarks.py`)
  that checks them against Nominatim, if you allow the network once.

**Frontend:**
- Fresh `npm create vite` with react-ts, then Tailwind v4 (`@tailwindcss/vite`), shadcn init, and shadcn button/dialog/sheet/drawer.
- `src/styles.css`: theme tokens copied from the reference (oklch palette, glass, shadow-soft, scrollbar-hide,
  dna-slider, note colours) and the Manrope font.
- `App.tsx` + `components/layout/{AppShell,BottomNav,Header}.tsx`.
- 3 empty pages: `pages/{QuestsPage,PassportPage,TripDnaPage}.tsx`.
- vitest + RTL setup.

**Tests:**
- `tests/test_health.py`; `tests/test_config.py` (constants, mock defaults, city file loads).
- `frontend/src/App.test.tsx`: renders 3 tabs and switching works.
- `npm run build` passes.

**CLAUDE.md:** confirm the commands, add `npm test`.

## S1 — Core backend: models, events, replay, Undo, signals, user controls
**`app/models.py`:**
- Everything in §3: Bubble, Anchor, Trip, Profile, Candidate, Card.
- Additions:
  - Trip gets `name` and `created_at`.
  - Profile gets `display_name="Alice M."` and `constraint_library: list[ConstraintEntry]` (text, kind, uses, last_used).
  - Stamp (quest_id, title, city, stars, note, pinned, badge_motto, primary_bubble_id, completed_at).
  - `Archetype`; `FieldNote` (type, title, text).
  - `Constraint` (text, kind: raining|tired|too_far|budget_only|battery|soft).
- `Event`: a discriminated union on `type`, with `id`, `t` and `caused_by`. Types:
  - from §3: FEEDBACK, LEARNER_UPDATE, CONSTRAINT_ADDED, BUBBLE_EXTRACTED, BUBBLE_STATUS_CHANGE, SETTING_CHANGE,
    HELPFUL_CLICK, MISSION_COMPLETED, ARCHETYPE_UPDATED;
  - new: CONSTRAINT_REMOVED, MISSION_ABANDONED, STAMP_PIN_CHANGE, BOARD_SHOWN, FIELD_NOTE_ANSWERED,
    TRIP_CREATED/TRIP_SWITCHED, UNDO.

**`app/state.py`:**
- `AppState` holds the profile, trips, current trip, seed, board counter, a candidate index (quest_id →
  Candidate, from BOARD_SHOWN) and the current board.
- `apply_event(state, ev) -> state` is a pure reducer.
- `replay(seed, events)` and `EventStore` (append jsonl, read, snapshot).
- `Store` adds a `threading.Lock` and mutates state only through `emit(event)`.
- `undo()` implements #45.
- `data/seed_state.json` holds the Taipei trip with the seed bubbles (Night Markets, Quiet Cafés, Temples &
  Shrines, Street Food, Scenic Walks, Museum Days, Hiking Trails, Local Markets at θ 0.8; "Avoid Tourist Traps"
  as avoided).

**`app/signals.py`** (pure):
- `feedback_signal(kind, reason, stars, save_pref, classification) -> (y, [Constraint])`, following decisions
  #32–#34.
- `constraint_from_text(text) -> Constraint`: a keyword table for known kinds, else `soft`.

**`app/controls.py`** (pure):
- keep, restore, mute/unmute (per trip), typed bubble, re-typed merge, user-avoided.
- `archetype_drift(before, after)`.

**Endpoints:**
- `GET /state`, `POST /trips`, `POST /settings`, `POST /bubbles/{id}/{keep|restore|mute|unmute}`, `POST /undo`.
- Constraint add/remove goes through `/settings`.

**Tests:**
- `test_models.py`: round-trip, enum validation, θ range.
- `test_state.py`:
  - replay of the log equals the live state;
  - Undo removes the feedback and the events it caused;
  - Undo when there is nothing to undo → 409;
  - the snapshot is rebuilt identically.
- `test_signals.py`: a table covering every kind and reason, including rating with and without save_pref and
  abandon with and without a reason.
- `test_controls.py`: Keep floor 0.40, Restore 0.20/d 0, re-typed avoided → active/0.8, mute per trip only,
  drift flag.
- `test_api_core.py`: TestClient on the S1 endpoints.

## S2 — LLM service (mock first)
**`app/llm.py`:**
- `LLMService.call(call_type, variables) -> validated model`:
  - loads `app/prompts/<call>.v<N>.txt`, strips the `#` header and fills the `{placeholders}`;
  - builds a strict json_schema from the Pydantic output model (helper sets `additionalProperties: false` and
    marks every field required, with optional fields nullable);
  - sends `extra_body={"provider": {"require_parameters": True}}`; temperature 0.7 for generation, 0 for classification.
- Failure path: first try `LLM_MODEL`; one retry on `LLM_FALLBACK_MODEL`; then a safe fallback for each call.
  - quest_batch → [], and the board shows "Refresh";
  - extract/suggest → [];
  - decline_reason → SITUATIONAL with a soft constraint;
  - field_note_answer → "couldn't answer";
  - archetype → keep the current one.
- Usage log: `data/llm_usage.jsonl` with `{call_type, model, prompt_version, prompt_tokens, completion_tokens,
  cost_usd, latency_s, ok, attempt}`. Cost comes from a price table in config. The key is never logged.
- `MockLLM` implements the same interface.

**Prompts** (`app/prompts/`), all DRAFT v1 with the header: `quest_batch`, `bubble_extract`, `decline_reason`,
`field_note_answer`, `archetype`, `bubble_suggest`. quest_batch includes `wildcard_tag` and the field-note `title`.

**Supporting files:**
- `app/llm_schemas.py`: raw output models.
- `backend/tests/fixtures/`: the mock quest bank plus rule tables.
- `docs/PROMPTS.md`: index with status, purpose, inputs, schema and known issues.

**Tests:**
- `test_llm_schemas.py`: strict schema has no free properties.
- `test_prompts.py`: every file has the DRAFT header; every placeholder is filled; every prompt is listed in PROMPTS.md.
- `test_llm_mock.py`: every call returns a valid object; quest_batch uses only the prompt's ids and gives 5 exploit + 3 probe.
- `test_llm_retry.py` (fake client): invalid → retry → valid; two failures → fallback; one usage line per attempt.
- `test_llm_nokey.py`: with LLM_MOCK=0 and no key → clear error; the key string never appears in logs.

## S3 — Verifier
**`app/verifier.py`:**
- `normalise_place`.
- `business_checks(cands, pool, trip)`: §8.1, plus the wildcard probe rule.
- `hard_filters(cands, trip)`: battery, raining→indoor, budget.
- `Geocoder`:
  - cache `data/geo_cache.json`;
  - rate limiter with an injectable clock;
  - httpx client with `User-Agent`, viewbox and `bounded=1`;
  - landmark fallback on offline/429/GEO_MOCK.
- `haversine`; `distance_filter` (tired/too_far ≤ 1.0 km; with no anchor: skip, and flag "Set where you are").
- Returns survivors + an audit (place_query vs osm_name, km, drop reason) for Dev Mode.

**Tests:**
- `test_haversine.py`: a known distance between two landmarks, and the zero case.
- `test_filters.py`: a table of cases.
- `test_geocoder.py` (MockTransport):
  - a cache hit makes no HTTP call;
  - the 2nd request waits ≥ 1 s (fake clock);
  - 429 or a network error → landmark fallback;
  - unresolved → dropped;
  - GEO_MOCK uses a transport that raises if called.

## S4 — Board end to end (`/docs`)
**`backend/learners/`:**
- `base.py`: `Learner` Protocol **verbatim from §11**.
  - `Feedback` (quest_id, bubble_ids, kind, y, shown_with).
  - `History` (bubbles, trip, past pairs, `apply_bubble_deltas(deltas, cause)` → LEARNER_UPDATE through a store
    callback). In eval it runs with an in-memory sink.
- `passthrough.py`: score {}, select → helper with scores None, update no-op.
- `__init__.py`: `LEARNERS = {"passthrough": Passthrough}`, `make_learner(name)`.

**`app/selection.py`:**
- `select_prompt_bubbles(profile, trip)`: Plan A, ties per #42, avoid_themes, wildcard allowed (#41).
- `select_exploit_probe(cands, scores, probe_fn, rng)`: §7 steps 1–5, honest roles, `why` text.

**`app/board.py`:** `build_board(store, learner_name)` runs, in order:
1. bubble selection;
2. quest_batch;
3. raw → Candidate (deterministic quest_id);
4. verify;
5. one retry call if fewer than 5 survive;
6. `learner.score` / `select`;
7. emit `BOARD_SHOWN`.

**Endpoints:**
- `GET /board?refresh=&learner=`.
- `POST /feedback`, for accept/decline: signals, decline_reason for custom text, FEEDBACK, `learner.update`, and
  constraints with `caused_by`.

**Tests:**
- `test_selection.py`: favourites/probes ordering, ties, muted and avoided excluded, wildcard flag.
- `test_select_exploit_probe.py`: 3+2; LLM order when scores None; short pool filled with honest labels;
  different probe bubbles preferred; `why` strings.
- `test_passthrough.py`: {} scores; update emits nothing.
- `test_learner_contract.py`: the Protocol signature matches §11 (inspect).
- `test_board_e2e.py` (mock):
  - 5 cards, roles 3/2, p None;
  - same seed → identical board;
  - raining → all indoor;
  - accept → seen_places, active mission and event.

## S5 — Remaining endpoints + frontend wiring
**Backend:**
- `POST /dna/text` (bubble_extract; negatives → user-avoided).
- `POST /missions/{id}/complete` (rating signal, stamp, note mining; no photo).
- `POST /missions/{id}/abandon`.
- `POST /stamps/{id}/pin|unpin`.
- `POST /field-notes/ask`, `POST /field-notes/helpful`.
- `POST /archetype` (button only).
- Background `bubble_suggest` (#44: every 3rd FEEDBACK, at most once per 10 min, cap of 8 pending suggested).
- `app/badges.py` + icon lookup: bubble id → icon/colour, keyword table, Compass fallback (shared idea with the frontend).

**Frontend:**
- `src/lib/api.ts` (typed fetch) + `src/lib/api-types.ts` (generated) + react-query hooks in `src/lib/queries.ts`.
- Quests:
  - `QuestCard` (role, Because/Testing, fit estimate or "No estimate (no learning method selected)", chips with
    icons, km or "Set where you are");
  - `BoardList`; `SegmentedControl`;
  - `ReasonSheet`, shared by Decline and Abandon (chips + frequent constraints + custom text);
  - `ReplanSheet` (toggle chips + library + custom); `ConstraintBar`;
  - `QuestMap` (react-leaflet, OSM tiles, Discovery/Active pins, anchor marker, tap-to-set);
  - `AnchorPicker` (landmark dropdown);
  - `ActiveMissionCard` (localStorage ticks); `FieldNotesDrawer`; `CompleteDialog`.
- Passport: `StampGrid`, `Stamp` (code-drawn SVG seal: ring, icon, title, motto), `JournalDialog` (pin toggle).
- Trip DNA:
  - `ProfileHeader` (Alice M., initials); `ArchetypeCard` (Refresh button + drift hint); `Showcase`;
  - `BatterySlider`; `BubblePills` (active / suggested + Keep / avoided + Restore / muted, "new" dot);
  - `DnaInput`; `TripList` + `CreateTripDialog`.
- `MockBadge`. Mic and photo stay hidden (README: planned).
- `refetchOnWindowFocus` and refetch when the tab is shown, so background bubbles appear.

**Tests:**
- Backend: `test_api_flows.py` (complete → stamp + y; abandon with/without a reason; pin; ask → note + suggested
  bubble; helpful counts; dna text; suggester trigger and cap).
- Frontend (vitest, mocked api):
  - QuestCard with p null and with p;
  - ReasonSheet sends the right payload;
  - ReplanSheet toggles;
  - Stamp renders the motto;
  - icon lookup.

## S6 — Developer Mode, learner switch, Undo/Keep/Restore in the UI
**Backend:**
- `GET /dev/telemetry`:
  - bubble table: θ, σ(θ), v, 1/√v, d, status, origin, "sent in last prompt";
  - last board audit; event tail with deltas;
  - LLM spend (totals by call/model); prompt versions; available learners.
- `POST /dev/reset`: archives `events.jsonl` with a timestamp and goes back to seed.

**Frontend:**
- `DevDrawer` (header toggle): learner select (`POST /settings {learner}`), adaptability, tables, event stream, spend.
- Undo toast after every feedback + an Undo button in the drawer.
- Keep and Restore wired on the pills.

**Tests:**
- telemetry shape;
- an unknown learner → 422;
- learner switch → SETTING_CHANGE;
- reset;
- frontend DevDrawer renders the table;
- Undo toast calls `/undo`.

## S7 — Hooks + hand-off
**Evaluation hooks and pre-generation:**
- Candidate pool: every validated set goes to `data/candidate_pool/<city>/<n>.json`.
- BOARD_SHOWN already logs learner, scores, cost and latency.
- Background pre-generation after each accept/decline (FastAPI BackgroundTasks), keyed by a state fingerprint
  (trip settings + constraints + bubbles). It is served on Refresh and thrown away if the fingerprint changed.

**Hand-off docs:**
- `docs/HOW_TO_ADD_A_LEARNER.md`: one file + one registry line, the three required tests, and a pointer to the
  task list.
- `eval/README.md`: a stub pointing to T8 (no harness).
- Final README pass:
  - every feature with its status;
  - mock demo walkthrough;
  - known limits: no key, real path untested, prompts are drafts, Nominatim has no hours/prices, voice/photo planned.

**Tests:**
- `test_candidate_pool.py`.
- `test_pregen.py`: served on refresh; invalidated by a constraint change.
- `test_add_learner.py`: registering a dummy learner in the test switches the board with no other change.

---

## Verification (each milestone)
- `cd backend && pytest -q` passes.
- From S0: `cd frontend && npm test && npm run build`.
- S4: board via `uvicorn app.main:app --reload --port 8000` → `/docs` → `GET /board` shows 5 cards in mock mode.
- S5–S6: manual script in the README. Run `npm run dev` and go through: set anchor → board → decline "too far" →
  constraint chip → Undo → accept → field notes ask → complete with rating → stamp in Passport → pin → Showcase →
  Dev Mode shows the events.
- `git grep -i openrouter_api_key` shows only placeholders; `git status` is clean of `.env` and data files.
- README and CLAUDE.md Commands are updated in the same commit. SKELETON_PLAN.md is ticked. Then the next milestone starts.
- Manual UI walkthroughs can't be done unattended. Instead, S5–S7 add a backend smoke test that runs the same
  flow through TestClient (`tests/test_smoke_flow.py`). NIGHT_REPORT lists the UI walkthrough as "check first".

## Appendix — agreed decisions #24–#44 (from the orientation answers)
- **#24 Docs location:** docs live in `docs/`; the PDF stays in `docs/screenshots/`.
- **#25 Git ignores** runtime data; `data/cities/` and `data/seed_state.json` are committed.
- **#26 Branching:** one `skeleton` branch, one commit per milestone; per-learner branches are TBD with the team.
- **#27 Frontend:** Vite SPA, npm, Tailwind v4, react-query, react-leaflet; 3-tab nav.
- **#28 Profile:** `display_name` "Alice M."; initials avatar; no "Day N".
- **#29 Journal:** no "AI Cultural Insight" box.
- **#30 Voice:** mic hidden; README says "planned".
- **#31 Icons:** from a code lookup (bubble id → keyword → Compass).
- **#32 Open-ended constraints:**
  - Free text from the Decline/Replan/Abandon sheets becomes a constraint.
  - Known kinds become hard filters; the rest are soft hints.
  - `profile.constraint_library` feeds the "Frequent constraints" chips.
  - Chips are toggles; removing one writes `CONSTRAINT_REMOVED`.
  - Decline custom text goes through `decline_reason`; replan text is stored as typed.
- **#33 Rating:** y = 1 if save_pref, else (stars−1)/4. Nothing given → no event. The note is always mined.
- **#34 Abandon:** optional reason via the Decline rules → `MISSION_ABANDONED` + `FEEDBACK kind=abandon`.
- **#35 Pinning:** `POST /stamps/{id}/pin|unpin` → `STAMP_PIN_CHANGE`.
- **#36 `BOARD_SHOWN` event.** Refresh gives no signal.
- **#37 Field notes:** `FIELD_NOTE_ANSWERED` event; FieldNote gets `title`; subquest ticks are client-only.
- **#38 Undo** also removes the constraints the feedback caused; after a rating, the stamp stays.
- **#39 `seen_places`** is updated only on accept/decline/abandon/complete, plus a one-round exclusion on Refresh.
  The alternative stays as a code comment.
- **#40 Answered cards leave the board.** Refresh serves the pre-generated board.
- **#41 Wildcard on every board** (`wildcard_tag` on ≤ 1 probe). Many bubble sources. Cap of 8 pending suggested.
- **#42 Ties:** θ, then v, then name. Negative typed interests → avoided / user_explicit.
- **#43 Taipei first:** taipei.json + Taipei seed + Taipei mock bank; florence.json kept; Create Trip = city + name.
- **#44 Background `bubble_suggest`** (6th LLM call). The archetype refreshes only from its button.

**POC_NOTES amendments:**
- Taipei initial city; Alice M.
- Abandon asks for a reason.
- No photo (planned); no voice (planned).
- FieldNote title.
- Open-ended constraints + library.
- Background bubble suggestions; archetype button only.


---
## Milestone summaries
### S0 (6f6cb28)
Docs moved to `docs/`; POC_NOTES, OPEN_QUESTIONS, decisions #24–#48; backend config + `/health`; Taipei (42 landmarks)
and Florence city data; Vite + Tailwind v4 shell with 3 tabs and the POC theme. Tests: 4 backend, 2 frontend; build OK.
Note: `openapi-typescript` needs TypeScript 5 but the Vite template ships TS 7, so `npm run gen:api` uses `npx --yes`.

### S1
`models.py` (data model + 18 event types), `state.py` (reducer, replay, append-only Undo, Store with file log and
snapshot), `signals.py`, `controls.py`, `routes_core.py` (`/state`, `/trips`, `/settings`, `/bubbles/{id}/{action}`, `/undo`),
`data/seed_state.json` (Taipei). Decisions made while building (all PROVISIONAL, in OPEN_QUESTIONS):
accept/abandon/complete structural effects are separate events (`MISSION_ACCEPTED/ABANDONED/COMPLETED`) so Undo
keeps them (spec §10: accepted mission stays); `ConstraintKind` has no `battery` (battery is a settings change);
user-avoided bubbles get θ = −1.0. 62 backend tests pass.

### S2
`llm.py` (templates, strict schema, `LLMService.call`, retry on the fallback model, safe fallbacks, usage log),
`llm_schemas.py`, `mock_llm.py` + 42-template Taipei bank, 6 DRAFT prompts, `docs/PROMPTS.md`. The mock is seeded and
deterministic, respects hints (indoor when raining, social level) but the verifier will still enforce them.
Provisional: `bubble_extract` output has an extra `avoid` flag; the mock has no Florence bank (falls back to
Taipei's, so a Florence trip under mock yields no resolvable places). 109 backend tests pass.

### S3
`verifier.py`: `business_checks`, `hard_filters`, `Geocoder` (cache incl. negative results, injectable clock/sleep/transport,
429/offline → landmark fallback without caching, GEO_MOCK = landmarks only), `haversine`, `distance_filter`, `verify()`
returning survivors + audit rows for Developer Mode. `scripts/check_landmarks.py` written, NOT run. 136 backend tests pass.

### S4
`learners/{base,passthrough,__init__}.py` (the §11 Protocol, pinned by a signature test), `selection.py` (prompt bubbles +
`select_exploit_probe`), `board.py` (build_board with 1 retry, wildcard bubble, BOARD_SHOWN), `flows.py` (shared feedback flow),
`routes_board.py` (`GET /board`, `POST /feedback` accept/decline). Mock boards checked by eye: 5 cards, themes rotate across
refreshes, a wildcard "Testing: <new interest>" card appears and creates a suggested bubble. Provisional decisions #49–#52.
178 backend tests pass.

### S5
Backend: `bubbles.py` (suggested-bubble helper with the cap), `suggest.py` (background suggester), `badges.py` (icon/colour
lookup, whole-word regexes), `routes_flows.py` (`/dna/text`, `/missions/{id}/complete|abandon`, `/stamps/{id}/pin|unpin`,
`/field-notes/ask|helpful`, `/archetype`), `StateView.bubble_styles`. Frontend: generated API types (`npm run gen:api`), `api.ts`,
react-query hooks, toasts with Undo, bottom sheets, the three pages and ~20 components. Verified over real HTTP with uvicorn
(CORS, board, accept, complete, archetype). A real-browser walkthrough was NOT possible unattended: check it first.
Bug found and fixed while testing: badge keyword matching used substrings ("teams" matched "tea"). 209 backend + 52 frontend tests pass.

### S6
`routes_dev.py` (`GET /dev/telemetry`, `POST /dev/reset`), `DevMode` context + `DevDrawer` (opened from a wrench button in every
header), regenerated API types. Keep/Restore/Undo were already wired in S5. Added `tests/test_smoke_flow.py`: the README walkthrough
through the API (anchor, board, decline + Undo, accept, Field Notes, complete, keep/restore/mute, DNA text, archetype, trips,
replay equals live state, nothing learned). 218 backend + 63 frontend tests pass.

### S7
`board.py` split into `prepare_board` / `commit_board` (+ `state_fingerprint`), `save_candidate_pool`, `pregen.py` (background
pre-generation served on Refresh, invalidated by any change of the board's inputs), `docs/HOW_TO_ADD_A_LEARNER.md`, `eval/README.md`,
a 13-quest Florence mock bank, final README. `test_add_learner.py` proves "one file + one registry line" with a toy learner (scores reach
the cards, `update` gets the feedback, its deltas are logged, replayed and undone). 241 backend + 63 frontend tests pass.
