# Decisions log
Append new decisions at the bottom with date and reason. Do not silently change an existing decision.

| # | Decision | Why |
|---|---|---|
| 1 | Frozen LLM via OpenRouter + online bandit in Python; no fine-tuning in M3 | Unit 7 diagnosis: gaps are information and constraints, not capability; keeps user control |
| 2 | LLM does language only; maths, rules, distances, verification in code | Unit 7 §1.3; LLM cannot know user location |
| 3 | Board = 5 cards: 3 exploit + 2 probe; LLM generates 8 candidates (5 exploit + 3 probe) | Professor-era tweak (was 3 cards / 6 candidates) |
| 4 | K = 5 bubbles in the prompt: top-3 by θ + top-2 by 1/√v (Plan A); avoided bubbles in `<avoid_themes>` | PURPLE default K; one transparent exploration mechanism |
| 5 | Unified pointwise update, decay only on the quest's bubbles, clip ±2; no pairwise updates | No double counting |
| 6 | Avoid rule: θ < −0.5 or (d ≥ 2 and θ < 0); d counts only 1-bubble declines, reset on accept | One decline never bans a liked bubble |
| 7 | Promotion: suggested → active at θ ≥ 0.15 or Keep | Single consistent rule |
| 8 | Undo removes the last FEEDBACK event (and its LEARNER_UPDATE) only and replays; accepted mission stays active | Matches "Undo last feedback" |
| 9 | Re-typed avoided bubble → active, d = 0, θ = max(θ, 0.8) | Explicit user statement overrides past inference |
| 10 | Distance via Haversine from a manual "I'm near…" anchor; Nominatim geocoding with cache + city fallback file | No tracking; reliable demos |
| 11 | City is config; POC data Florence, demo Taipei | Professor-facing docs use Florence for now |
| 12 | Default model openai/gpt-4o-mini, fallback anthropic/claude-haiku-5.5 | Cheap, structured output; budget ≤ $40 |
| 13 | Learning methods are plug-ins behind the Learner interface; baselines 0a/0b are plug-ins, not skeleton | Fair comparison |
| 14 | "Fusional" interpreted as fusion of learners (pending professor confirmation) | Federated needs many users |
| 15 | Field Notes stays in the skeleton (Q&A, 👍 counts, question mining) and is identical across learners | Scope; may be added to LLM rankers later |
| 16 | Lovable POC kept in `reference/lovable-poc/` (read-only); `frontend/` built fresh copying its look; screenshots in `docs/screenshots/` | POC has hard-coded data and scripted interactions that must not leak into the real app |
| 17 | Skeleton implements NO learning method; placeholder learner `passthrough` (LLM order, p = None, no update) | Team wants every method, even baselines, as comparable plug-ins (15 Nov 2026) |
| 18 | Bandit (plug-in A) is task T1, taken by the skeleton owner right after the skeleton | Owner knows the maths; test vectors ready |
| 19 | Work is a task list to pick from (LEARNING_METHODS §Task list), not a fixed per-person split | Team decides later |
| 20 | No OpenRouter key yet: placeholder, LLM_MOCK=1 default, real path implemented but untested | Key pending |
| 21 | All prompts are versioned DRAFT templates tagged TODO(prompt-review), indexed in docs/PROMPTS.md | Must be reviewed by the team; comparable eval runs |
| 22 | README.md documents every feature with status and how to try it; updated in the same commit | Team hand-off and report |
| 23 | POC screenshots+comments PDF in docs/screenshots/; summarised once into docs/POC_NOTES.md, PDF opened only for visual detail | Saves context/tokens |
| 24 | Context docs live in `docs/`; the POC PDF stays in `docs/screenshots/` | Matches CLAUDE.md / SETUP (15 Nov 2026) |
| 25 | Runtime data is gitignored (`user_state.json`, `events*.jsonl`, `llm_usage.jsonl`, `geo_cache.json`, `photos/`); `data/cities/` and `data/seed_state.json` are committed | Reproducible clones, no personal data in git |
| 26 | One branch `skeleton` for S0–S7, one commit per milestone; per-learner branches to be decided with the team | User answer |
| 27 | Frontend: plain Vite SPA (no router, no SSR), npm, Tailwind v4, react-query, react-leaflet; 3-tab nav Quests · Passport · Trip DNA | POC is 3 tabs; SSR/TanStack Start not needed |
| 28 | Profile has `display_name` (seed "Alice M."), initials avatar, no "Day N" | User answer |
| 29 | No "AI Cultural Insight" box in the journal; show `badge_motto` + place | Not in the spec |
| 30 | Mic/voice buttons hidden; README lists voice as planned | Out of scope |
| 31 | Icons and stamp design from a code lookup (bubble id → keyword table → Compass fallback); LLM never picks icons | CLAUDE.md LLM/code split |
| 32 | Constraints are open-ended free text. Known kinds → hard filters in code (raining, tired/too_far, too_expensive→budget_only, battery −1); other text → soft hint in the quest_batch prompt. Used constraints are kept in `profile.constraint_library` and offered as "Frequent constraints" chips. Chips toggle; removal writes `CONSTRAINT_REMOVED`. Decline custom text → `decline_reason`; replan text stored as typed | User answer (Q10–12) |
| 33 | Rating: y = 1 if save_pref else (stars−1)/4; nothing given → no FEEDBACK; note is always mined for suggested bubbles | User answer (Q13) |
| 34 | Abandon takes an optional reason and can teach the learner: `MISSION_ABANDONED` + `FEEDBACK kind=abandon`, y by the Decline rules (no reason → y = null). Endpoint `POST /missions/{id}/abandon`. Learner signature unchanged | User answer (Q14) |
| 35 | Pin/unpin a stamp: `POST /stamps/{id}/pin\|unpin` → `STAMP_PIN_CHANGE` | Q15 |
| 36 | New `BOARD_SHOWN` event (candidates, cards, learner, scores, audit, cost, latency); Refresh with unanswered cards gives no signal | Replay needs candidates (Q16, Q21) |
| 37 | New `FIELD_NOTE_ANSWERED` event; FieldNote gets `title`; subquest ticks are client-side only | Q17, Q19 |
| 38 | Undo removes the last FEEDBACK plus the LEARNER_UPDATE and CONSTRAINT_ADDED it caused; after a rating the stamp stays. Amends #8 | User confirmed (Q18) |
| 39 | `seen_places` updated only on accept/decline/abandon/complete, plus a one-round exclusion of the replaced board's places on Refresh. Alternative (mark every shown place) kept as a code comment | User answer (Q20) |
| 40 | Answered cards leave the board; Refresh serves the pre-generated board | Q22 |
| 41 | Wildcard bubbles allowed on every board (`wildcard_tag` on ≤ 1 probe quest) to encourage exploration; replaces the "fewer than 2 bubbles with v ≤ 2" trigger. Cap of 8 pending suggested bubbles | User answer (Q23) |
| 42 | Favourite ties: θ desc, v desc, name. Negative typed interests become `avoided / user_explicit` bubbles and go to `<avoid_themes>` | Q24, Q25 |
| 43 | Taipei is the initial city from S0 (`CITY=taipei`, `data/cities/taipei.json`, Taipei seed and mock bank); Florence kept as a second config; Create Trip = city + name | User answer (Q27, Q28, Q30) |
| 44 | Background `bubble_suggest` (6th LLM call) adds up to 2 suggested bubbles periodically; the Trip DNA tab shows them on return. The archetype refreshes only from its own button | User answer (Q31) |
| 45 | PROVISIONAL — review. Undo is append-only: an `UNDO {target_event_id}` event; replay skips the target and every event whose `caused_by` points at it. Source of truth = seed + `events.jsonl`; `user_state.json` is a cache | Keeps "every state change is appended"; same result as remove-and-replay |
| 46 | PROVISIONAL — review. One RNG per board: `default_rng([state.seed, board_counter])` | Reproducible boards under replay |
| 47 | PROVISIONAL — review. Frontend API types are generated from FastAPI's OpenAPI with `openapi-typescript` | Prevents TS/Pydantic drift |
| 48 | PROVISIONAL — review. Constraint keyword table, suggester cadence (every 3rd FEEDBACK, ≥ 10 min apart), cap of 8 suggested, Taipei seed bubbles (Night Markets, Quiet Cafés, Temples & Shrines, Street Food, Scenic Walks, Museum Days, Hiking Trails, Local Markets; Avoid Tourist Traps avoided) | Details beyond the user's answers |
| 49 | PROVISIONAL — review. Exact ties in bubble selection (same θ and v) are rotated by the board counter (then name) instead of plain name order | With no learner, plain name order would send the same 5 bubbles on every board and the mock bank would run dry after ~3 refreshes. Deviates from #42's "then name" only for exact ties |
| 50 | PROVISIONAL — review. A TASTE_DISLIKE `avoid_theme` from a custom decline is stored as a soft session constraint "Avoid <theme>" (undoable), not as an avoided bubble | Spec §5: in the skeleton nothing makes a bubble avoided except explicit user typing or a learner |
| 51 | PROVISIONAL — review. The wildcard probe is listed first among the probes (prompt rule + mock), so the 2 probe cards include the new-interest card whenever it survives verification | Otherwise the first-two-probes helper never shows it; supports #41 |
| 52 | PROVISIONAL — review. `GET /board` returns the cached board unless `refresh=true` (first call generates); `?learner=` overrides the trip's learner for that one board only | Spec §10 does not say; avoids paying for an LLM call on every page load |
| 53 | PROVISIONAL — review. Board generation is split into `prepare_board` (snapshots state under the lock, generates without it) and `commit_board` (appends the events only if the state fingerprint is unchanged). Background pre-generation parks a prepared board on the Store after accept / decline / abandon / complete; Refresh serves it if still valid (and for the same learner), else generates fresh. `PREGEN=0` disables it | Spec §2 asks for pre-generation; a prepared-but-unserved board must not be a state change, and the app must not block while the LLM runs |
| 54 | PROVISIONAL — review. Generated candidate pools go to `data/candidate_pool/<city>/<n>.json` and are gitignored; the frozen pool for the demo city is added with `git add -f` (task T9) | Spec §11 hook; keeps mock-run noise out of git |
| 55 | PROVISIONAL — review. Mock banks: 42 Taipei quests and 13 Florence quests (`backend/tests/fixtures/mock_quests_<city>.json`); a city without a bank falls back to Taipei's | A second city must work in mock mode for the Create Trip demo |
| 56 | Bubbles belong to a trip. `Trip.bubbles` replaces `Profile.bubbles` and `Trip.enabled_bubble_ids` (spec §3 amended); mute/unmute is removed. × **drops** a bubble from that trip: no negative meaning, not avoided, not a learning signal; the slug goes into `Trip.dropped` so nothing re-suggests it in that trip (typing it again re-adds it). The archetype and its drift flag are per trip (the trip's saved "final DNA" summary). `Profile` keeps only what is about the person: name, stamps, helpful counts, constraint library | User request: a Florence bubble makes no sense in Taipei without meaning you dislike it, and each trip's final Trip DNA should be a memory |
| 57 | A new trip is **blank** by default. "Load interests from…" (`copy_from_trip_id`) copies that trip's bubbles keeping status, θ, origin, theme and aliases, and **resets v = 1, d = 0** (a prior with fresh uncertainty, not proof); tombstones, constraints and settings are not copied. `TRIP_CREATED` carries the whole trip, so replay never depends on another trip's later changes | User answer; learning stays per trip, carry-over is an explicit user action |
| 58 | Undo covers the most recent FEEDBACK **or bubble drop** (a drop is undone by replay, so the bubble and its tombstone come back). Amends #8 / #38 / spec §10 | Dropping by mistake must be reversible; one Undo mechanism |
| 59 | **No cap on suggested bubbles**; nothing is ever deleted automatically. Supersedes the cap of 8 in #41 and #48 | User: suggestions must not disappear before they are read |
| 60 | PROVISIONAL — review. The board belongs to the trip you are looking at: creating or switching a trip clears the displayed board, and a trip with no *active* bubbles gets no board and **no LLM call** (the Quests tab points to Trip DNA). Old logs: legacy `mute`/`unmute` events are ignored on replay | Per-trip bubbles make a shared board wrong (Taipei cards under a Florence trip); a blank trip has nothing to write quests about |
