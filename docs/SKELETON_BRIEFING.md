# Skeleton briefing: the current state of Quest Companion, for building an interactive explainer

> Written 16 Nov 2026 for the HAICO Milestone 3 team (3 students, NTU CSIE 5648). Everything here was checked against the repository
> (code, tests, a real mock-mode run) when this file was generated; numbers in the algorithm sections were recomputed with a script.
> This file is **self-contained**: a reader (or an AI session) with no access to the repo can use it.
>
> **Phase 2 update (18 Nov 2026, branch `task/phase2-real-ai`, see `docs/PHASE2_PLAN.md` and DECISIONS #66–#76):** this briefing
> describes the skeleton *before* Phase 2. Since then the real OpenRouter path runs (budget guard, repair + funnel retry with
> feedback, no LLM call under the lock), and the board has **6 cards**: the learner's 3 exploit + 2 probe, plus a "Something new"
> wildcard added by the skeleton after `select` (`quest_batch.v2` wrote 10 quests: 5 + 3 + 2; since `quest_batch.v8`, 12 = 5 + 5 + 2, DECISIONS #105; `v9` adds the tailoring rules, #110). Probes no longer test brand-new
> interests; the `wildcard_tag` on a probe described below is gone. The Learner signatures are unchanged. Missions are written
> in two stages (P4): the board has short cards (a hook), and `quest_details` writes the full mission on open / accept, stored
> as a 19th event type, `QUEST_DETAILS_WRITTEN`.

## 0. How to use this file (instructions for the Claude session that receives it)

**Your task.** Build ONE self-contained, interactive document (a single HTML page; vanilla JS or a small inline library; no network calls,
no external data; works offline; light and dark mode; readable on a phone) that helps three students understand (a) the finished
skeleton of the app and (b) the learning algorithms they must implement next, with enough interactivity to play with the maths.

**Audience.** Strong in Python and ML, weaker in web. They know what a bandit, a sigmoid and a prompt are. They have NOT seen this codebase.
They need to leave knowing: how one board is made, what every schema looks like, where their code plugs in, what the algorithms compute, and what to do first.

**Rules.**
- Use only facts and numbers from this file. Do not invent features, endpoints, fields or numbers. If something is not covered, say so.
- Keep code samples exactly as given (they are real). Mark anything that is a draft, a mock or untested as such (section 10 lists them).
- Teach, do not just list: short explanations next to every widget, a "try this" prompt, and the expected result.
- Honesty about the placeholder: the skeleton **learns nothing**; "fit estimate" is never a calibrated probability.

**Suggested structure and widgets** (adapt freely; the numbers for each widget are in the appendix JSON):
1. *The big picture*: the architecture diagram and the board cycle (sections 2 and 3) as an animated stepper; LLM-vs-code split as a two-column toggle.
2. *Event log and replay*: a scrubber over the sample events (appendix D) showing `state = replay(seed, events)`, Undo skipping an event and its effects.
3. *One board, step by step*: a stepper (interests → prompt → 8 candidates → funnel → learner → 5 cards) using the sample board; show what the funnel removes and why.
4. *Schema explorer*: collapsible Bubble / Trip / Candidate / Card / Event schemas (section 4) with the real sample JSON next to each.
5. *The Learner contract*: the 3 methods, `History` / `Feedback` / `BubbleDelta`, and the toy learner; "where does my code run?" diagram.
6. *Bandit playground* (the most valuable widget): sliders for θ, v, η, ν, λ, k (1 or 2 bubbles), y; live p = σ(mean θ), u, probe score p + ν·u, the update and the promote/avoid decision; a button that replays the five test-vector scenarios (appendix B) and shows green ticks when the numbers match.
7. *Probe strategies*: UCB vs uncertainty sampling vs Thompson on the three-bubble worked example (appendix B); let the user change ν, s and the random draws.
8. *`select_exploit_probe` animation*: exploit pool / probe pool, 3 + 2 cards, honest roles, short-pool fill.
9. *Few-shot and chain-of-thought*: a prompt builder (K, recent vs similar) and a self-consistency calculator (mean and std of three scores).
10. *Fusion calculator*: linear / logit / gated / learned / Hedge with the examples.
11. *Evaluation preview*: the five personas and the loop; Brier / log loss / regret definitions with a tiny simulated example (clearly labelled as illustration).
12. *Task board*: T1 to T16 with sizes and dependencies as a graph, and the team workflow.

---

## 1. The product, the course, the status

**Product.** An AI travel companion for people who are *already in a city* (destinations: **Taipei** and **Tokyo**, DECISIONS #99; the traveller picks one on first run).
It proposes small real-world **quests** ("visit the oldest pharmacy and smell three products"), learns the traveller's taste from explicit input only (no tracking, no weather API),
and adapts. A traveller has **trips** and one set of interest **bubbles** (carried to every trip since DECISIONS #95) (short tags such as "Night Markets", "Quiet Cafés").

**The five feedback channels** that teach the AI: (1) typed text in Trip DNA → bubbles; (2) accept / decline (with a reason) on the board; (3) Field Notes questions and 👍;
(4) Replanner chips (Raining, Tired, …) → **temporary constraints only, never taste**; (5) Passport: star rating, note, "save to my preferences".

**Course context.** Human–AI Interaction & Collaboration (CSIE 5648, NTU), team of 3, deadline **2 Dec 2026**. Milestone 3 deliverables: a working local system (users can understand and influence the AI),
a 6–8 page report (motivation, final system and key flows, implementation and AI integration, evaluation with 2–3 scenarios, limitations), a source ZIP with README/.env.example, a 2–4 minute demo video of the real system.
Professor feedback: the AI must be *predictive* (estimate what the traveller will accept next), balance exploitation and exploration, stay transparent, and the team must **compare several learning methods**:
active learning, few-shot learning, chain of thought and "fusional" learning (interpreted as *fusion of learners*; to be confirmed with the professor, the alternative being federated learning).

**Status.** The **skeleton is complete**: the full app runs end to end in **mock mode** (no API key, no network). It implements **no learning method**; the only learner is `passthrough`,
a placeholder that keeps the LLM's order, gives no estimates and updates nothing. Every learning method is a plug-in built next (section 9). Tests: 406 backend (pytest) and 126 frontend (vitest) pass; the owner has click-tested the UI in a browser.
Not done (as of 16 Nov; Phase 2 has since run the real OpenRouter path, see the update at the top): the real OpenRouter path has never run (no key yet); all 7 prompts are drafts; Taipei landmark coordinates are unverified; voice input and photo upload are not built.

## 2. Architecture

```
 React + Vite + Tailwind (frontend/)            FastAPI (backend/app/)                      files (data/)
 ┌───────────────────────────────┐   HTTP/JSON  ┌────────────────────────────────────┐      ┌───────────────────────┐
 │ Quests · Passport · Trip DNA  │ ───────────► │ routes_*.py  (17 operations)       │      │ events.jsonl  (truth) │
 │ Developer Mode drawer         │ ◄─────────── │ state.py   events → reducer → state│ ───► │ user_state.json (cache)│
 │ "Why this quest?" sheets      │              │ board.py   prepare / commit a board│      │ llm_usage.jsonl       │
 └───────────────────────────────┘              │ selection.py  bubbles + 3+2 helper │      │ geo_cache.json        │
                                                │ verifier.py   rules, geocode, km   │      │ candidate_pool/<city>/│
                                                │ llm.py (+ mock_llm.py, prompts/)   │      │ cities/*.json         │
                                                │ learners/  Learner contract        │      └───────────────────────┘
                                                └────────────────────────────────────┘
```

**LLM vs code split** (a rule of the project: the LLM only does language):

| The LLM does (7 calls, all DRAFT prompts) | Deterministic Python does |
|---|---|
| writes quests (title, place, missions, field notes, motto) | picks which 5 bubbles go in the prompt, the 3+2 board, all maths, learning |
| extracts bubbles from free text, judges same/related/different + theme | hard rules (Social Battery, raining → indoor, budget, ≤ 1 km when tired) |
| classifies a free-text decline reason | geocoding (Nominatim + cache + landmark fallback) and Haversine distances |
| answers Field Notes questions, writes the archetype, suggests new bubbles | `Because:` / `Testing:` text, icons, stamp design, themes' colours, the event log, Undo |

Every LLM call uses a strict JSON schema, Pydantic validation, one retry on a fallback model, then a safe fallback; tokens, cost and prompt version are logged to `data/llm_usage.jsonl`.
`LLM_MOCK=1` (default) answers deterministically from fixtures (`backend/tests/fixtures/mock_quests_taipei.json`: 54 hand-written missions, `..._tokyo.json`: 68; DECISIONS #100) so the whole app works offline.

**Code map.** `backend/app/`: `config` (constants, settings), `models` (all schemas), `state` (reducer, replay, Undo, Store), `signals` (feedback → y), `controls` (Keep/Restore/Drop/copy),
`selection` (prompt bubbles, 3+2 helper), `board` (prepare/commit, wildcard), `flows` (feedback flow), `verifier`, `llm` / `llm_schemas` / `mock_llm` / `prompts/*.txt`,
`bubbles` (the single entry point for creating bubbles), `similarity` (lexical fallback), `suggest` (background suggester), `pregen` (next board in the background), `badges` (icons, themes),
`explain` (plain-language labels), `routes_core|board|flows|dev`. `backend/learners/`: `base` (the contract), `passthrough`, `__init__` (registry).
`frontend/src/`: `pages/` (3 tabs), `components/{quests,passport,dna,dev,layout,ui}`, `lib/` (api, queries, explain, icons). `eval/` is an empty stub with a README.

## 3. One board cycle, step by step

1. **Interests → prompt bubbles** (`selection.select_prompt_bubbles`): *favourites* = the top 3 **active** bubbles of the current trip by θ (ties: higher v, then a rotation by board counter so repeated boards differ while nothing learns, then name);
   *probes* = from the remaining non-avoided bubbles (active or suggested), the top 2 by 1/√v (the most uncertain; ties: higher θ, rotation, name); avoided bubbles go into `<avoid_themes>`.
2. **`quest_batch` LLM call** (temperature 0.7): asks for **8 quests = 5 exploit** (use 1–2 favourites) **+ 3 probe** (use exactly 1 probe bubble each). The first probe may carry a **`wildcard_tag`**: a brand-new interest (a new *suggested* bubble if its card reaches the board).
   The prompt also carries the social battery, active constraints as hints, places to avoid, and which note style (LORE/HINT/SURVIVAL) the traveller found helpful.
3. **Verification funnel** (`verifier.verify`), all in code: (a) *business rules*: 1–2 known bubble ids, exploit uses favourites only, probe uses exactly 1 probe bubble, place not already seen and not duplicated; (b) *hard filters*: `social_level ≤ social_battery`, raining → indoor, budget-only → cost free/budget;
   (c) *geocoding* of survivors (Nominatim with the city viewbox, bounded, ≤ 1 request/s, cached; the result's name must match the query: Latin names word by word (#109), names only in Chinese by sound via pinyin, otherwise only a curated landmark places it (#111); in mock mode the city's landmark list; unresolved → simpler spellings of the name, then its neighbourhood as an *approximate location* (`place_approx`), dropped only when that fails too, #132); (d) *distance*: Haversine from the manual "I'm near…" anchor; tired / too far → keep ≤ 1.0 km; no anchor → skipped ("Set where you are").
   Every row is kept in an **audit** (kept / dropped, stage, reason). If fewer than 5 survive, one retry call runs (excluding the places already proposed); the board then shows what survived.
4. **`learner.score(cands, hist)`** → `{quest_id: p}` (`{}` allowed: `passthrough`). 5. **`learner.select(cands, scores, hist)`** → up to 5 `Card`s via the shared helper `select_exploit_probe` (section 8).
6. The board is committed as one **`BOARD_SHOWN`** event (cards, the verified candidates, scores, audit, cost, latency); a copy of the verified candidates is saved to `data/candidate_pool/<city>/<n>.json` (the evaluation hook).
7. The traveller **accepts / declines (with a reason) / abandons / completes+rates**; each is a `FEEDBACK` event with the signal `y` (section 5.2) and `shown_with` (the quest ids on the board), then `learner.update(fb, hist)` runs. A learner may change bubbles only through `hist.apply_bubble_deltas`, which writes `LEARNER_UPDATE` events.
8. After an answer, the **next board is prepared in the background** (`pregen`) and served instantly on Refresh if nothing it depends on changed (a fingerprint of trip settings, constraints, bubbles, seen places, visible cards, helpful counts).
9. Every few answers the background **suggester** (`bubble_suggest`) may add up to 2 *suggested* bubbles. 10. **Undo** removes the last answer and what it caused; state is rebuilt by replay.

## 4. Common schemas (all Pydantic v2 in `backend/app/models.py`)

**`Bubble`**: an interest tag (per trip)

| field | type | default |
|---|---|---|
| id | `str` | required |
| name | `str` | required |
| theta | `float` | `0.0` |
| v | `float` | `1.0` |
| d | `int` | `0` |
| status | `one of ['active', 'suggested', 'avoided']` | required |
| origin | `one of ['user_explicit', 'ai_inferred', 'wildcard_probe']` | required |
| created_at | `str` | `''` |
| theme | `str` | `''` |
| aliases | `list[str]` | `[]` |
| related_to | `list[str]` | `[]` |
| because | `str` | `''` |

**`Anchor`**: the manual 'I'm near…' point

| field | type | default |
|---|---|---|
| lat | `float` | required |
| lng | `float` | required |
| label | `str` | required |

**`Constraint`**: a situational filter or hint

| field | type | default |
|---|---|---|
| text | `str` | required |
| kind | `one of ['raining', 'tired', 'too_far', 'budget_only', 'soft']` | `'soft'` |

**`ConstraintEntry`**: a remembered constraint (profile)

| field | type | default |
|---|---|---|
| text | `str` | required |
| kind | `one of ['raining', 'tired', 'too_far', 'budget_only', 'soft']` | `'soft'` |
| uses | `int` | `1` |
| last_used | `str` | `''` |

**`FieldNote`**: one LORE / HINT / SURVIVAL note

| field | type | default |
|---|---|---|
| type | `one of ['LORE', 'HINT', 'SURVIVAL']` | required |
| title | `str` | required |
| text | `str` | required |

**`Trip`**: a loadout: owns bubbles, settings, missions

| field | type | default |
|---|---|---|
| trip_id | `str` | required |
| name | `str` | `''` |
| city | `str` | required |
| created_at | `str` | `''` |
| bubbles | `dict[str, Bubble]` | `{}` |
| dropped | `list[str]` | `[]` |
| archetype | `Archetype \| None` | `None` |
| archetype_needs_refresh | `bool` | `False` |
| top3_ids | `list[str]` | `[]` |
| anchor | `Anchor \| None` | `None` |
| session_constraints | `list[Constraint]` | `[]` |
| social_battery | `one of [1, 2, 3]` | `2` |
| adaptability | `one of ['rigid', 'balanced', 'flexible']` | `'balanced'` |
| learner | `str` | `'passthrough'` |
| seen_places | `list[str]` | `[]` |
| active_missions | `list[str]` | `[]` |

**`Candidate`**: a verified LLM-written quest

| field | type | default |
|---|---|---|
| quest_id | `str` | required |
| title | `str` | required |
| place_query | `str` | required |
| neighborhood | `str` | `''` |
| bubble_ids | `list[str]` | required |
| llm_role | `one of ['exploit', 'probe']` | required |
| summary | `str` | `''` |
| main_mission | `str` | required |
| subquests | `list[str]` | `[]` |
| indoor | `bool` | `False` |
| social_level | `one of [1, 2, 3]` | `2` |
| cost_tier | `one of ['free', 'budget', 'mid', 'high']` | `'budget'` |
| badge_motto | `str` | `''` |
| field_notes | `list[FieldNote]` | `[]` |
| lat | `float \| None` | `None` |
| lng | `float \| None` | `None` |
| distance_km | `float \| None` | `None` |
| osm_name | `str \| None` | `None` |

**`Card`**: a candidate on the board

| field | type | default |
|---|---|---|
| candidate | `Candidate` | required |
| role | `one of ['exploit', 'probe']` | required |
| p | `float \| None` | `None` |
| u | `float \| None` | `None` |
| why | `str` | required |

**`Stamp`**: a Passport entry

| field | type | default |
|---|---|---|
| quest_id | `str` | required |
| title | `str` | required |
| city | `str` | required |
| stars | `int \| None` | `None` |
| note | `str` | `''` |
| pinned | `bool` | `False` |
| badge_motto | `str` | `''` |
| primary_bubble_id | `str \| None` | `None` |
| neighborhood | `str` | `''` |
| osm_name | `str \| None` | `None` |
| completed_at | `str` | `''` |

**`Archetype`**: AI-written traveller title + bio

| field | type | default |
|---|---|---|
| title | `str` | required |
| bio | `str` | required |

**`Profile`**: person-level data

| field | type | default |
|---|---|---|
| display_name | `str` | `'Alice M.'` |
| helpful_counts | `dict[str, int]` | `{'LORE': 0, 'HINT': 0, 'SURVIVAL': 0}` |
| stamps | `list[Stamp]` | `[]` |
| constraint_library | `list[ConstraintEntry]` | `[]` |

**`ReasonPart`**: a classified part of a free-text decline reason

| field | type | default |
|---|---|---|
| kind | `one of ['SITUATIONAL', 'TASTE_DISLIKE']` | required |
| text | `str` | required |
| constraint | `one of ['raining', 'tired', 'too_far', 'budget_only', 'soft']]` | `None` |
| avoid_theme | `str \| None` | `None` |

**`BubbleDelta`**: a learner's change to one bubble

| field | type | default |
|---|---|---|
| bubble_id | `str` | required |
| dtheta | `float` | `0.0` |
| dv | `float` | `0.0` |
| dd | `int` | `0` |
| reset_d | `bool` | `False` |
| status | `one of ['active', 'suggested', 'avoided']]` | `None` |

**Trip owns its interests.** `Trip.bubbles` (θ, v, d, status live there), `Trip.archetype`, `Trip.dropped` (slugs dropped from this trip: never re-suggested here, typing re-adds), `Trip.seen_places` (normalised place strings: the quest's query plus every name of its venue, `Candidate.venue_keys`, DECISIONS #109), `Trip.active_missions` (quest ids).
`Profile` only holds what is about the person: display name, stamps (Passport), helpful-note counts, the frequent-constraints library. A new trip is **blank** by default or loads another trip's bubbles (status, θ, origin, theme kept; v = 1 and d = 0 reset).

**Bubble semantics.** `status`: `active` (a real interest), `suggested` (an idea; θ = 0 until you Keep it, which sets θ ≥ 0.4), `avoided` (never write quests about it; Restore → active with θ = 0.2).
`origin`: `user_explicit` (typed), `ai_inferred` (suggester, notes, questions), `wildcard_probe` (new idea tested on a board). `theta ∈ [−2, 2]` is the preference weight; `v` the precision (evidence), uncertainty = 1/√v; `d` counts consecutive "not interested" declines on one-bubble quests (learner-owned).
`theme` (one of 8 fixed ids) is cosmetic, `aliases` are merged synonyms, `related_to`/`because` explain a suggestion ("Because you like Night Markets").

### 4.1 The 18 event types (one JSON line each in `data/events.jsonl`)

Every event also has `id` (`e000001`…), `t` (ISO time) and `caused_by` (the id of the event that triggered it, or null).

| type | meaning | payload fields |
|---|---|---|
| `ARCHETYPE_UPDATED` | the archetype was refreshed (only on its button) | `archetype` |
| `BOARD_SHOWN` | a board was generated: cards, verified candidates, scores, audit, cost | `learner`, `cards`, `candidates`, `scores`, `sent_bubble_ids`, `audit`, `cost_usd`, `latency_s`, `prompt_version`, `note` |
| `BUBBLE_EXTRACTED` | a bubble created, re-typed or given an alias (`source`: trip_dna, passport_note, field_notes, bubble_suggest, wildcard) | `source`, `bubble`, `merge_id`, `alias`, `alias_of` |
| `BUBBLE_STATUS_CHANGE` | Keep / Restore / Drop (mute/unmute are legacy, ignored) | `bubble_id`, `action`, `snapshot` |
| `CONSTRAINT_ADDED` | a session constraint added (often `caused_by` a decline) | `constraint` |
| `CONSTRAINT_REMOVED` | a constraint toggled off | `text` |
| `FEEDBACK` | a user answer on a quest (the learning signal `y` lives here) | `quest_id`, `bubble_ids`, `kind`, `y`, `reason`, `custom_text`, `stars`, `learner`, `shown_with` |
| `FIELD_NOTE_ANSWERED` | the guide answered a question | `quest_id`, `question`, `note` |
| `HELPFUL_CLICK` | a 👍 on a field note | `category`, `quest_id` |
| `LEARNER_UPDATE` | a learner's per-bubble changes (written only through `hist.apply_bubble_deltas`) | `learner`, `deltas` |
| `MISSION_ABANDONED` | an active mission was abandoned | `quest_id` |
| `MISSION_ACCEPTED` | a quest became an active mission (not undone by Undo) | `quest_id` |
| `MISSION_COMPLETED` | a mission finished: the stamp | `quest_id`, `stamp` |
| `SETTING_CHANGE` | battery, adaptability, anchor, learner, city or name | `setting`, `value` |
| `STAMP_PIN_CHANGE` | pin / unpin to the Showcase | `quest_id`, `pinned` |
| `TRIP_CREATED` | a trip was created (blank or with copied bubbles); the board is cleared | `trip` |
| `TRIP_SWITCHED` | another trip became current; the board is cleared | `trip_id` |
| `UNDO` | append-only undo of `target_id` | `target_id` |

**State is `replay(seed_state, events)`.** `Store.emit` appends to the file and applies the pure reducer `apply_event` to the live state; `user_state.json` is only a cache.
**Undo is append-only**: an `UNDO {target_id}` event makes replay skip the target (the latest `FEEDBACK` or bubble drop) and every event whose `caused_by` chain leads to it (constraints, battery change, `LEARNER_UPDATE`s caused by that feedback).
Accepted missions, completed stamps and abandoned missions are separate events and are **not** undone. A test proves `replay(initial, events) == live state` for every flow.

### 4.2 Real sample JSON (from a mock run)

A board **card** (`Card`), with `p = null` because the placeholder learner gives no estimate:

```json
{
  "candidate": {
    "quest_id": "q_ad4d175007",
    "title": "Treasures of the Palace",
    "place_query": "National Palace Museum",
    "neighborhood": "Shilin",
    "bubble_ids": ["b_museum_days"],
    "llm_role": "exploit",
    "summary": "You like Museum Days.",
    "main_mission": "Pick three objects in the National Palace Museum and learn one fact about each.",
    "subquests": ["Choose three objects that catch your eye", "Read the label for each", "Tell a stranger about your favourite"],
    "indoor": true,
    "social_level": 2,
    "cost_tier": "mid",
    "badge_motto": "Small objects, vast stories",
    "field_notes": [
      {
        "type": "LORE",
        "title": "A collection with a long journey",
        "text": "The museum holds imperial treasures that travelled a long way to Taipei."
      },
      {
        "type": "HINT",
        "title": "Go early",
        "text": "Mornings are quieter before the tour groups arrive."
      },
      {
        "type": "SURVIVAL",
        "title": "No flash",
        "text": "Photography rules vary by gallery; flash is almost never allowed."
      }
    ],
    "lat": 25.1024,
    "lng": 121.5485,
    "distance_km": 7.79,
    "osm_name": "National Palace Museum"
  },
  "role": "exploit",
  "p": null,
  "u": null,
  "why": "Because: Museum Days"
}
```

A **bubble** that absorbed a synonym (`aliases`) and a **trip** (bubbles omitted):

```json
{
  "id": "b_night_markets",
  "name": "Night Markets",
  "theta": 0.8,
  "v": 1.0,
  "d": 0,
  "status": "active",
  "origin": "user_explicit",
  "created_at": "",
  "theme": "nightlife",
  "aliases": ["Evening Street Markets"],
  "related_to": [],
  "because": ""
}
```

```json
{
  "trip_id": "trip_1",
  "name": "Taipei",
  "city": "taipei",
  "created_at": "",
  "dropped": [],
  "archetype": null,
  "archetype_needs_refresh": true,
  "top3_ids": ["b_board_games", "b_hiking_trails", "…"],
  "anchor": {
    "lat": 25.0339,
    "lng": 121.5645,
    "label": "Taipei 101"
  },
  "session_constraints": [
    {"text": "Too far", "kind": "too_far"}
  ],
  "social_battery": 2,
  "adaptability": "balanced",
  "learner": "passthrough",
  "seen_places": ["maokong gondola terminal", "national palace museum"],
  "active_missions": ["q_ad4d175007"]
}
```

Sample event lines (a real run: board shown, decline with the constraint it caused, accept, typed text, drop, undo) are in **Appendix D**.

`StateView` (what `GET /state` returns) has the keys: `active_missions`, `board`, `board_hint`, `board_meta`, `bubble_styles`, `can_undo`, `cities`, `city_center`, `event_count`, `extra_notes`, `geo_mock`, `landmarks`, `last_feedback_id`, `learners`, `llm_mock`, `profile`, `themes`, `trip`, `trips`. `board_meta` has the keys: `audit`, `board_id`, `cost_usd`, `latency_s`, `learner`, `note`, `prompt_version`, `scores`, `sent_bubble_ids`.

## 5. How the main features work

### 5.1 Bubbles: creation, similarity, themes, drop
All creation goes through `bubbles.register_bubbles(store, proposals, source)`: Trip DNA text, Passport note, Field Notes question, the background suggester and wildcards.
For each new tag one batched LLM call, **`bubble_relate`**, returns `same | related | different` (+ `same_as`, `related_to ≤ 2`, `theme`, `reason`); a deterministic lexical fallback (`similarity.relate`, used in mock mode and on LLM failure) never calls different things *same*.
- **same** (a synonym of an existing bubble): nothing is created; the original keeps its name and remembers the other as an alias; if the user typed it, it counts as re-typing the original (θ ← max(θ, 0.8); avoided → active, d = 0); from the AI it is skipped.
- **related**: a *suggested* bubble linked to the bubbles that make it likely ("Because you like …").  **different**: created normally (typed → active, θ = 0.8; AI → suggested, θ = 0).
- An "avoid X" typed by the user becomes `avoided` (θ = −1.0, `user_explicit`) and is compared only with already-avoided bubbles.
- **Drop** (×) removes a bubble from this trip only: no negative meaning, not a signal, Undo restores it. There is **no cap** on suggested bubbles and nothing is deleted automatically.
- Themes (cosmetic): food, culture, nature, nightlife, shopping, wellness, city, other. The LLM picks one; a keyword lookup in code is the fallback and also re-themes bubbles stored without one.
- Embeddings are **not** used (decision: short tags embed poorly, thresholds need data). `similarity.relate` is the seam for a later pre-filter (task T16); `backend/tests/fixtures/bubble_pairs.json` holds 41 labelled pairs (same / related / different) as a benchmark.

### 5.2 Feedback → signal `y` (no learning in the skeleton; this is what a learner receives)

| Action | `FEEDBACK.kind` | `y` | Side effects |
|---|---|---|---|
| Accept a quest | `accept` | 1.0 | mission becomes active (`MISSION_ACCEPTED`) |
| Decline "not interested" | `decline` | 0.0 | place marked seen |
| Decline "too far" / "too expensive" / "raining" / "tired" | `decline` | null | adds a session constraint (`too_far`, `budget_only`, `raining`, `tired`) |
| Decline "too social for today" | `decline` | null | social battery −1 (a `SETTING_CHANGE` caused by the feedback) |
| Decline with free text | `decline` | 0.0 if the LLM says TASTE_DISLIKE, null if SITUATIONAL | taste → soft constraint "Avoid X"; situational → constraint (hard filter if it maps to a known kind, else a hint) |
| Abandon an active mission (optional reason) | `abandon` | same rules as decline; no reason → null | `MISSION_ABANDONED` |
| Complete with stars | `rate` | (stars − 1) / 4 | stamp created (`MISSION_COMPLETED`), note mined for suggested bubbles |
| "Save to my preferences" | `save` | 1.0 (the same single event as the rating) | |
| Complete with neither stars nor save | none | – | stamp only, no `FEEDBACK` |

Constraints are open-ended free text: known kinds (raining, tired, too_far, budget_only) are **hard filters in code**; anything else is a soft hint passed to the LLM. Used constraints are remembered as "Frequent constraints". Constraints never change taste.

### 5.3 Explicit user controls (deterministic, not learning)
Keep (suggested → active, θ ≥ 0.4) · Restore (avoided → active, θ = 0.2, d = 0) · Drop (this trip only) · typed bubble (θ = 0.8) · re-typed existing bubble (θ ← max(θ, 0.8)) · archetype refresh only on its own button (a drift flag tells you when the top-3 active set changed).

### 5.4 Other features, briefly
Field Notes (LORE / HINT / SURVIVAL notes per quest, 👍 counts, "Ask your guide" → `field_note_answer`, an extracted interest becomes a suggestion) · Passport (code-drawn wax-seal stamps from the primary bubble's icon and colour + the LLM's motto, journal, pin to showcase) ·
Developer Mode (five tabs in plain language with a Simple/Technical switch: is the AI learning?, the board pipeline, interests with Liking bars and Confidence meters, why candidates were dropped, an activity timeline, system status) ·
"Why this quest?" and interest info sheets (user-facing explanations) · learner switch (Developer Mode → Overview, first) · adaptability (rigid / balanced / flexible) as a Trip DNA slider "How quickly should the app adapt to you?" (decision #102) · Reset to seed · mock-mode badge.

## 6. The seven LLM calls (all DRAFT prompts in `backend/app/prompts/<call>.v1.txt`; changing a prompt = a new version file)

| call | temperature | purpose | prompt inputs | output fields |
|---|---|---|---|---|
| `quest_batch` | 0.7 | writes 8 candidate quests (5 exploit, 3 probe, ≤ 1 wildcard) | `city, favourites, probes, avoid_themes, helpful_counts, social_battery, constraints, do_not_reuse, wildcard_instruction` | `quests` |
| `bubble_extract` | 0.0 | turns free text (Trip DNA, Passport note) into bubbles; flags 'avoid' | `source, existing, message` | `bubbles` |
| `decline_reason` | 0.0 | classifies a free-text decline/abandon reason: SITUATIONAL vs TASTE_DISLIKE | `quest_title, quest_place, quest_bubbles, text` | `parts` |
| `field_note_answer` | 0.7 | answers a Field Notes question; picks LORE/HINT/SURVIVAL; may extract a new interest | `quest_title, quest_place, quest_city, quest_mission, helpful_counts, question` | `category`, `title`, `answer`, `extracted_bubble` |
| `archetype` | 0.7 | writes the traveller archetype (title ≤ 4 words + 2-sentence bio); only on its button | `top_bubbles, stamps` | `title`, `bio` |
| `bubble_suggest` | 0.7 | background: suggests up to 2 new bubbles from recent activity | `city, existing, activity` | `bubbles` |
| `bubble_relate` | 0.0 | judges each new tag against existing bubbles (same / related / different) and picks its theme | `city, themes, existing, new_tags` | `items` |

`quest_batch` output item (`RawQuest`): `title, place_query, neighborhood, used_bubble_ids, role (exploit|probe), why_this_fits, indoor, social_level (1|2|3), cost_tier (free|budget|mid|high), badge_motto, main_mission, subquests[3], field_notes[3 × {type, title, text}], wildcard_tag|null`.
Mock mode: `quest_batch` maps the bubbles in the prompt to a hand-written bank of Taipei (54) / Tokyo (68) missions (hook, angle, lore, notes, phrases in the city's language) with a seeded RNG (it respects hints such as indoor-when-raining, but the verifier still enforces them); the other calls use small rule-based generators.

## 7. API (FastAPI; Swagger at `/docs`; TypeScript types are generated from the OpenAPI schema with `npm run gen:api`)

| method | path | what it does |
|---|---|---|
| POST | `/archetype` | refresh the archetype (button only) |
| GET | `/board` | the current board; `refresh=true` makes a new one (or serves the pre-generated one) |
| POST | `/bubbles/{bubble_id}/{action}` | `keep` \| `restore` \| `drop` an interest |
| POST | `/dev/reset` | archive the event log and return to the seed state |
| GET | `/dev/telemetry` | Developer Mode data (bubbles, pipeline, readable events, spend, prompts) |
| POST | `/dna/text` | free text → bubbles (`added`, `merged`, `avoided`) |
| POST | `/feedback` | accept or decline (with `reason` / `custom_text`) |
| POST | `/field-notes/ask` | ask the guide about a quest |
| POST | `/field-notes/helpful` | count a 👍 by category |
| GET | `/health` | liveness and mock flags |
| POST | `/missions/{quest_id}/abandon` | optional reason; can teach the learner |
| POST | `/missions/{quest_id}/complete` | stars, note, save_pref, pin → stamp |
| POST | `/settings` | battery, adaptability, anchor (null clears), learner, city, display_name, add/remove a constraint |
| POST | `/stamps/{quest_id}/{action}` | `pin` \| `unpin` |
| GET | `/state` | the whole app state (`StateView`) |
| POST | `/trips` | create a trip (blank, or `copy_from_trip_id`) or switch (`trip_id`) |
| POST | `/undo` | undo the last answer or bubble drop |

Notes: `GET /board` returns the cached board unless `refresh=true` (the first call generates one; a blank trip returns an empty board plus a hint, no LLM call); `?learner=` overrides the trip's learner for that board only.
`POST /bubbles/{id}/{keep|restore|drop}`, `POST /stamps/{id}/{pin|unpin}`, `POST /feedback` accepts only `accept` and `decline` (abandon and rating have their own endpoints).

## 8. The Learner contract: where the team's code plugs in

A learner is **one file in `backend/learners/` plus one registry line** in `backend/learners/__init__.py` (`LEARNERS = {"passthrough": Passthrough, "<name>": <Class>}`).
The signatures below are a **team contract**: do not change them without recording it in `docs/DECISIONS.md`.

```python
"""THE LEARNER INTERFACE: a team contract (SKELETON_SPEC §11). Do not change these signatures without asking
and recording it in docs/DECISIONS.md.

A learner reads the bubble state and past feedback through `History`, scores candidates, picks the 5 cards
and updates itself on feedback. Learners that change bubble state do it ONLY through
`hist.apply_bubble_deltas(...)`, which writes a LEARNER_UPDATE event (so Undo and replay work for every learner).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol

import numpy as np

from app.models import Bubble, BubbleDelta, Candidate, Card, Trip


@dataclass
class Feedback:
    """One user action on a quest. y is the signal in [0, 1], or None when there is nothing to learn."""

    quest_id: str
    bubble_ids: list[str]
    kind: str  # accept | decline | rate | save | abandon
    y: float | None
    shown_with: list[str] = field(default_factory=list)  # quest ids on the board when answered


@dataclass
class BoardContext:
    """What the shared board helper needs to build honest roles and the Because/Testing text."""

    favourite_ids: set[str]
    probe_ids: set[str]
    names: dict[str, str]  # bubble id -> name


@dataclass
class History:
    """the CURRENT TRIP's bubbles (each trip owns its set, DECISIONS #56) + trip + past (candidate, feedback) pairs from the
    event log (+ rng and board context)."""

    bubbles: dict[str, Bubble]
    trip: Trip
    past: list[tuple[Candidate, Feedback]] = field(default_factory=list)
    rng: np.random.Generator = field(default_factory=lambda: np.random.default_rng(0))
    favourite_ids: set[str] = field(default_factory=set)
    probe_ids: set[str] = field(default_factory=set)
    # live app: writes a LEARNER_UPDATE event (the reducer then changes the bubbles). None in offline use/eval.
    sink: Callable[[str, list[BubbleDelta]], None] | None = None

    def board_context(self) -> BoardContext:
        return BoardContext(set(self.favourite_ids), set(self.probe_ids), {b.id: b.name for b in self.bubbles.values()})

    def apply_bubble_deltas(self, learner: str, deltas: list[BubbleDelta]) -> None:
        if self.sink is not None:  # live: the event log is the source of truth, the reducer applies it
            self.sink(learner, deltas)
            return
        for d in deltas:  # offline (eval harness, unit tests): apply in memory, same arithmetic as the reducer
            b = self.bubbles.get(d.bubble_id)
            if b is None:
                continue
            b.theta = max(-2.0, min(2.0, b.theta + d.dtheta))
            b.v += d.dv
            b.d = 0 if d.reset_d else max(0, b.d + d.dd)
            if d.status:
                b.status = d.status


class Learner(Protocol):
    name: str

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]: ...  # quest_id -> p ({} allowed)

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]: ...  # 5 cards

    def update(self, fb: Feedback, hist: History) -> None: ...
```

The placeholder, in full:

```python
"""PLACEHOLDER learner for the skeleton: NO learning, NO estimates (SKELETON_SPEC §7).

score -> {} (cards show p = None), select -> shared helper in the LLM's own order, update -> no-op.
This is not a baseline to compare against; baselines are plug-ins built later (docs/LEARNING_METHODS.md).
"""
from __future__ import annotations

from app.models import Candidate, Card
from app.selection import select_exploit_probe

from .base import Feedback, History


class Passthrough:
    """Placeholder learner: it does NOT learn and gives NO fit estimates; it keeps the LLM's own order of quests.

    Interests only change when the traveller Keeps, Restores, types or drops them. Real learning methods are plug-ins
    (see docs/LEARNING_METHODS.md).
    """

    name = "passthrough"

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        return {}

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        return select_exploit_probe(cands, None, None, hist.rng, hist.board_context())

    def update(self, fb: Feedback, hist: History) -> None:
        return None
```

The shared board helper every learner should reuse (3 exploit + 2 probe, honest roles, `Because:` / `Testing:` text built in code; `probe_fn(remaining, rng, n)` optionally orders the probe pool):

```python
def select_exploit_probe(
    cands: list[Candidate],
    scores: dict[str, float] | None,
    probe_fn: Callable[[list[Candidate], np.random.Generator, int], list[Candidate]] | None,
    rng: np.random.Generator,
    ctx,  # learners.base.BoardContext
) -> list[Card]:
    """Shared board helper: 3 exploit + 2 probe cards (roles stay honest when a pool is short).

    exploit pool = candidates whose bubbles are all favourites; probe pool = candidates using exactly 1 probe
    bubble. scores=None (passthrough) keeps the LLM order. probe_fn(remaining, rng, n) may reorder the probe pool.
    """
    fav, probe = ctx.favourite_ids, ctx.probe_ids
    exploit_pool = [c for c in cands if c.bubble_ids and all(b in fav for b in c.bubble_ids)]
    probe_pool = [c for c in cands if len(c.bubble_ids) == 1 and c.bubble_ids[0] in probe]

    if scores:
        exploit_pool = sorted(exploit_pool, key=lambda c: -scores.get(c.quest_id, 0.0))  # stable: LLM order on ties
    exploit = exploit_pool[: config.BOARD_EXPLOIT]

    ordered = probe_fn(list(probe_pool), rng, config.BOARD_PROBE) if probe_fn else list(probe_pool)
    probes: list[Candidate] = []
    for c in ordered:  # prefer 2 different bubbles
        if len(probes) < config.BOARD_PROBE and (not probes or c.bubble_ids[0] != probes[0].bubble_ids[0]):
            probes.append(c)
    for c in ordered:
        if len(probes) < config.BOARD_PROBE and c not in probes:
            probes.append(c)

    chosen = exploit + probes
    if len(chosen) < config.BOARD_SIZE:  # a pool is short: fill from what is left (role labels stay honest)
        left = [c for c in cands if c not in chosen and c.bubble_ids and all(b in fav | probe for b in c.bubble_ids)]
        chosen += left[: config.BOARD_SIZE - len(chosen)]
    return [_card(c, ctx, scores) for c in chosen[: config.BOARD_SIZE]]
```

A complete toy learner used by the test suite to prove that a new learner needs nothing else (scores reach the cards; `update` receives the feedback; its deltas are logged, replayed and undone):

```python
class Demo:
    """A toy learner: prefers quests whose title is alphabetically late, nudges theta by +0.1 on accept."""

    name = "demo"
    updates: list[Feedback] = []

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        order = sorted(c.title for c in cands)
        return {c.quest_id: (order.index(c.title) + 1) / (len(cands) + 1) for c in cands}

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        return select_exploit_probe(cands, scores, None, hist.rng, hist.board_context())

    def update(self, fb: Feedback, hist: History) -> None:
        Demo.updates.append(fb)
        if fb.y is not None:
            hist.apply_bubble_deltas(self.name, [BubbleDelta(bubble_id=b, dtheta=0.1 * (2 * fb.y - 1), dv=1.0) for b in fb.bubble_ids])
```

What a plug-in gets for free: the `Fit estimate NN%` on cards (labelled an estimate, not a probability; `p = null` shows "No estimate (no learning method selected)"); the learner switch in Developer Mode and `?learner=`;
`LEARNER_UPDATE` events with Undo, replay and a deltas view; the first paragraph of the class docstring shown under "Is the AI learning?"; "Why this quest?" naming the learner; reproducible boards (`hist.rng` is seeded from the run's seed and the board counter, so use it, never global randomness).
**Learner state is per traveller** (DECISIONS #95): `History.bubbles` is the current trip's set, which is carried to every trip the traveller creates or switches to, so learning follows them.

**Gotchas for learner authors (verified in the code):**
1. **A new learner object is created for every board and every feedback** (`make_learner(name)` calls `LEARNERS[name]()` each time). Nothing kept in `self` survives. Persistent state can only live in the **bubbles** (θ, v, d, status, changed through `BubbleDelta`s) or be **recomputed from `hist.past`** (the Undo-aware list of `(candidate, feedback)` pairs). There is no per-learner state store yet.
   Methods that need extra parameters (Platt `a, b`; the random baseline's running share ā; the fusion weight `w`; a few-shot example list) should derive them from `hist.past` on every call (deterministic and Undo-safe); a cache on disk keyed by a prompt hash is fine for LLM calls. If that is not enough, extend the contract and record it in `docs/DECISIONS.md`.
2. `hist.past` **already contains the feedback being processed** when `update` runs (it is built after the `FEEDBACK` event is written). A learner that recomputes from `hist.past` must not count that feedback twice; an incremental one (the bandit) just uses `fb`.
3. `update` is called for **every** feedback (accept, decline, abandon, rate, save), including those with `fb.y is None` (situational reasons): return without changing anything in that case.
4. Never write events yourself: `hist.apply_bubble_deltas` stamps your `LEARNER_UPDATE` with `caused_by` = the feedback, which is what lets Undo remove it. Anything you keep outside the event log (memory, files) is **not** undone.
5. `select` returns at most 5 `Card`s (exploit first, then probe); build them with `select_exploit_probe` so roles and `Because:` / `Testing:` stay honest. `score` may return `{}` (no estimates).
6. `score` and `select` run when a board is generated, possibly **in the background before the traveller answers** (pre-generation); a prepared board is thrown away if anything it depends on changed, and is never served to a different learner.
7. Use `hist.rng` for all randomness (seeded from the run's seed and the board counter); the evaluation harness builds `History(..., sink=None)` directly and applies deltas in memory.

Recipe for any learner: (1) `backend/learners/<name>.py` with `name`, `score`, `select`, `update`; (2) reuse `select_exploit_probe`; (3) register it; (4) three tests (scores in [0, 1]; ≤ 5 cards with valid roles; `update` touches only what it should, using `History(...)` with `sink=None` for offline arithmetic);
(5) try it in Developer Mode → System → Learner; (6) add a README row and mark the task in `docs/LEARNING_METHODS.md`. Constants shared by all methods live in `backend/app/config.py` (appendix A).

## 9. The algorithms to implement (the heart of the next phase)

All methods run on the same board (3 exploit + 2 probe cards from 8 verified candidates) and the same feedback signals (section 5.2). A **candidate** uses `k ∈ {1, 2}` bubbles `S_m` from the trip's set (θ_i, v_i). σ is the logistic function.
Adaptability maps to parameters: `ETA = rigid .25 / balanced .35 / flexible .50`, `NU = .25 / .45 / .70`, `LAMBDA = .02`, `THETA_CLIP = ±2`, `PROMOTE_AT = .15`, avoid rule `θ < −0.5 or (d ≥ 2 and θ < 0)`.

### 9.1 Plug-in A: Bandit with a UCB probe (`bandit`, task T1, the first one, owned by the skeleton owner)
**Learns from:** a weight θ and a precision v per bubble, online, from every `y` that is not null.
- **Fit** `p(m) = σ( (1/k) Σ_{i∈S_m} θ_i )`.  **Uncertainty** `u(m) = sqrt( Σ_{i∈S_m} (1/k)² / v_i )`.  **Probe score** `p(m) + ν·u(m)`.
- **score**: return `p(m)` for every candidate. **select**: `select_exploit_probe(cands, scores, probe_fn, hist.rng, hist.board_context())`; exploit cards = the highest `p` among candidates whose bubbles are all favourites, one per favourite when the pool allows (`spread_exploit`, DECISIONS #108); probe cards = the 2 highest `p + ν·u` among probe candidates (the helper prefers two different bubbles). Card `p` is the fit estimate; `u` may be filled too.
- **update** (use `p` *before* the update, only when `y` is not null), for each bubble i of the quest:
  `θ_i ← clip(θ_i + η (y − p)/k − λ θ_i / k, −2, 2)`, `v_i ← v_i + 1/k²`. Write it as `BubbleDelta(bubble_id, dtheta = new − old, dv = 1/k², dd, reset_d, status)` through `hist.apply_bubble_deltas(self.name, deltas)`; never mutate `hist.bubbles`.
- **Decline counter d**: accept → `reset_d = True` for the quest's bubbles; a "not interested" decline on a **one-bubble** quest → `dd = +1`.
- **Status rules after each update**: a `suggested` bubble with `θ ≥ 0.15` → `active` (promotion); `θ < −0.5` or (`d ≥ 2` and `θ < 0`) → `avoided`. (Express as `BubbleDelta.status`.)
- **Test vectors** (k = 1, λ = 0.02, tolerance 1e-3; recomputed by script, all match the spec):

| Scenario | Start | Events | Rigid η .25 | Balanced η .35 | Flexible η .50 |
|---|---|---|---|---|---|
| Probe accepted | θ 0, suggested | accept | 0.1250 (not promoted) | 0.1750 (promoted) | 0.2500 (promoted) |
| … accepted again | from above | accept | 0.2397 | 0.3312 | 0.4639 |
| … rated 5★ | from above | y = 1 | 0.3450 | 0.4709 | 0.6477 |
| User bubble declined twice | θ 0.8, active | 2 × decline (y = 0) | 0.6115 → 0.4372 (active) | 0.5425 → 0.3103 (active) | 0.4390 → 0.1262 (active) |
| Neutral probe declined twice | θ 0, suggested | 2 × decline (y = 0) | -0.1250 → -0.2397 (avoided) | -0.1750 → -0.3312 (avoided) | -0.2500 → -0.4639 (avoided) |

- **Two-bubble example** (balanced, ν = .45): θ = (1.2, 1.0), v = (4, 3), accepted (y = 1): `{"p": 0.7503, "theta": [1.2317, 1.0337], "v": [4.25, 3.25], "u_before": 0.3819}`; σ(0.8) = 0.6900, σ(0.6) = 0.6457, σ(1.0) = 0.7311, σ(1.1) = 0.7503.
- Pitfalls: use `p` before updating; `k = 2` divides both the step and the decay by k and adds `1/k²` to v; clip after the update; `y = null` → no update at all (constraints are not taste); Undo/replay will re-run `update` through events, so keep `update` deterministic.

### 9.2 Baselines (controls for the comparison)
- **0a Random board** (`random`, T2, done: `backend/learners/baselines.py`): the usual 3 exploit + 2 probe board, each pool drawn uniformly with `hist.rng`; `p = ā`, the mean answer y of the trip's past answers (0.5 before any), the same on every card; `why = "Random pick (control) · Because: …"`; `update` is a no-op (ā is recomputed from `hist.past`) (DECISIONS #114).
- **0b Static prior** (`static`, T3, done: `backend/learners/baselines.py`): initial θ only (typed bubbles 0.8, others 0), η = 0; `p(m) = σ((1/k) Σ θ⁰_i)`; the usual 3 exploit + 2 probe board, each pool by highest `p` (greedy, no exploration bonus); θ⁰ is read from the bubble's origin (`user_explicit` = typed), never from its current θ (DECISIONS #114); `update` does nothing. Worked example: `{"typed": 0.69, "typed_plus_untyped_pair": 0.599, "others": 0.5}` (typed bubble 69.0 %, typed + untyped pair 59.9 %, everything else 50.0 %, forever).

### 9.3 B: Active-learning probe strategies (`al_*`, T4; subclass the bandit and override only `probe_fn(remaining, rng, n=2)`, returning the best remaining candidates by the strategy's score, no duplicates; exploit cards unchanged)

| Registry name | Rule |
|---|---|
| `al_none` | 4th and 5th highest `p` (pure exploitation, control) |
| `al_random` | 2 uniformly random probe candidates |
| `bandit` | UCB: `p + ν·u` |
| `al_entropy` | uncertainty sampling: `4·p·(1−p)·u` |
| `al_thompson` | `θ'_i = θ_i + s·z_i/√v_i`, `z ~ N(0,1)` one draw per board; score `σ((1/k) Σ θ'_i)`; `s = 1.0` (tune 0.5–1.5 on one persona, then freeze) |

Worked example (ν = 0.45, s = 1, draws z = +0.9, −0.4, +0.2; recomputed):

| Probe candidate | θ | v | p | u | UCB p + 0.45u | uncertainty 4p(1−p)u | Thompson |
|---|---|---|---|---|---|---|---|
| Markets | 0.0 | 1.0 | 0.500 | 1.000 | 0.950 | 1.000 | z = +0.9 → 0.711 |
| Artisans | -0.1 | 1.25 | 0.475 | 0.894 | 0.878 | 0.892 | z = -0.4 → 0.388 |
| Cafe | 0.6 | 2.0 | 0.646 | 0.707 | 0.964 | 0.647 | z = +0.2 → 0.677 |

With 2 probe slots: UCB = café + market; uncertainty = market + artisans; Thompson = market + café.

Precision note: `docs/LEARNING_METHODS.md` quotes the Artisans row as UCB .877 and Thompson .387; those were computed from rounded intermediates. The exact values are .8775 and .3875 (shown above rounded to .878 / .388). Use a tolerance of 1e-3 in tests, as the bandit vectors do.

### 9.4 C: Few-shot LLM ranker (`fewshot`, T5; needs the API key)
The LLM is the preference learner (in-context learning): it sees K past quests with outcomes and scores new candidates 0–100.
- **Example selection**: `recent` (K/2 latest accepts + K/2 latest declines) or `similar` (Jaccard on bubble sets, `J(A,B) = |A∩B| / |A∪B|`, pick the K most similar to the current candidates; example: `{"A": ["a", "b", "c"], "B": ["b", "c", "d", "e"], "J": 0.4}`); `K ∈ {0, 4, 8, 16}`, K = 0 is zero-shot. Examples come from `hist.past` (pairs of candidate and feedback; Undo-aware).
- **Prompt (XML)**: `<task>` predict acceptance, 50 = no evidence · `<interests>` typed bubbles · `<examples>` lines like `"Title" [bubbles] -> ACCEPTED, rated 5/5` or `-> DECLINED (not interested)` · `<candidates>` shuffled `q1 "Title" [bubbles]`. Schema `{"scores": [{"quest_id", "score": int 0–100}]}`, temperature 0. `p = score / 100`.
- **Optional Platt calibration**: `p' = σ(a·logit(p) + b)`; after each answer `a ← a − α(p' − y)·logit(p)`, `b ← b − α(p' − y)`, start `a = 1, b = 0, α = 0.05`. Worked example: `{"p": 0.8, "y": 0.0, "logit_p": 1.3863, "p_prime": 0.8, "a_after": 0.9445, "b_after": -0.04, "alpha": 0.05}`.
- **Probes** = the 2 scores closest to 50. Examples come from `hist.past`, so `update` can be a no-op; Platt `a, b` are recomputed by replaying `hist.past` on each call (see the gotchas in section 8). Cache LLM calls on disk by prompt hash. Pitfalls: never leak persona definitions into prompts; shuffle candidates (position bias); cost grows with K (≈ $0.0004 extra per board with a small model).

### 9.5 D: Chain-of-thought ranker (`cot`, T6; subclass C)
Schema order forces reasoning first: `{"evidence": [≤ 5], "traveller_model": "≤ 40 words", "scores": [...], "card_reason": {quest_id: short text}}`. `n_samples = 1` (CoT) or `3` (self-consistency, temperature 0.7): `p = mean(score)/100`, `σ_LLM = std(score/100)` (population standard deviation, which reproduces the numbers).
Probes: the 2 highest `σ_LLM` (N = 3) or the 2 scores closest to 50 (N = 1). `why = card_reason`; the full reasoning is shown only in Developer Mode. Example: `{"70_55_80": [0.683, 0.103], "82_80_84": [0.82, 0.016]}` (scores 70, 55, 80 → p 0.683, σ 0.103; scores 82, 80, 84 → p 0.820, σ 0.016).

### 9.6 E: Fusion (`fusion`, T7; combines the bandit B with an LLM learner L)
The professor's "fusional learning", interpreted as **fusion of learners** (to confirm). `p_B, u_B` from the bandit, `p_L` from few-shot/CoT; clip p to [0.01, 0.99] before logits.
1. **linear**: `p = w·p_B + (1−w)·p_L` (w = 0.5) · 2. **logit**: `p = σ(w·logit p_B + (1−w)·logit p_L)` · 3. **gated** (default): `w = 1 − u_B(m)` · 4. **learned**: before the learners update, `w ← clip(w − α·2(p − y)(p_B − p_L), 0, 1)` (`w` cannot live in `self`: replay it from `hist.past` or agree on a contract extension, see gotcha 1 in section 8) · 4b. **Hedge**: `w_j ∝ exp(−β Σ (p_j − y)²)`.
Probes: highest `u_B · 4p(1−p)`. Examples (recomputed): `{"linear": 0.65, "logit": 0.667, "gated": 0.8, "learned_gradient": -0.39, "learned_w_after": 0.695, "hedge_w_B": 0.731}` (cold start p_B = .50 with u = 1, p_L = .80 → linear .650, logit .667, gated .800; learned: w = .5, y = 0, α = .5 → gradient −0.39, w → .695; Hedge with losses 1.6 and 2.1, β = 2 → w_B = .731).

### 9.7 Future work (only if there is time)
- **F1 pair features**: `p = σ((1/k) Σ θ_i + [k = 2]·θ_ij)`, `θ_ij ← clip(θ_ij + η_pair (y − p) − λ θ_ij)`, `η_pair ≈ η/2`, `v_ij += 1`, `u` gains `1/v_ij`. Fixes the "likes the pair, not each alone" persona: `{"pair": 0.721, "pair_without": 0.438, "single_a": 0.426, "single_b": 0.45}`.
- **F2 embedding similarity for quests**: `s(m) = Σ_h (2y_h − 1)·cos(e_m, e_h) / Σ_h |cos(e_m, e_h)|`, `p = σ(β·s)`, β ≈ 3, e.g. sentence-transformers all-MiniLM-L6-v2 (cached); probes = the most novel (lowest Σ|cos|). Example: `{"s": 0.47, "p": 0.804}` (cosines .62 accepted, .71 accepted, .48 declined).
- **T16 bubble-similarity embeddings** (the bubble-side twin of F2): use embeddings only to pre-filter the nearest existing bubbles, then let the LLM judge; evaluate on `bubble_pairs.json` against the lexical fallback and the LLM-only judge; add Chinese pairs.
- Later ideas: expected information gain probes, full LinUCB, a small neural reward model (as in the T-POP paper), population priors across users, LoRA/DPO on real logged choices (Milestone 4).

### 9.8 Evaluation plan (T8; principle: every learner sees the same simulated travellers, the same saved quests and the same seeds; only the method differs)
- **Saved pool**: the candidate sets saved per board in `data/candidate_pool/<city>/<n>.json`; freeze one per demo city (T9, needs the key); each round uses a fixed list of 8 candidates.
- **Personas** with hidden weights θ*: a persona accepts a shown quest with probability `p* = σ(mean θ* of its bubbles)` drawn with the run's seed. A *niche gamer-historian* (loves AC2 locations and Renaissance architecture; dislikes shopping and crowded piazzas); B *quiet foodie* (quiet cafés, local markets, street food; dislikes museums); C *noisy explorer* (A or B with 20 % of answers flipped); D *mid-trip shifter* (museums for rounds 1–10, then artisan workshops and outdoor parks); E *conjunctive* (accepts only when two bubbles appear together; shows the additive model's limit, F1 addresses it). Note: these use Florence-era bubbles; Taipei personas still have to be written.
- **Loop**: `for learner in LEARNERS: for persona in PERSONAS: for seed in range(5): rng = default_rng(seed); hist = History.new(persona.typed); for t in range(25): cands = POOL[city][t]; scores = learner.score(cands, hist)  # BEFORE answers; log prediction metrics; cards = learner.select(cands, scores, hist); for card in cards: y = persona.answer(card.candidate, rng); learner.update(Feedback(quest_id, bubble_ids, "accept" if y else "decline", float(y)), hist)`. 25 rounds × 5 personas × 5 seeds per learner. (This is pseudo-code from `docs/EVALUATION_PLAN.md`: there is no `History.new` yet; today you construct `History(bubbles=..., trip=..., rng=...)` directly with `sink=None`, which applies deltas in memory. `Feedback(...)` here is the dataclass of section 8.)
- **Metrics**: hit rate(t) = accepted exploit cards / exploit cards shown; regret(T) = Σ_t [best-3 p* − Σ chosen exploit p*] against an oracle that knows θ*; Brier = mean (p − y)² over all 8 candidates (**0.25 = a constant 50 % guess**); log loss; cost per board (USD), latency, explanation available (yes / partly / no); report mean ± 95 % interval over seeds.
- **Budget** (small model, cached calls): main run ≈ 1,900 LLM calls ≈ $1–3; active-learning ablation $0; few-shot ablation (K = 0, 4, 8, 16; recent vs similar) ≈ 5,000 calls ≈ $2–4; CoT ablation (off / on / N = 3) ≈ 2,500 calls ≈ $2–5; fusion ablation reuses the cache. Course credit US$80, target ≤ US$40.
- **Small live test**: each teammate + 2–3 friends, 10 boards with 3 methods in random (blind) order; rate relevance, surprise, trust (1–5). Label simulation plots as simulation.

## 10. What is left, and what is not trustworthy yet

**Task list** (not assigned; write your name in `docs/LEARNING_METHODS.md`, work on `learner/<name>` or `task/<id>`):

| ID | Task | Depends on | Size | Taken by |
|---|---|---|---|---|
| T1 | Plug-in A: bandit + UCB probe (`bandit_ucb.py`, §6 test vectors, promote/avoid rules, Dev Mode shows θ/v/p/u) | skeleton | M |  skeleton owner (agreed)  |
| T2 | Baseline 0a random board | skeleton | S |   |
| T3 | Baseline 0b static prior | skeleton | S |   |
| T4 | Active-learning probe strategies B (none, random, uncertainty, Thompson) + ablation run | T1, T8 | S–M |   |
| T5 | Few-shot ranker C (recent / similar examples, K values, optional calibration) | skeleton, key | M |   |
| T6 | Chain-of-thought ranker D (+ self-consistency N = 3) | T5 | S–M |   |
| T7 | Fusion E (rules 1–4, Hedge optional) | T1, T5 | M |   |
| T8 | Evaluation harness: personas, saved candidate pool loader, `eval/run.py`, metrics, plots | skeleton | L (critical path) |   |
| T9 | Generate + freeze the saved candidate pool for the demo city (needs key) | skeleton, key | S |   |
| T10 | Review and version all DRAFT prompt templates (`docs/PROMPTS.md`) | skeleton | S–M |   |
| T11 | Review the Taipei data: verify landmark coordinates (`backend/scripts/check_landmarks.py taipei`, needs network), extend `data/cities/taipei.json` and the Taipei mock bank, check the prompts read well for Taipei (Taipei is already the initial city) | skeleton | S |   |
| T12 | Per-method card explanations + method switch polish in the UI | T1 | S–M |   |
| T13 | Small live user test (protocol, sessions, questionnaire) | T1 + 2 methods | M |   |
| T14 | Report sections + video | results | M |   |
| T15 | Future work F1/F2 (only if time) | T1 | M |   |
| T16 | Bubble similarity: embedding pre-filter for `bubble_relate` (nearest existing bubbles → LLM judge), compare with the lexical fallback and the LLM-only judge on `backend/tests/fixtures/bubble_pairs.json` (add Chinese pairs); a bubble-side twin of F2 | skeleton (done), key | S–M |   |

Suggested grouping (a starting point): **bandit family** T1, T4, T15 · **LLM learners** T5, T6, T9, T10 · **comparison** T2, T3, T7, T8 · shared at the end T11–T14.

**Draft / mock / untested (say so in the interactive document):**
- The real OpenRouter path (`LLM_MOCK=0`) is implemented but **never run** (no key); default model `openai/gpt-4o-mini`, fallback `anthropic/claude-haiku-5.5`; reasoning models get `reasoning.effort = low`.
- All 7 prompts are **DRAFT** templates, unreviewed; the lexical fallback for `bubble_relate` cannot judge other languages (e.g. "夜市" = "Night Markets"); only the LLM can.
- Taipei landmark coordinates (42) were written from memory; verify with `backend/scripts/check_landmarks.py taipei` (needs network and a real `NOMINATIM_USER_AGENT` contact). Nominatim says a place exists and where, **not** opening hours or prices.
- The mock quest banks are hand-written (Taipei 54, Tokyo 68): boards repeat after many refreshes.
- Fit estimates, when a learner provides them, are estimates, not calibrated probabilities.
- Single user, single process (the event log is guarded by an in-process lock); the log grows with every board (a `BOARD_SHOWN` carries its candidates) and Undo replays the whole log.
- Not built: voice input, photo upload, opening-hours checks, the evaluation harness (only its hooks), any learning method.

**Before the demo:** get the OpenRouter key and run one real board (check `data/llm_usage.jsonl` for cost); verify the Taipei coordinates; review the 7 draft prompts; review and extend `bubble_pairs.json`; freeze the candidate pool; decide with the professor what "fusional" means.

**Decisions already taken** are in `docs/DECISIONS.md` (65 numbered decisions; never silently change one, append a new one). Open questions: `docs/OPEN_QUESTIONS.md`.

## 11. Glossary
**Bubble**: a short interest tag with θ, v, d, status. **θ (theta)**: preference weight in [−2, 2]. **v**: precision/evidence; uncertainty = 1/√v. **d**: consecutive "not interested" declines on one-bubble quests. **σ(θ)**: logistic function, read as a fit estimate.
**Exploit / probe**: a card built from favourites (a safe bet) / a card that tests an uncertain interest. **Wildcard**: a probe that tests a brand-new interest. **Favourite**: one of the top 3 active bubbles. **Candidate**: a verified LLM-written quest. **Card**: a candidate on the board with role, `p`, `u`, `why`.
**Board**: 5 cards (3 exploit + 2 probe) from up to 10 candidates (5 + 5, DECISIONS #105), plus the skeleton's wildcard. **Learner**: a plug-in implementing `score` / `select` / `update`. **Passthrough**: the placeholder learner. **y**: the learning signal in [0, 1] or null. **Constraint**: a session-level situational filter or hint (never taste).
**Event / replay / Undo**: the append-only log, rebuilding state from it, and removing the last answer by skipping it. **Mock mode**: deterministic fixtures instead of an LLM and a landmark list instead of Nominatim. **Trip**: a loadout that owns its bubbles, constraints, anchor, battery and archetype.

---

## Appendix (machine-readable data for the interactive document; all generated from the repo or recomputed)

### A. Constants (`backend/app/config.py`)
| name | value | kind |
|---|---|---|
| `INIT_THETA_USER` | `0.8` | skeleton constant |
| `INIT_THETA_AI` | `0.0` | skeleton constant |
| `KEEP_FLOOR` | `0.4` | skeleton constant |
| `RESTORE_THETA` | `0.2` | skeleton constant |
| `RETYPED_FLOOR` | `0.8` | skeleton constant |
| `K_FAV` | `3` | skeleton constant |
| `K_PROBE` | `2` | skeleton constant |
| `N_CANDIDATES` | `8` | skeleton constant |
| `N_CANDIDATES_EXPLOIT` | `5` | skeleton constant |
| `N_CANDIDATES_PROBE` | `3` | skeleton constant |
| `BOARD_EXPLOIT` | `3` | skeleton constant |
| `BOARD_PROBE` | `2` | skeleton constant |
| `BOARD_SIZE` | `5` | skeleton constant |
| `MAX_BOARD_RETRIES` | `1` | skeleton constant |
| `TIRED_MAX_KM` | `1.0` | skeleton constant |
| `ETA` | `{"rigid": 0.25, "balanced": 0.35, "flexible": 0.5}` | learner constant (not used by the skeleton) |
| `NU` | `{"rigid": 0.25, "balanced": 0.45, "flexible": 0.7}` | learner constant (not used by the skeleton) |
| `LAMBDA` | `0.02` | learner constant (not used by the skeleton) |
| `THETA_CLIP` | `2.0` | learner constant (not used by the skeleton) |
| `PROMOTE_AT` | `0.15` | learner constant (not used by the skeleton) |
| `AVOID_THETA` | `-0.5` | learner constant (not used by the skeleton) |
| `AVOID_D` | `2` | learner constant (not used by the skeleton) |

LLM prices (USD per 1M tokens, prompt / completion; checked 9 Nov 2026): {"openai/gpt-4o-mini": [0.15, 0.6], "anthropic/claude-haiku-5.5": [0.1, 0.5]}

### B. Verified algorithm vectors (JSON; `bandit.*` rows are [after first event, after second event] where a scenario has two)
```json
{
  "bandit": {
    "probe_accepted": {
      "rigid": [0.125],
      "balanced": [0.175],
      "flexible": [0.25]
    },
    "accepted_again": {
      "rigid": [0.2397],
      "balanced": [0.3312],
      "flexible": [0.4639]
    },
    "rated_5": {
      "rigid": [0.345],
      "balanced": [0.4709],
      "flexible": [0.6477]
    },
    "user_declined_twice": {
      "rigid": [0.6115, 0.4372],
      "balanced": [0.5425, 0.3103],
      "flexible": [0.439, 0.1262]
    },
    "neutral_declined_twice": {
      "rigid": [-0.125, -0.2397],
      "balanced": [-0.175, -0.3312],
      "flexible": [-0.25, -0.4639]
    },
    "promoted_after_first_accept": {
      "rigid": false,
      "balanced": true,
      "flexible": true
    },
    "two_bubble_example": {
      "p": 0.7503,
      "theta": [1.2317, 1.0337],
      "v": [4.25, 3.25],
      "u_before": 0.3819
    }
  },
  "sigma": {
    "0": 0.5,
    "0.6": 0.6457,
    "0.8": 0.69,
    "1.0": 0.7311,
    "1.1": 0.7503
  },
  "active_learning": [
    {
      "name": "Markets",
      "theta": 0.0,
      "v": 1.0,
      "p": 0.5,
      "u": 1.0,
      "ucb": 0.95,
      "uncertainty": 1.0,
      "thompson": 0.711,
      "z": 0.9
    },
    {
      "name": "Artisans",
      "theta": -0.1,
      "v": 1.25,
      "p": 0.475,
      "u": 0.894,
      "ucb": 0.878,
      "uncertainty": 0.892,
      "thompson": 0.388,
      "z": -0.4
    },
    {
      "name": "Cafe",
      "theta": 0.6,
      "v": 2.0,
      "p": 0.646,
      "u": 0.707,
      "ucb": 0.964,
      "uncertainty": 0.647,
      "thompson": 0.677,
      "z": 0.2
    }
  ],
  "static_prior": {
    "typed": 0.69,
    "typed_plus_untyped_pair": 0.599,
    "others": 0.5
  },
  "jaccard_example": {
    "A": ["a", "b", "c"],
    "B": ["b", "c", "d", "e"],
    "J": 0.4
  },
  "platt_example": {
    "p": 0.8,
    "y": 0.0,
    "logit_p": 1.3863,
    "p_prime": 0.8,
    "a_after": 0.9445,
    "b_after": -0.04,
    "alpha": 0.05
  },
  "self_consistency": {
    "70_55_80": [0.683, 0.103],
    "82_80_84": [0.82, 0.016]
  },
  "fusion": {
    "linear": 0.65,
    "logit": 0.667,
    "gated": 0.8,
    "learned_gradient": -0.39,
    "learned_w_after": 0.695,
    "hedge_w_B": 0.731
  },
  "pair_features": {
    "pair": 0.721,
    "pair_without": 0.438,
    "single_a": 0.426,
    "single_b": 0.45
  },
  "embedding_similarity": {
    "s": 0.47,
    "p": 0.804
  },
  "brier_constant_half": 0.25,
  "mismatches": []
}
```

### C. Themes (code-owned; id, label, colour)
```json
[
  {"id": "food", "label": "Food & Drink", "color": "#b45309"},
  {"id": "culture", "label": "Culture & History", "color": "#7c2d12"},
  {"id": "nature", "label": "Nature & Outdoors", "color": "#166534"},
  {"id": "nightlife", "label": "Nightlife & Social", "color": "#4c3a8a"},
  {"id": "shopping", "label": "Shopping & Crafts", "color": "#be185d"},
  {"id": "wellness", "label": "Wellness & Relax", "color": "#0e7490"},
  {"id": "city", "label": "City & Architecture", "color": "#1d4ed8"},
  {"id": "other", "label": "Other", "color": "#78716c"}
]
```

### D. Sample events (one real example per event type from a mock run: board shown, decline "too far" with the constraint it caused, accept, typed text, drop, undo; long lists are shortened with “…”)
```json
{
  "SETTING_CHANGE": {
    "id": "e000001",
    "t": "2026-11-15T16:31:38+00:00",
    "caused_by": null,
    "type": "SETTING_CHANGE",
    "setting": "anchor",
    "value": {
      "lat": 25.0339,
      "lng": 121.5645,
      "label": "Taipei 101"
    }
  },
  "BUBBLE_EXTRACTED": {
    "id": "e000002",
    "t": "2026-11-15T16:31:38+00:00",
    "caused_by": null,
    "type": "BUBBLE_EXTRACTED",
    "source": "wildcard",
    "bubble": {
      "id": "b_taiwanese_history",
      "name": "Taiwanese History",
      "theta": 0.0,
      "v": 1.0,
      "d": 0,
      "status": "suggested",
      "origin": "wildcard_probe",
      "created_at": "",
      "theme": "culture",
      "aliases": [],
      "related_to": ["b_museum_days", "…"],
      "because": "Because you like Museum Days and Temples & Shrines"
    },
    "merge_id": null,
    "alias": null,
    "alias_of": null
  },
  "BOARD_SHOWN": {
    "id": "e000003",
    "t": "2026-11-15T16:31:38+00:00",
    "caused_by": null,
    "type": "BOARD_SHOWN",
    "learner": "passthrough",
    "scores": {},
    "sent_bubble_ids": ["b_museum_days", "…"],
    "cost_usd": 0.0,
    "latency_s": 0.0046,
    "prompt_version": "quest_batch.v1",
    "note": "",
    "cards": [
      {
        "quest_id": "q_ad4d175007",
        "role": "exploit",
        "why": "Because: Museum Days",
        "p": null,
        "candidate": "{ …a Candidate, see the card above… }"
      },
      "… 3 more cards"
    ],
    "candidates": "[ …the 8 verified Candidate objects (the evaluation pool)… ]",
    "audit": "[ …one row per candidate: kept or dropped, stage, reason (see Developer Mode → Last board)… ]"
  },
  "FEEDBACK": {
    "id": "e000004",
    "t": "2026-11-15T16:31:38+00:00",
    "caused_by": null,
    "type": "FEEDBACK",
    "quest_id": "q_739b2c9add",
    "bubble_ids": ["b_hiking_trails", "…"],
    "kind": "decline",
    "y": null,
    "reason": "too_far",
    "custom_text": null,
    "stars": null,
    "learner": "passthrough",
    "shown_with": ["q_ad4d175007", "…"]
  },
  "CONSTRAINT_ADDED": {
    "id": "e000005",
    "t": "2026-11-15T16:31:38+00:00",
    "caused_by": "e000004",
    "type": "CONSTRAINT_ADDED",
    "constraint": {
      "text": "Too far",
      "kind": "too_far"
    }
  },
  "MISSION_ACCEPTED": {
    "id": "e000007",
    "t": "2026-11-15T16:31:38+00:00",
    "caused_by": null,
    "type": "MISSION_ACCEPTED",
    "quest_id": "q_ad4d175007"
  },
  "BUBBLE_STATUS_CHANGE": {
    "id": "e000012",
    "t": "2026-11-15T16:31:38+00:00",
    "caused_by": null,
    "type": "BUBBLE_STATUS_CHANGE",
    "bubble_id": "b_museum_days",
    "action": "drop",
    "snapshot": {
      "id": "b_museum_days",
      "name": "Museum Days",
      "theta": 0.8,
      "v": 1.0,
      "d": 0,
      "status": "active",
      "origin": "user_explicit",
      "created_at": "",
      "theme": "culture",
      "aliases": [],
      "related_to": [],
      "because": ""
    }
  },
  "UNDO": {
    "id": "e000013",
    "t": "2026-11-15T16:31:38+00:00",
    "caused_by": null,
    "type": "UNDO",
    "target_id": "e000012"
  }
}
```

### E. Tasks (JSON)
```json
[
  {
    "id": "T1",
    "task": "Plug-in A: bandit + UCB probe (`bandit_ucb.py`, §6 test vectors, promote/avoid rules, Dev Mode shows θ/v/p/u)",
    "depends_on": "skeleton",
    "size": "M",
    "taken_by": "skeleton owner (agreed)"
  },
  {
    "id": "T2",
    "task": "Baseline 0a random board",
    "depends_on": "skeleton",
    "size": "S",
    "taken_by": null
  },
  {
    "id": "T3",
    "task": "Baseline 0b static prior",
    "depends_on": "skeleton",
    "size": "S",
    "taken_by": null
  },
  {
    "id": "T4",
    "task": "Active-learning probe strategies B (none, random, uncertainty, Thompson) + ablation run",
    "depends_on": "T1, T8",
    "size": "S–M",
    "taken_by": null
  },
  {
    "id": "T5",
    "task": "Few-shot ranker C (recent / similar examples, K values, optional calibration)",
    "depends_on": "skeleton, key",
    "size": "M",
    "taken_by": null
  },
  {
    "id": "T6",
    "task": "Chain-of-thought ranker D (+ self-consistency N = 3)",
    "depends_on": "T5",
    "size": "S–M",
    "taken_by": null
  },
  {
    "id": "T7",
    "task": "Fusion E (rules 1–4, Hedge optional)",
    "depends_on": "T1, T5",
    "size": "M",
    "taken_by": null
  },
  {
    "id": "T8",
    "task": "Evaluation harness: personas, saved candidate pool loader, `eval/run.py`, metrics, plots",
    "depends_on": "skeleton",
    "size": "L (critical path)",
    "taken_by": null
  },
  {
    "id": "T9",
    "task": "Generate + freeze the saved candidate pool for the demo city (needs key)",
    "depends_on": "skeleton, key",
    "size": "S",
    "taken_by": null
  },
  {
    "id": "T10",
    "task": "Review and version all DRAFT prompt templates (`docs/PROMPTS.md`)",
    "depends_on": "skeleton",
    "size": "S–M",
    "taken_by": null
  },
  {
    "id": "T11",
    "task": "Review the Taipei data: verify landmark coordinates (`backend/scripts/check_landmarks.py taipei`, needs network), extend `data/cities/taipei.json` and the Taipei mock bank, check the prompts read well for Taipei (Taipei is already the initial city)",
    "depends_on": "skeleton",
    "size": "S",
    "taken_by": null
  },
  {
    "id": "T12",
    "task": "Per-method card explanations + method switch polish in the UI",
    "depends_on": "T1",
    "size": "S–M",
    "taken_by": null
  },
  {
    "id": "T13",
    "task": "Small live user test (protocol, sessions, questionnaire)",
    "depends_on": "T1 + 2 methods",
    "size": "M",
    "taken_by": null
  },
  {
    "id": "T14",
    "task": "Report sections + video",
    "depends_on": "results",
    "size": "M",
    "taken_by": null
  },
  {
    "id": "T15",
    "task": "Future work F1/F2 (only if time)",
    "depends_on": "T1",
    "size": "M",
    "taken_by": null
  },
  {
    "id": "T16",
    "task": "Bubble similarity: embedding pre-filter for `bubble_relate` (nearest existing bubbles → LLM judge), compare with the lexical fallback and the LLM-only judge on `backend/tests/fixtures/bubble_pairs.json` (add Chinese pairs); a bubble-side twin of F2",
    "depends_on": "skeleton (done), key",
    "size": "S–M",
    "taken_by": null
  }
]
```

### F. API operations (JSON)
```json
[
  ["POST", "/archetype", "Post Archetype"],
  ["GET", "/board", "Get Board"],
  ["POST", "/bubbles/{bubble_id}/{action}", "Post Bubble Action"],
  ["POST", "/dev/reset", "Post Reset"],
  ["GET", "/dev/telemetry", "Get Telemetry"],
  ["POST", "/dna/text", "Post Dna Text"],
  ["POST", "/feedback", "Post Feedback"],
  ["POST", "/field-notes/ask", "Post Ask"],
  ["POST", "/field-notes/helpful", "Post Helpful"],
  ["GET", "/health", "Health"],
  ["POST", "/missions/{quest_id}/abandon", "Post Abandon"],
  ["POST", "/missions/{quest_id}/complete", "Post Complete"],
  ["POST", "/settings", "Post Settings"],
  ["POST", "/stamps/{quest_id}/{action}", "Post Stamp Pin"],
  ["GET", "/state", "Get State"],
  ["POST", "/trips", "Post Trips"],
  ["POST", "/undo", "Post Undo"]
]
```
