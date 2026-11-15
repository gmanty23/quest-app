# Night report: skeleton S0–S7 (unattended run, 15 Nov 2026)

> **Historical document.** It describes how the skeleton was built overnight. For the current state read `README.md` and `docs/SKELETON_BRIEFING.md`.
> Final counts at hand-off (16 Nov 2026, after Bubbles v2, themes, Developer Mode v2 and the "Why this quest?" sheets): **406 backend and 126 frontend tests pass**,
> a fresh clone passes both suites and the build, and the project owner click-tested the UI in a browser (the "not possible unattended" notes below were resolved that way).

**Result:** all eight milestones are done and committed locally on branch `skeleton` (never pushed, `master` untouched).
No learning method was implemented (only the `passthrough` placeholder). Everything runs in mock mode.
**Not done / not possible unattended: a human click-through of the UI in a real browser.** See "Check first".

## Test results (final commit `4352436`)
| Suite | Result |
|---|---|
| `cd backend && pytest -q` | **241 passed** |
| `cd frontend && npm test` | **63 passed** (8 files) |
| `cd frontend && npm run build` (tsc + vite) | OK (one chunk-size warning: 535 kB, harmless) |
| Fresh `git clone` of the branch → backend tests, `npm ci`, frontend tests, build | all pass (checked in a scratch dir) |
| Real HTTP smoke test (uvicorn on a temp data dir, curl) after S5 | CORS, board, accept, complete, archetype, usage log all worked |
| `git grep` for keys, tracked `.env` files | none |

No test is marked `xfail` and none was weakened to pass. Two of my own bugs were found by tests and fixed along the way
(badge keywords matched substrings: "teams" got the *tea* icon; a mock wildcard theme that the social-battery filter always
dropped blocked all later wildcards).

## Per milestone
| | Commit | What |
|---|---|---|
| S0 | `6f6cb28` | docs moved to `docs/` + POC_NOTES, DECISIONS #24–#48, OPEN_QUESTIONS; backend config/constants, `/health`, Taipei (42 landmarks) and Florence city data; Vite + Tailwind v4 shell with the POC theme, 3 tabs |
| S1 | `1f32b46` | Pydantic model + 18 typed events, pure reducer, replay, append-only Undo, `Store` (event log + snapshot), signals, controls, `/state /trips /settings /bubbles /undo`, Taipei seed state |
| S2 | `8891b7b` | `LLMService` (strict schema, validation, 1 retry on the fallback model, safe fallbacks, usage log), `MockLLM` + 42-quest Taipei bank, 6 DRAFT prompts, `docs/PROMPTS.md` |
| S3 | `ba17123` | verifier: business checks, hard filters, geocoder (cache, 1 req/s, landmark fallback, GEO_MOCK), Haversine, audit rows; `scripts/check_landmarks.py` (written, not run) |
| S4 | `6044480` | the §11 `Learner` Protocol (pinned by a signature test), `passthrough`, bubble selection, shared exploit/probe helper, `build_board`, `GET /board`, `POST /feedback` |
| S5 | `c15a645` | Trip DNA text, complete / abandon (can teach), pin, Field Notes, archetype button, background bubble suggester, badge lookup; the whole frontend (generated API types, react-query, quest board, sheets, map, active missions, Field Notes, Passport, Trip DNA, toasts with Undo) |
| S6 | `fe266fc` | Developer Mode (`/dev/telemetry`, `/dev/reset`, drawer from every header), learner/adaptability switch, end-to-end smoke test |
| S7 | `4352436` | prepare/commit board split, background pre-generation, candidate pool hook, `HOW_TO_ADD_A_LEARNER.md` (proved by a toy-learner test), `eval/` stub, Florence mock bank, full README |

## How to run it
```bash
cp .env.example backend/.env                       # (I already refreshed backend/.env from it: CITY=taipei)
cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --port 8000   # Swagger: /docs
cd frontend && npm install && npm run dev          # http://localhost:5173
```
`python` is not on this shell's PATH; I used `~/miniconda3/envs/quest/bin/python` (the `quest` env, Python 3.11) for everything.
The README has a 3-minute mock-mode walkthrough and the full feature table with statuses.

