# Skeleton specification (source of truth for the current phase)

The skeleton is the full app **with no learning method implemented**. Board selection uses a placeholder
learner, `passthrough` (no scores, no learning), behind the `Learner` interface. Every learning method,
including the bandit and the simple baselines, is a plug-in built afterwards (TASKS in `LEARNING_METHODS.md`).
The skeleton must run end to end locally, **in mock mode without an API key** (we do not have the OpenRouter
key yet).

> **Amendments (15 Nov 2026, see `DECISIONS.md`).** The text below is unchanged; these notes override it.
> - §3 events: added CONSTRAINT_REMOVED, MISSION_ABANDONED, STAMP_PIN_CHANGE, BOARD_SHOWN, FIELD_NOTE_ANSWERED,
>   TRIP_CREATED/TRIP_SWITCHED, UNDO; every event has `id`, `t`, `caused_by` (#34–#37, #45). Profile gets
>   `display_name` and `constraint_library`; FieldNote gets `title`; FEEDBACK `kind` also has `abandon` (#28, #32, #34, #37).
> - §3/§5 constraints are open-ended free text (known kinds → hard filters, other text → soft hints) (#32).
> - §4 wildcard: allowed on every board, not only when < 2 bubbles have v ≤ 2.0 (#41).
> - §5 Undo also removes the CONSTRAINT_ADDED / LEARNER_UPDATE it caused, implemented append-only (#38, #45).
> - §9 adds a 6th call `bubble_suggest` (background); quest_batch gains `wildcard_tag` and field-note `title`;
>   archetype refreshes only from its button (#41, #44).
> - §10 adds `POST /missions/{id}/abandon`, `POST /stamps/{id}/pin|unpin`; complete has no `photo_ref` (#34, #35).
> - City: Taipei is initial; Florence kept (#43).
> - **Bubbles v2 (#56–#60):** `Trip.bubbles` (per trip) replaces `Profile.bubbles` and `Trip.enabled_bubble_ids` in §3; archetype is per trip;
>   mute/unmute is replaced by **drop** (BUBBLE_STATUS_CHANGE `keep | restore | drop`, no learning signal); new trips start blank or load another
>   trip's set (§10 `POST /trips` gets `copy_from_trip_id`, `POST /bubbles/{id}/{keep|restore|drop}`); Undo (§5/§10) also undoes a drop;
>   no cap on suggested bubbles; `History.bubbles` (§11) = the current trip's bubbles. Signatures of the Learner interface are unchanged.

## 1. Scope
**In:** five tabs wired to a FastAPI backend; Trip DNA bubbles (stored with θ, v, d, status, but θ/v are
never changed by feedback in the skeleton); LLM quest generation (8 candidates); two-stage verification;
`passthrough` learner; 5-card board (3 exploit + 2 probe, by the LLM's own labels); feedback → signal y →
event log (so any learner can learn from it later), replay, Undo; explicit user controls (Keep, Restore, Mute,
typed bubbles); Field Notes (Q&A, 👍, question mining); Passport completion; archetype on demand; Developer
Mode; learner switch; evaluation hooks (saved candidate pool, seeded RNG, usage logging); README documenting
every feature.
**Out (plug-ins, later):** bandit (plug-in A, first task after the skeleton), random/static baselines,
active-learning variants, few-shot, chain of thought, fusion, evaluation harness, voice input, photo
verification, opening-hours checks.

## 2. Architecture
```
React frontend ──HTTP/JSON──► FastAPI (backend/app/main.py)
                                 ├─ state.py      user_state.json + events.jsonl (replay, undo)
                                 ├─ signals.py    feedback → y / session constraint (no learning)
                                 ├─ learners/     Learner interface; passthrough.py (placeholder default)
                                 ├─ selection.py  K=5 bubble selection; board selection helper
                                 ├─ verifier.py   filters → Nominatim → Haversine (cached)
                                 └─ llm.py        OpenRouter (openai SDK), schemas, prompt templates, mock, usage log
```
Board generation is the only slow path (LLM ~2–3 s + geocoding). After each accept/decline, pre-generate
the next board in a background task (FastAPI BackgroundTasks) and serve it on Refresh.

## 3. Data model (Pydantic v2, `app/models.py`)
```python
Status  = Literal["active", "suggested", "avoided"]
Origin  = Literal["user_explicit", "ai_inferred", "wildcard_probe"]

class Bubble(BaseModel):
    id: str                 # slug, e.g. "b_renaissance_architecture"
    name: str               # "Renaissance Architecture"
    theta: float = 0.0      # preference weight [-2, 2]; written ONLY by learners and explicit user controls
    v: float = 1.0          # precision (evidence); uncertainty = 1/sqrt(v); written only by learners
    d: int = 0              # consecutive "not interested" declines on 1-bubble quests (learner-owned)
    status: Status
    origin: Origin

class Anchor(BaseModel): lat: float; lng: float; label: str

class Trip(BaseModel):                       # a "loadout"; Past Trip Loadouts = saved Trips
    trip_id: str
    city: str                                # "Florence" | "Taipei" (config file per city)
    enabled_bubble_ids: list[str]            # × mutes a bubble for this trip only
    anchor: Anchor | None = None             # manual "I'm near…"
    session_constraints: list[str] = []      # "raining", "tired", "too_far", "budget_only", custom
    social_battery: Literal[1, 2, 3] = 2
    adaptability: Literal["rigid", "balanced", "flexible"] = "balanced"   # used by learners later
    learner: str = "passthrough"             # plug-in name
    seen_places: list[str] = []              # normalised place_query strings
    active_missions: list[str] = []          # quest_ids

class Profile(BaseModel):                    # global, carries across trips
    bubbles: dict[str, Bubble]
    helpful_counts: dict[str, int] = {"LORE": 0, "HINT": 0, "SURVIVAL": 0}
    stamps: list["Stamp"] = []               # Passport (rating, note, photo ref, pinned, badge)
    archetype: "Archetype | None" = None
    archetype_needs_refresh: bool = False

class Candidate(BaseModel):                  # validated LLM quest (see §9.1 for raw schema)
    quest_id: str; title: str; place_query: str; neighborhood: str
    bubble_ids: list[str]                    # 1 or 2
    llm_role: Literal["exploit", "probe"]    # which group the LLM wrote it for
    summary: str; main_mission: str; subquests: list[str]
    indoor: bool; social_level: Literal[1, 2, 3]; cost_tier: Literal["free", "budget", "mid", "high"]
    badge_motto: str; field_notes: list["FieldNote"]
    lat: float | None = None; lng: float | None = None; distance_km: float | None = None; osm_name: str | None = None

class Card(BaseModel):
    candidate: Candidate
    role: Literal["exploit", "probe"]
    p: float | None = None                   # fit estimate 0..1, None when the learner has none (passthrough)
    u: float | None = None                   # uncertainty, if the learner has one
    why: str                                 # "Because: AC2 Locations + Renaissance Architecture" / "Testing: Local Markets"
```
**Event (one JSON line in `data/events.jsonl`):** `{"t": iso, "type": ..., ...payload}` with types
`FEEDBACK` (accept | decline | rate | save; quest_id, bubble_ids, y or null, reason, learner),
`LEARNER_UPDATE` (learner, per-bubble deltas — written by learners that change state), `CONSTRAINT_ADDED`,
`BUBBLE_EXTRACTED` (source, bubble), `BUBBLE_STATUS_CHANGE` (keep | restore | mute | unmute),
`SETTING_CHANGE` (battery | adaptability | anchor | learner | city), `HELPFUL_CLICK` (category),
`MISSION_COMPLETED`, `ARCHETYPE_UPDATED`. State = replay(seed_state, events).

## 4. Constants (`app/config.py`)
Skeleton constants:
| Name | Value |
|---|---|
| INIT_THETA_USER / INIT_THETA_AI | 0.80 / 0.00 (initial values only) |
| KEEP_FLOOR / RESTORE_THETA / RETYPED_FLOOR | 0.40 / 0.20 / 0.80 (explicit user controls) |
| K_FAV / K_PROBE | 3 / 2 bubbles in the prompt |
| N_CANDIDATES | 8 (ask for 5 exploit + 3 probe) |
| BOARD_EXPLOIT / BOARD_PROBE | 3 / 2 cards |
| MAX_BOARD_RETRIES | 1 |
| TIRED_MAX_KM | 1.0 |
| WILDCARD_IF_UNCERTAIN_LT | fewer than 2 bubbles with v ≤ 2.0 → LLM may propose 1 new bubble |
Learner constants (defined in config so plug-ins share them, NOT used by the skeleton): ETA rigid 0.25 ·
balanced 0.35 · flexible 0.50; NU 0.25 · 0.45 · 0.70; LAMBDA 0.02; THETA_CLIP ±2.0; PROMOTE_AT 0.15;
AVOID_RULE θ < −0.5 or (d ≥ 2 and θ < 0).

## 5. What the skeleton does with feedback (no learning)
- **Signals (`app/signals.py`):** accept → y = 1 · decline "not interested" → y = 0 · rating → y = (stars−1)/4 ·
  "save to preferences" → y = 1 (same single event as the rating) · too far / too expensive / raining / tired /
  battery → y = null and a session constraint is added · custom decline → LLM `decline_reason` classifies
  TASTE_DISLIKE (y = 0, optional avoid theme) vs SITUATIONAL (y = null + constraint).
- Every feedback is stored as a `FEEDBACK` event and passed to `learner.update(...)`. `passthrough.update` does
  nothing.
- **Explicit user controls (deterministic, not learning):** Keep → status active, θ = max(θ, 0.40). Restore →
  active, θ = 0.20, d = 0. Mute/unmute → per-trip only. Typed bubble (Trip DNA) → active, θ 0.8. Re-typed
  existing bubble (extractor merge_id) → θ = max(θ, 0.80); if avoided → active, d = 0. Bubbles from Passport
  notes / Field Notes → suggested, θ 0. (In the skeleton nothing makes a bubble avoided except a learner later.)
- Archetype drift: if the set of top-3 active bubble ids by θ changes → `archetype_needs_refresh = True`.

## 6. Bandit maths (plug-in A — NOT part of the skeleton; first task after it)
Kept here because the skeleton's data model must support it. Implement in `learners/bandit_ucb.py`.
For a quest m using k ∈ {1,2} bubbles S_m: fit `p(m) = σ((1/k) Σ θ_i)`; uncertainty
`u(m) = sqrt(Σ (1/k)² / v_i)`; probe score `p + ν·u`; update (p before update)
`θ_i ← clip(θ_i + η(y − p)/k − λθ_i/k, −2, 2)`, `v_i ← v_i + 1/k²`; y = null → no update. Decline counter:
accept → d_i = 0; "not interested" with k = 1 → d_i += 1. After each update: suggested and θ ≥ 0.15 → active;
θ < −0.5 or (d ≥ 2 and θ < 0) → avoided.
Test vectors (k = 1, λ = 0.02, tolerance 1e-3):
| Scenario | Start | Events | Rigid η .25 | Balanced η .35 | Flexible η .50 |
|---|---|---|---|---|---|
| Probe accepted | θ 0, suggested | accept | 0.1250 (not promoted) | 0.1750 (promoted) | 0.2500 (promoted) |
| … accepted again | from above | accept | 0.2397 (promoted) | 0.3312 | 0.4639 |
| … rated 5★ | from above | y = 1 | 0.3450 | 0.4709 | 0.6477 |
| User bubble declined twice | θ 0.8, active | 2 × decline | 0.6115 → 0.4372 (active) | 0.5425 → 0.3103 (active) | 0.4390 → 0.1262 (active) |
| Neutral probe declined twice | θ 0, suggested | 2 × decline | −0.1250 → −0.2397 (avoided) | −0.1750 → −0.3312 (avoided) | −0.2500 → −0.4639 (avoided) |
Extra (balanced, ν 0.45): 2-bubble accept θ = (1.2, 1.0), v = (4, 3): p = 0.7503 → θ = (1.2317, 1.0337),
v = (4.25, 3.25); u before = 0.3819. σ(0.8) = 0.6900, σ(0.6) = 0.6457, σ(1.0) = 0.7311, σ(1.1) = 0.7503.

## 7. Selection (`app/selection.py`)
**Bubbles for the prompt (Plan A):** favourites = top-3 *active, enabled* bubbles by θ; probes = from the
remaining enabled non-avoided bubbles, top-2 by 1/√v (ties: higher θ, then name). Avoided bubbles go to
`<avoid_themes>`. Wildcard rule in §4. (In the skeleton θ and v only change through user controls, so this is
mostly "typed bubbles first"; it becomes adaptive once a learner is plugged in.)
**Board helper `select_exploit_probe(cands, scores | None, probe_fn | None, rng)`:**
1. Exploit pool = valid candidates whose bubbles are all favourites; probe pool = candidates using exactly
   1 probe bubble.
2. Cards 1–3: top-3 exploit by score; if `scores` is None (passthrough) keep the LLM's order.
3. Cards 4–5: top-2 probe by `probe_fn`; if None keep the LLM's order. Prefer 2 different bubbles.
4. If a pool is short, fill from the other pool but keep the role label honest. If < 5 valid candidates
   after verification: one retry call, then show what survived plus a Refresh prompt.
5. `why`: exploit → "Because: " + bubble names; probe → "Testing: " + bubble name. Built in code.
**`passthrough` learner:** `score` → {} (no estimates; cards have p = None); `select` → helper with
scores = None; `update` → no-op. This is the placeholder, not a baseline to compare.

## 8. Verification (`app/verifier.py`)
1. **Schema + business checks:** 1 ≤ len(bubble_ids) ≤ 2; ids exist in the prompt pool; probe candidates use
   exactly 1 probe bubble; enums valid; normalised `place_query` not in `trip.seen_places`.
2. **Hard filters:** social_level ≤ social_battery; raining → indoor; budget_only → cost_tier in {free, budget}.
3. **Geocoding:** only for survivors. Nominatim search with the city viewbox and `bounded=1`, max 1 request/s,
   `User-Agent` from `NOMINATIM_USER_AGENT`, cache every result in `data/geo_cache.json` (never query the same
   string twice), fallback to `data/cities/<city>.json` landmarks when offline/rate-limited or `GEO_MOCK=1`.
   Unresolved → drop. Store `osm_name`, lat, lng.
4. **Distance:** Haversine from `trip.anchor` (R = 6371 km); tired/too_far → keep ≤ 1.0 km. No anchor → skip
   distance filter and show "Set where you are".
Nominatim tells you a place exists and where; not opening hours or prices. Say so in the README.

## 9. LLM calls (`app/llm.py`)
**No API key yet.** `OPENROUTER_API_KEY` stays a placeholder; `LLM_MOCK=1` is the default and everything must
work with it. If the key is missing and `LLM_MOCK=0`, fail with a clear message ("OpenRouter key not set — use
LLM_MOCK=1"). The real-call path is implemented but marked "untested until key available" in the README.
Client: `OpenAI(base_url="https://openrouter.ai/api/v1", api_key=OPENROUTER_API_KEY)`; model from
`LLM_MODEL` (default `openai/gpt-4o-mini`), fallback `LLM_FALLBACK_MODEL`. `response_format` =
json_schema (strict) from the Pydantic model; `extra_body={"provider": {"require_parameters": True}}`;
add `{"reasoning": {"effort": "low"}}` only for reasoning models. Temperature 0.7 for generation, 0 for
classification. Validate with Pydantic; 1 retry; fallback. Log `{call_type, model, prompt_version,
prompt_tokens, completion_tokens, cost_usd, latency_s}`. `LLM_MOCK=1` returns fixtures from `backend/tests/fixtures/`.
**Prompt templates — all DRAFTS to be reviewed:** one file per call in `app/prompts/<call>.v1.txt`, XML-structured
(Unit 6 §2.4), `{placeholders}`. Each file starts with
```
# STATUS: DRAFT — TEMPLATE TO REVIEW (TODO(prompt-review))
# call: quest_batch | version: v1 | owner: ? | last reviewed: never
```
Code that builds or sends a prompt carries a `# TODO(prompt-review)` comment. `docs/PROMPTS.md` lists every
prompt with status (draft / reviewed), purpose, inputs, output schema and known issues. Changing a prompt =
new version file (`v2`), never silent edits, so evaluation runs stay comparable. Find them all with
`grep -rn "TODO(prompt-review)"`.

1. **quest_batch** — input: city, favourites (id: name), probes, avoid_themes, do_not_reuse places,
   helpful_counts, active constraints (as hints). Output: `{"quests": [8 × {title, place_query, neighborhood,
   used_bubble_ids, role: exploit|probe, why_this_fits, indoor, social_level, cost_tier, badge_motto,
   main_mission, subquests[3], field_notes[{type: LORE|HINT|SURVIVAL, text}]}]}`. Ask for 5 exploit using 1–2
   favourites and 3 probe using exactly 1 probe bubble.
2. **bubble_extract** — input: existing bubbles (id: name), message, source (trip_dna | passport_note |
   field_notes). Output: `{"bubbles": [{merge_id | null, new_tag | null}]}`.
3. **decline_reason** — input: quest + free text. Output: `{"parts": [{kind: SITUATIONAL|TASTE_DISLIKE,
   constraint?: enum, avoid_theme?: str, text}]}`.
4. **field_note_answer** — input: quest, helpful_counts, question. Output: `{category, answer, extracted_bubble?}`
   (the extracted bubble goes through the same suggested-bubble path).
5. **archetype** — input: top bubbles, stamps. Output: `{title (≤ 4 words), bio (2 sentences)}`. Only on
   "Update DNA" click.
Stamp design (icon, colours) comes from a code lookup keyed by the primary bubble/category; the LLM writes
only `badge_motto`.

## 10. API (`app/main.py`)
`GET /state` · `POST /trips` (create/switch loadout) · `POST /dna/text` · `POST /bubbles/{id}/{keep|restore|mute|unmute}` ·
`POST /settings` (battery, adaptability, anchor, constraints, learner, city) · `GET /board?refresh=bool` ·
`POST /feedback` (quest_id, kind, stars?, reason?, custom_text?) · `POST /undo` ·
`POST /missions/{quest_id}/complete` (stars, note, save_pref, pin, photo_ref) · `POST /field-notes/ask` ·
`POST /field-notes/helpful` · `POST /archetype` · `GET /dev/telemetry` (state table, last board audit,
event stream tail, LLM spend). Enable CORS for the Vite dev origin.
**Undo** removes the most recent `FEEDBACK` event (and any `LEARNER_UPDATE` it caused) and replays; an
accepted mission stays in Active Missions unless the user abandons it.

## 11. Learner interface and evaluation hooks
`backend/learners/base.py` (team contract):
```python
class Learner(Protocol):
    name: str
    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]: ...      # quest_id -> p ({} allowed)
    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]: ...  # 5 cards
    def update(self, fb: Feedback, hist: History) -> None: ...
```
`History` = profile bubbles + trip + past (candidate, feedback) pairs from the event log. `Feedback` =
{quest_id, bubble_ids, kind, y (float | None), shown_with}. Learners that change bubble state do it through
`hist.apply_bubble_deltas(...)`, which writes a `LEARNER_UPDATE` event (so Undo and replay work for every learner).
Registry `LEARNERS = {"passthrough": Passthrough}`; `?learner=` and the Developer Mode switch select it.
**Hooks for later evaluation:** save every validated candidate set to `data/candidate_pool/<city>/<n>.json`;
one seeded `numpy` Generator per session (seed in state); every board logs learner name, scores, cost, latency.

## 12. Milestones (build in this order) and acceptance criteria
- **S0 Repo:** monorepo layout, `.gitignore`, `.env.example`, README skeleton (feature table), fresh Vite
  frontend runs locally (shell + routing + theme copied from the reference).
- **S1 Core backend:** models, config, state + event log + replay + Undo, signals, user controls; tests.
- **S2 LLM service:** schemas, DRAFT prompt templates + `docs/PROMPTS.md`, mock fixtures, usage logging; works
  in mock mode; real path implemented, untested (no key).
- **S3 Verifier:** filters, Nominatim with cache and fallback, Haversine; tests with mocked HTTP.
- **S4 Board end to end:** bubble selection → quest_batch → verify → passthrough → 5 cards, via Swagger `/docs`.
- **S5 Frontend wiring:** Trip DNA, Quest Board (+ decline modal, Replanner, "I'm near…", map pins), Active
  Missions + Field Notes, Passport; API client in `frontend/src/lib/api.ts`.
- **S6 Developer Mode + learner switch + Undo/Keep/Restore in UI.**
- **S7 Hooks + hand-off:** candidate pool, background pre-generation, `docs/HOW_TO_ADD_A_LEARNER.md`,
  `eval/` folder stub, README complete, mock-mode demo works.
After every milestone: update README (features, status, how to run/test) and the CLAUDE.md Commands section.
**Done when:** the end-to-end flow works in mock mode; tests pass; no secrets in git; a teammate can clone,
follow the README and run it; adding a learner = one file + one registry line.

## 13. Frontend notes
Build `frontend/` fresh, copying components and styling from `reference/lovable-poc/` (read-only); no
hard-coded data — everything from the API. Cards show the fit estimate when the learner gives one, otherwise
"No estimate (no learning method selected)"; plus the "Because/Testing" badge and the role.
Developer Mode drawer (toggle in the header): learner switch, adaptability, bubble state table (θ, σ(θ), v,
1/√v, d, status, which 5 were sent), verification/geocoding audit (LLM place_query vs OSM name, km), event
stream (with learner deltas when a learner writes them), LLM spend, prompt versions in use. Map: react-leaflet
with OSM tiles, Discovery vs Active pins, tap to set the anchor.
