# Plan: Trip DNA bubbles v2 (per-trip sets, drop, no cap, themes, similar bubbles)

> **Historical document** (how the work was planned and built; all milestones are done). For the current state read `README.md` and `docs/SKELETON_BRIEFING.md`.

## Progress
- [x] B1 per-trip bubbles, drop, no cap, blank/copy trips, per-trip archetype, Undo of drops (backend + minimal UI)
- [x] B2 `bubble_relate`, `register_bubbles`, similarity fallback, themes in the backend
- [x] B3 Trip DNA UI: theme sections, Because lines, trip memory view

## Context
The skeleton (S0–S7, branch `skeleton`, last commit `df878e8`) shipped with **global** bubbles, a **mute** (×) that only hides a bubble
for one trip, a **cap of 8** suggested bubbles (the oldest is deleted silently) and dedupe by exact name only. Review feedback:
1. × should **drop** a bubble completely, with no negative meaning (a "Renaissance Architecture" bubble from Florence makes no sense in
   Taipei, but it does not mean you now dislike it).
2. Each trip should **own its bubble set**: a new trip restarts blank, can **load** the set of another trip (then delete what does not
   apply), and a finished trip's final Trip DNA stays saved as a **memory** you can revisit.
3. **No cap**: suggestions must never disappear before the user reads them. Make many bubbles easy to read: **sections / colour per theme**.
4. **Similar bubbles**: tell **synonyms** (merge, keep the initial one) from **related** ones ("because you liked X you might like Y").
   Question raised: use text embeddings?

Answers already given (all "recommended"): blank new trip + optional "Load interests from…"; taste kept / confidence reset when loading;
LLM judge now, embeddings later; themes assigned by the LLM from a fixed list with code keywords as fallback.
Archetype is saved per trip (follows from "final DNA saved as memory"). Branch: new `bubbles-v2` from `skeleton`. After each milestone: run tests, update README,
summarise, **stop for review** (CLAUDE.md "How to work").

## My view on embeddings (answer to the question)
Good idea as a **signal**, not as the decider, and not too hard, but it is the less reliable half of this job:
- Tags are 2–3 words with no context; small models embed them poorly ("Night Markets" vs "Night Clubs" score high yet differ; "Onsen" vs
  "Hot Springs" can score low). Synonym vs related is a *band* between two thresholds that overlap; picking them needs labelled data.
- A local model (sentence-transformers) pulls in torch + ~100 MB+ of weights; an API call needs a provider/key we do not have yet.
- It gives a score but no reason; the LLM judge gives "Because you like Night Markets" for free, understands Chinese tags (Taipei!), and costs
  ~$0.0003 per batched call.
So: **LLM judge now** (one batched call, mock fallback), and keep the door open: all similarity goes through one function (`relate`) so an
embedding pre-filter can slot in later. To make that later step measurable I add a small **labelled pair set** (same / related / different)
now, used to test the offline fallback and later to compare embeddings vs LLM (nice experiment for report §1.4). `LEARNING_METHODS` already
lists embedding similarity for quests (F2); this would be the bubble-side twin.

## Design

### A. Bubbles belong to a trip (milestone B1)
- **Model:** `Trip.bubbles: dict[str, Bubble]`; remove `Profile.bubbles` and `Trip.enabled_bubble_ids` (mute disappears). Add `Trip.dropped: list[str]`
  (slugs; the suggester / wildcard / notes never re-suggest a dropped bubble *in this trip*; typing it again re-adds it).
  Move `archetype`, `archetype_needs_refresh`, `top3_ids` from Profile/AppState to `Trip`. `Profile` keeps `display_name`, `helpful_counts`,
  `stamps`, `constraint_library` (those are about the person, not the trip).
- **Bubble** gains `theme`, `aliases: list[str]`, `related_to: list[str]`, `because: str` (all default empty; B2 fills them).
- **Drop** = `BUBBLE_STATUS_CHANGE action="drop"` carrying a snapshot of the bubble. It deletes the bubble from the current trip only, adds the slug to
  `trip.dropped`, is **never a learning signal** (no y, no θ/v change; learners just stop seeing it). Works for active, suggested and avoided bubbles
  (× on an avoided bubble forgets the avoidance; **Restore** stays the way to un-avoid). `mute`/`unmute` stay in the event schema only so old logs still load (ignored).