## Things that differ from the spec or that I decided (all recorded)
Agreed with you before (DECISIONS #24–#44, summarised in `docs/SKELETON_PLAN.md`). **Provisional, please review:**
- **#45 Undo is append-only** (`UNDO` event; replay skips the target and what it caused). Accept / abandon / complete are separate events so
  Undo keeps the mission / stamp (spec §10 "an accepted mission stays").
- **#46** one seeded RNG per board `[seed, board_counter]`. **#47** frontend types generated from OpenAPI (`npm run gen:api`).
- **#48** constraint keyword table, suggester cadence (every 3rd feedback, ≥ 10 min), cap of 8 suggested bubbles, Taipei seed bubbles.
- **#49** exact ties in bubble selection rotate with the board counter (otherwise the same 5 bubbles on every board while nothing learns).
- **#50** a taste-dislike `avoid_theme` becomes a soft session constraint "Avoid X", not an avoided bubble.
- **#51** the wildcard probe is listed first among probes so it actually reaches the board. **#52** `GET /board` returns the cached board unless `refresh=true`.
- **#53** prepare/commit split + background pre-generation (an extra LLM call per answer with a real key; `PREGEN=0` turns it off).
- **#54** generated candidate pools are gitignored (freeze with `git add -f`). **#55** mock banks per city (Taipei 42, Florence 13).
- Spec deviations in code: `Trip.session_constraints` is `list[Constraint]` (text + kind); `bubble_extract` output has an `avoid` flag;
  `History.apply_bubble_deltas(learner, deltas)` takes the learner name first; `select_exploit_probe` takes an extra `ctx` argument;
  `/dna/text` returns `{state, added, merged, avoided}`; `POST /stamps/{id}/{pin|unpin}` and `POST /missions/{id}/abandon` are new;
  a 6th LLM call `bubble_suggest`. The Learner Protocol itself is exactly §11.
- Housekeeping: I committed your pending `CLAUDE.md` / `.gitignore` edits in S0 (as planned), and overwrote the untracked
  `backend/.env` with `.env.example` (it only differed in `CITY`).

## Open questions
`docs/OPEN_QUESTIONS.md` has the full list. The ones that matter most:
1. Is "abandon with a reason teaches the learner, but Undo does not bring the mission back" what you want?
2. Pre-generation doubles LLM calls per answered card when a real key is used. Keep it on by default?
3. Taipei coordinates are from memory: run `python backend/scripts/check_landmarks.py taipei` once with network and a real `NOMINATIM_USER_AGENT`.
4. Which note / mock extraction behaviour do you want from the real `bubble_extract`? The mock is crude (comma / "and" split).

## What I would check first (in this order)
1. **Click through the UI in a browser** (README walkthrough). I could only test it with a mocked API plus a backend HTTP smoke test.
   Likely rough spots: bottom-sheet and toast stacking, the floating Refresh / Replan buttons over the nav, the Leaflet map (tiles need
   internet), mobile width, long text overflow, the wax-seal SVG text on arcs.
2. **Read the provisional decisions** above, especially #45 (Undo semantics), #49 and #53.
3. **Review the 6 prompt drafts** (`docs/PROMPTS.md`): they are untested against a real model and carry no few-shot examples.
4. **When the OpenRouter key arrives:** `LLM_MOCK=0`, run one board, read `data/llm_usage.jsonl`; the real path (`_real_call`) has only been tested against a fake client.
5. Known limits: the event log grows with every board (a `BOARD_SHOWN` carries its candidates) and Undo replays the whole log; single user and
   single process; `GET /board` changes state on first call; mock banks repeat after a few refreshes; very new toolchain versions
   (TypeScript 7, Vite 8, Vitest 5, React 19): `openapi-typescript` runs through `npx` because it wants TypeScript 5.

## Process notes
Nothing outside the repo was touched except the scratchpad and pip / npm package downloads into the `quest` env and `frontend/`.
One command hung (a stray `python3 -` waiting on stdin) and was stopped; no side effects.

---

# Addendum: Bubbles v2 (branch `bubbles-v2`, built straight through B1 → B3 on request)
Plan and progress: `docs/BUBBLES_V2_PLAN.md`. Decisions #56–#63 in `docs/DECISIONS.md`. **Tests: 324 backend, 78 frontend, build OK; a fresh clone of the
branch passes all of it.** As before, no human browser click-through was possible.

| | What |
|---|---|
| B1 `bddfb7e` | each trip owns its bubbles, archetype and a list of dropped ones; × **drops** (no negative meaning, no learning signal, Undo restores it); new trips start blank or load another trip's set (taste kept, v/d reset); **no cap** on suggestions; the board is per trip; blank trips make no LLM call |
| B2 `69b3b51` | `register_bubbles` is the only way bubbles are created; one batched `bubble_relate` call (draft prompt) decides **same** (merged into the original, alias kept) / **related** ("Because you like X") / **different** and picks one of 8 code-owned **themes**; deterministic lexical fallback (mock mode, LLM failure); wildcards are judged too; labelled pair fixture |
| B3 | Trip DNA in coloured theme sections, Because lines, "N suggestions to review", collapsible sections, a memory view of each past trip's interests, Developer Mode columns (theme, aliases, links) |

**Found and fixed on the way:** bubble ids stripped non-ASCII, so every Chinese tag became `b_x` and 2-character tags were dropped (now Unicode-safe, #63); a dropped wildcard
used to still reach the board as a card with a bubble that did not exist; my own usage-log assertions were looking at the wrong directory (the alias test passed vacuously).

**Embeddings (your question):** not built; the reasoning is in `docs/BUBBLES_V2_PLAN.md` and #62. `similarity.relate` is the seam and `bubble_pairs.json` (41 labelled pairs, written by me, please review and
add Chinese pairs) is the benchmark (task T16).

**Check first:** (1) click through the Trip DNA screen (sections, Because lines, drop + Undo, create trip with Load from, memory view); (2) run a real `bubble_relate`
once a key exists: it has only been exercised through a fake client, and the mock fallback cannot judge other languages; (3) whether the theme list and colours feel right; (4) #60: switching trips clears the
displayed board (switching back generates a new one).
