# Open questions and provisional choices
Each item is a choice made without a full discussion while the skeleton was built. The team should review them and either confirm
(then drop "PROVISIONAL" in `DECISIONS.md`) or change them (append a new decision). Start with "To do before the demo" below.

## To do before the demo
- [ ] Get the OpenRouter key, set `LLM_MOCK=0`, run one real board and read `data/llm_usage.jsonl` for the cost; then update the README ("real path: tested"). The real path has only run against a fake client.
- [ ] Verify the 42 Taipei landmark coordinates: `python backend/scripts/check_landmarks.py taipei` (needs network and a real `NOMINATIM_USER_AGENT` contact in `backend/.env`). Extend `data/cities/taipei.json` and the Taipei mock bank if boards repeat too soon (task T11).
- [ ] Review the 7 DRAFT prompts (`docs/PROMPTS.md`, task T10), including `bubble_relate` (never run against a real model).
- [ ] Review and extend `backend/tests/fixtures/bubble_pairs.json` (41 labelled pairs written by the skeleton author; add Chinese pairs) before using it as a benchmark (task T16).
- [ ] Freeze a candidate pool for the demo city (task T9, needs the key); the generated pools in `data/candidate_pool/` are gitignored, add the frozen one with `git add -f`.
- [ ] Ask the professor what "fusional learning" means (fusion of learners is the working interpretation; the alternative is federated learning).
- [ ] Taipei personas for the evaluation (the plan's personas use Florence-era bubbles such as AC2 and Renaissance architecture).

## Provisional decisions
- #45 Undo is append-only (UNDO event), not a rewrite of events.jsonl.
- #46 Per-board RNG seeded by (state.seed, board_counter).
- #47 Frontend types generated from OpenAPI.
- #48 Constraint keyword table, suggester cadence, Taipei seed bubbles (the cap of 8 was removed by #59).

- S1: `MISSION_ACCEPTED / MISSION_ABANDONED / MISSION_COMPLETED` are separate, non-undoable events so Undo only
  removes the FEEDBACK signal (and what it caused). Check this matches your intent for abandon-with-reason.
- S1: user-typed avoided bubbles ('Avoid Tourist Traps') get θ = −1.0; `ConstraintKind` has no `battery`.
- S1: Trip.session_constraints is `list[Constraint]` (text + kind), not `list[str]` as in spec §3.

- S2: `bubble_extract` schema has an extra `avoid` boolean (needed for negative interests, #42); `bubble_suggest` is a
  6th call; `ArchetypeOut.title` length (≤ 4 words) is only requested in the prompt, not enforced by the schema.
- S2/S7: the Florence mock bank is small (13 quests): a Florence trip works in mock mode but repeats after a few boards. A city with no bank falls back to Taipei's (no places resolve).
- S2: reasoning-model detection for `reasoning.effort=low` is a name heuristic (`REASONING_MODEL_HINTS`).

- S4: #49 tie rotation, #50 avoid-theme as a soft constraint, #51 wildcard listed first, #52 `/board` caching. With no
  learner the favourites are effectively random among equal typed bubbles; that is intended until the bandit exists.
- S4: `History.apply_bubble_deltas(learner, deltas)` takes the learner name first (the spec only says "`hist.apply_bubble_deltas(...)`").
  `select_exploit_probe` takes an extra `ctx` argument (favourite/probe ids and names) for honest roles and the `why` text.

- S5 (resolved): the UI was click-tested in a real browser by the project owner before the hand-off; automated UI tests use a mocked API.
- S5: map tiles come from tile.openstreetmap.org (needs internet); OSM's tile policy asks for a real contact/app identity for heavy use.
- S5: `POST /dna/text` returns `{state, added, merged, avoided}` (not a bare StateView) so the UI can say what changed.
- S5: stamps are filtered by the current trip's city; the Showcase shows pinned stamps from every city.
- S5: the mock `bubble_extract` is crude (comma/"and" split, a few prefixes); the real LLM will behave differently.

- S7: #53 prepare/commit split + background pre-generation (an extra LLM call per answer with a real key; `PREGEN=0` to disable),
  #54 candidate pools are gitignored, #55 mock banks.
- S7: `GET /board?refresh=true` serves a pre-generated board only for the same learner; `BoardView.pregenerated` tells the UI (unused so far).
- S7: pre-generation runs in FastAPI `BackgroundTasks` (a thread after the response); under heavy parallel use two prepared boards can race:
  the last one wins and a stale one is dropped by the fingerprint check.

- Bubbles v2 (B1): #60 the displayed board is cleared when you switch or create a trip (switching back generates a fresh board); a dropped bubble's
  tombstone is per trip; old `events.jsonl` logs replay approximately (legacy mute events ignored, extra trips of old logs start blank): use Developer Mode → Reset.
- Bubbles v2 (B1): θ/v are per trip, so every trip starts cold unless a set is loaded. The bandit (T1) must key its state by trip, which the contract already gives it
  (`History.bubbles` is the current trip's set).

- Bubbles v2 (B2): `bubble_relate` is a 7th LLM call (a DRAFT prompt, never run against a real model; mock mode uses the lexical fallback, which cannot
  judge other languages: only the LLM can say "夜市" = "Night Markets"). Cost: one batched call per creation event (~$0.0003 with a small model).
- Bubbles v2 (B2): embeddings are a recorded future task (T16 in `LEARNING_METHODS.md`): pre-filter the nearest existing bubbles, compare with the LLM judge on
  `bubble_pairs.json`. The labelled pairs were written by me; the team should review them (and add Chinese pairs) before using them as a benchmark.
- Bubbles v2 (B2): a user-typed synonym of an *avoided* bubble restores it (consistent with #9) even if the typed text was positive about something that merely looks the same.

- Themes (#64): an LLM that deliberately answers "other" is overridden by the keyword lookup when the lookup knows the tag (harmless: themes are cosmetic). Tags in other
  languages (e.g. "夜市") stay in Other in mock mode; only the LLM can place them.

## Blocked / stubbed
- OpenRouter key missing: real LLM path implemented but untested (README says so).
- Taipei landmark coordinates are from memory; `backend/scripts/check_landmarks.py` (S3) verifies them against
  Nominatim but was NOT run (mock-only run, no network).
- `NOMINATIM_USER_AGENT` still has the placeholder contact.
- No voice input, no photo upload (planned).