- **Undo** now undoes the most recent **FEEDBACK or bubble drop** (a drop's snapshot comes back; toast "Dropped X · Undo"). Amends spec §5/§10 and DECISIONS #38.
- **New trip:** `POST /trips {name, city, copy_from_trip_id?}`. Default = blank. With `copy_from_trip_id`: copy that trip's bubbles keeping `status`, `origin`, `θ`,
  **reset `v=1`, `d=0`** (a prior with fresh uncertainty); dropped list not copied. `TRIP_CREATED` carries the whole trip including its bubbles, so replay never
  depends on another trip's later changes. Seed bubbles go into `trip_1`.
- **Blank trip:** `GET /board` with no active bubbles returns an empty board with a note ("Add a few interests in Trip DNA first"), **no LLM call**; the Quests tab shows a card linking to Trip DNA.
- **Memory:** Past Trip Loadouts shows, per trip, its archetype title and an expandable read-only list of its final interests; Load switches to it.
- **No cap:** delete `MAX_SUGGESTED_BUBBLES`, the drop-oldest logic in `bubbles.add_suggested`, and the wildcard cap in `select_prompt_bubbles`.
- **Learner contract:** signatures unchanged. `History.bubbles` now means the **current trip's** bubbles (documented in `HOW_TO_ADD_A_LEARNER.md`, `LEARNING_METHODS.md`).
  Consequence to tell the team: θ/v are per trip, so each trip starts cold unless a set is loaded.

### B. Similar bubbles: one entry point (milestone B2)
- **`bubbles.register_bubbles(store, proposals, source)`** becomes the *only* way bubbles are created (Trip DNA text, Passport note, Field Notes question,
  background suggester, wildcard). It: normalises; skips slugs already present / aliased / in `trip.dropped` (unless the user typed it); calls the new
  **`bubble_relate`** LLM call once for the whole batch; applies the verdicts:
  - **SAME** (`same_as` an existing bubble): create nothing, keep the original name, remember the other name in `aliases`. If the *user* typed it, it counts as
    re-typing the original (θ ≥ 0.8; avoided → active with d = 0; suggested → active). From AI sources it is silently skipped.
  - **RELATED**: create the suggestion with `related_to` (≤ 2 ids) and `because` ("Because you like Night Markets"); shown in the UI and usable by learners later (transfer priors).
  - **DIFFERENT**: create normally. User-typed bubbles are always `active` (typed), only the theme is added.
- **`bubble_relate.v1.txt`** (DRAFT, `TODO(prompt-review)`, listed in `docs/PROMPTS.md`): input = existing bubbles (id: name, theme) + new tags; output (strict schema) per tag
  `{tag, relation: same|related|different, same_as, related_to[], theme, reason}`. It also assigns the **theme** (one call does both jobs).
- **Fallback (mock mode and LLM failure):** `backend/app/similarity.py`, pure and deterministic: normalised-token Jaccard ≥ 0.6, plural/stem handling and the alias words of
  the mock theme table → SAME; same theme → RELATED to the nearest same-theme bubble; theme from code keywords. Precision first: it must never call different things SAME.
- **Wildcards:** the wildcard tag is judged before verification; a synonym of an existing bubble drops that quest (the board moves on), otherwise the new bubble gets its theme/related.
- `bubble_extract` keeps its `merge_id` (the LLM already sees the list); `register_bubbles` still re-checks, so nothing slips through.
- **Embeddings:** not built. `relate()` is the seam; an optional embedding pre-filter + threshold study is recorded as a future task in `LEARNING_METHODS.md` / `OPEN_QUESTIONS.md`.
  Added now: `backend/tests/fixtures/bubble_pairs.json` (~40 labelled same / related / different pairs) to test the fallback and to benchmark any future method.

### C. Themes and a readable Trip DNA (B2 backend, B3 UI)
- **Fixed theme list owned by code** (`badges.THEMES`: id, label, colour): Food & Drink, Culture & History, Nature & Outdoors, Nightlife & Social, Shopping & Crafts,
  Wellness & Relax, City & Architecture, Other. `badges.theme_for(name)` = keyword fallback. The LLM may only pick from this list; anything else becomes Other.
  `StateView` gains `themes` (list) and `bubble_styles[id]` gains `theme`, `theme_color`, so the UI hardcodes nothing.
- **UI (`BubblePills`):** sections per theme (coloured dot, count, collapsible); pills tinted by theme; inside a section: active, then suggested (dashed, ✓ Keep, "new" dot,
  "Because you like …" line), then avoided (muted, Restore). × = Drop everywhere, with an Undo toast. A line "N suggestions to review" at the top. No bubble ever disappears by itself.
- **Create Trip dialog:** name, city, "Start blank" (default) or "Load interests from: <trip>". Past trips list gets the memory view described above.
- **Developer Mode:** bubble table shows theme, related_to, aliases, trip name; the "sent in last prompt" column stays.

## Files
Backend (≈12): `models.py`, `state.py`, `controls.py`, `bubbles.py`, `similarity.py` (new), `badges.py`, `selection.py`, `board.py`, `flows.py`, `suggest.py`, `routes_core.py`,
`routes_flows.py`, `routes_dev.py`, `llm.py` + `llm_schemas.py` + `mock_llm.py` + `prompts/bubble_relate.v1.txt`, `config.py` (remove cap), `learners/base.py` (doc only).
Frontend: `lib/{types,api,queries}.ts` (regenerate `api-types.ts`), `components/dna/{BubblePills,TripList,ArchetypeCard}.tsx`, `pages/{TripDnaPage,QuestsPage}.tsx`,
`components/dev/DevDrawer.tsx`, `test/fixtures.ts`, page tests.
Docs: `DECISIONS.md` (new #56+: per-trip bubbles amend spec §3 `Profile.bubbles`/`Trip.enabled_bubble_ids`; Undo covers drops; no cap supersedes the cap in #41;
`bubble_relate` + themes; copy semantics), `SKELETON_SPEC.md` amendment notes, `PROMPTS.md`, `README.md`, `POC_NOTES.md` (Fig 2), `HOW_TO_ADD_A_LEARNER.md`,
`LEARNING_METHODS.md`, `OPEN_QUESTIONS.md`.

## Milestones (stop for review after each)
- **B1: per-trip bubbles, drop, no cap, blank/copy trips, per-trip archetype, Undo of drops.** Backend + the minimum UI to keep the app usable (× = drop, Create Trip option).
- **B2: `bubble_relate`, `register_bubbles`, similarity fallback, themes in the backend,** labelled pairs fixture.
- **B3: Trip DNA UI:** theme sections/colours, Because lines, suggestion counter, trip memory view, Dev Mode columns.

## Tests (examples)
- Model/state: per-trip isolation (drop in trip 2 leaves trip 1), copy keeps θ/status and resets v/d, replay == live after create/copy/drop, Undo of a drop restores the bubble and
  removes the tombstone, old mute events ignored, blank trip → empty board with no LLM call, dropped bubble is not re-suggested but can be re-typed, no cap (20 suggestions all survive).
- Similarity: labelled pairs (fallback never marks different/related pairs SAME; recall on obvious synonyms), SAME from user text = re-type with original name + alias, SAME from the suggester = skipped,
  RELATED stores `related_to`/`because`, batched single call, LLM failure → fallback, theme from LLM must be in the list else Other, wildcard synonym drops the quest.
- API: `/trips` with and without `copy_from_trip_id`, `/bubbles/{id}/drop`, telemetry fields; learner toy test still passes with `History.bubbles` = trip bubbles.
- Frontend: sections by theme, drop + Undo toast, Because line, create trip with load option, blank-trip CTA, memory view.
- Fresh-clone run (backend tests, `npm ci`, frontend tests, build) at the end of each milestone.

## Verification
`cd backend && pytest -q`; `cd frontend && npm run gen:api && npm test && npm run build`; update the README walkthrough (drop a bubble + Undo, create a blank trip, load from a trip, see themes and
"Because you like…"); `tests/test_smoke_flow.py` extended with: drop, blank trip, load-from-trip, relate. A human click-through in a browser is still required (not possible unattended).

## Risks and things to tell the team
- Old `events.jsonl` logs from before this change replay approximately (bubbles of old extra trips are empty); use Developer Mode → Reset.
- Per-trip θ/v means every trip is a cold start for learners unless a set is loaded (that is the intent; transfer between trips becomes an explicit user action).
- One more LLM call per batch of new tags (~$0.0003); mock mode is free. The prompt is a DRAFT like the others.
- Without a cap, suggestions can pile up; themes + synonym merging + drop are the mitigation. If it still floods, a *generation throttle* (not deletion) is a possible later tweak.
