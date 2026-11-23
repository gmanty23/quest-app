# Quest Companion (HAICO Milestone 3)

An in-situ AI travel companion for people who are already in a city. It proposes short real-world **quests**
("find the oldest pharmacy and smell three products"), learns the traveller's taste from every answer, and adapts.
Class project for Human–AI Interaction & Collaboration (CSIE 5648, NTU), team of 3, **deadline 2 Dec 2026**.
Destinations: **Taipei** and **Tokyo** (DECISIONS #99). Everything is in English.

> **Status: the skeleton is complete and ready for learning plug-ins.**
> The app runs end to end in **mock mode** (no API key, no network) with **no learning method**: the only learner is `passthrough`,
> a placeholder that keeps the LLM's order, gives no estimates and updates nothing. The next phase is to add several learning methods
> as plug-ins and compare them (see [What the team does next](#what-the-team-does-next)). The UI was click-tested in a browser by the project owner;
> the real OpenRouter path works (live smoke run, `docs/LIVE_RUN_REPORT.md`), but all LLM prompts are still drafts being tuned on their own branch.
> Develop in mock mode; ask the project owner for the key only when you need real calls.

**Reading order for a newcomer:** this README → [`docs/SKELETON_BRIEFING.md`](docs/SKELETON_BRIEFING.md) (the whole skeleton on one page: schemas, flows, algorithms to implement) →
[`docs/HOW_TO_ADD_A_LEARNER.md`](docs/HOW_TO_ADD_A_LEARNER.md) → [`docs/LEARNING_METHODS.md`](docs/LEARNING_METHODS.md).

## Install and run

**You need:** git, **Python 3.11**, **Node.js ≥ 22.12** (Vite 8 / Vitest 5; tested with Node 26). No API key, database or Docker.

```bash
git clone https://github.com/gmanty23/quest-app.git && cd quest-app

# 1) Python environment (pick one)
conda create -n quest python=3.11 -y && conda activate quest          # or:
python3.11 -m venv .venv && source .venv/bin/activate                  # Windows: .venv\Scripts\activate (or use WSL)
pip install -r backend/requirements.lock                               # exact tested versions (requirements.txt is the readable list)

# 2) Settings (keep the mock switches on)
cp .env.example backend/.env

# 3) Frontend
cd frontend && npm install && cd ..
```

Run (two terminals):

```bash
cd backend && uvicorn app.main:app --reload --port 8000     # API; Swagger UI at http://localhost:8000/docs
cd frontend && npm run dev                                   # the app at http://localhost:5173
```

Test (run both before every push; they take about 10 seconds):

```bash
cd backend && pytest -q                                       # 644 tests (no network; live tests are skipped)
cd backend && pytest -m live -s                              # opt-in: REAL OpenRouter calls, prints their cost
cd frontend && npm test && npm run build                      # 179 tests + type check + production build
```

| `backend/.env` variable | Default | Meaning |
|---|---|---|
| `LLM_MOCK` | `1` | `1` = deterministic fixtures instead of an LLM (no key needed). `0` = real OpenRouter calls (needs `OPENROUTER_API_KEY`; tested with live runs, `docs/live_runs/`) |
| `GEO_MOCK` | `1` | `1` = places resolve from the city's landmark list; `0` = OpenStreetMap Nominatim (set a real contact in `NOMINATIM_USER_AGENT`) |
| `OPENROUTER_API_KEY` | empty | never commit it; `.env` is gitignored |
| `LLM_MODEL` / `LLM_FALLBACK_MODEL` | `google/gemini-3.8-flash` / `openai/gpt-4.1-mini` | model and fallback for real mode (Gemini at reasoning `low`: ~$0.018 per board, ~$0.004 per full mission, DECISIONS #113) |
| `LLM_BUDGET_USD` | `5.0` | real calls are refused once the total cost in `data/llm_usage.jsonl` reaches it (the app shows "LLM budget of $5.00 reached; raise LLM_BUDGET_USD in backend/.env"; Reset does not clear the spend) |
| `LLM_TIMEOUT_S` / `LLM_TIMEOUT_LONG_S` | `30` / `90` | per-request timeout in seconds (the long one for quest writing); a timeout goes straight to the fallback model |
| `LIVE_MIN_REMAINING_USD` | `0.5` | `pytest -m live` and the smoke script refuse to start below this remaining budget |
| `CITY` | `taipei` | fallback city of a fresh install until the traveller picks a destination (`data/cities/<city>.json`) |
| `DEFAULT_LEARNER` | `passthrough` | learner of new trips (any name in `backend/learners/__init__.py`) |
| `SEED` | `42` | seeds every random choice, so boards are reproducible |
| `DATA_DIR` | `../data` | where the event log, caches and the candidate pool are written |
| `BUBBLE_SUGGEST_EVERY` / `BUBBLE_SUGGEST_MIN_MINUTES` | `3` / `10` | cadence of the background interest suggester |
| `GEOCODER` | `photon` | `photon` = Photon (OpenStreetMap search by komoot) looks a board's places up in parallel, with Nominatim as the fallback; `nominatim` = Nominatim only (1 request/s) |
| `PHOTON_URL` / `GEO_PARALLEL` / `GEO_FALLBACK_BUDGET_S` | `https://photon.komoot.io` / `1` / `15` | Photon server, requests at once (its terms: "please be fair"; bursts of 4 got our IP refused, #116), max seconds of Nominatim fallback per board |
| `RESEARCH` / `RESEARCH_PARALLEL` / `RESEARCH_BUDGET_S` | `wikipedia` / `4` / `8` | live sources for quests and missions: `wikipedia`, `web` (adds web search and today's events, G2), `off`; never used in mock mode |
| `LLM_MISSION_MODEL` | `google/gemini-3.8-flash` | writes the full mission (`quest_details`); every other call uses `LLM_MODEL` |
| `LLM_REASONING_EFFORT` | `low` | thinking effort sent to models that think (Gemini 3.x, OpenAI o-series): `low` / `medium` / `high` / `none` (= the model's own default, medium for Gemini 3.8 Flash). Thinking is billed as output tokens; the usage log records it as `reasoning_tokens` |
| `PREGEN` | `1` | prepare the next board in the background (costs one extra LLM call per answer with a real key) |
| `LOG_LEVEL` | `INFO` | backend terminal log (`[quest] …`): each board step (Refresh, background board, the learner's estimates per card, answers). `DEBUG` also prints the few-shot prompt; `WARNING` = quiet |

Troubleshooting: *`python` not found* → activate the environment, or call `python3.11`; *Node too old* → install Node ≥ 22.12;
*port 8000 or 5173 busy* → stop the old server or change the port (`--port`, `npm run dev -- --port`); *the map is grey* → map tiles need internet;
*the app looks odd after pulling new code* → Developer Mode → System → **Reset to seed** (it archives the old log). Runtime files
(`data/events.jsonl`, `user_state.json`, `llm_usage.jsonl`, `geo_cache.json`, `candidate_pool/`) are created on first use and are gitignored.
The frontend talks to `http://localhost:8000` (override with `VITE_API_URL`). After changing a backend route run `cd frontend && npm run gen:api` (needs the Python env active) to regenerate the TypeScript types.

## Try it in 3 minutes (mock mode)
0. A new install opens on **"Where are you travelling?"**: pick a city (Taipei or Tokyo; try *Tokyo*). Then **"What are you into?"** (asked once): type or say "night markets, temples and street food" → **Start exploring**. The Quests tab opens and writes the first board in that city. (Reset to seed in Developer Mode → System to see this again.)
1. **Quests** tab: tap **I'm near…** and pick *Taipei 101*. The first board appears: 5 cards (3 *exploit* + 2 *probe*), each with a `Because: …` / `Testing: …` line and "No estimate (no learning method selected)". One probe card tests a brand-new interest (it also shows up as a *suggested* interest in Trip DNA).
2. **Decline** a card → *Too far*. A `Too far` chip appears under the header; **Undo** (toast) removes it and brings the card back.
3. **Replan** → *Raining* (or type anything, e.g. "vegetarian only") → **Replan with these**: the new board is all indoor.
4. **Accept** a card: you stay on Discovery and the card reads **✓ Accepted**. Open the *Active Missions* tab (its badge counts them): tick subquests, open the **book** button (Field Notes): expand a note, 👍 *Helpful*, ask "Who built this and why?".
5. **Complete Mission**: 5 stars, note "hot springs, night views", *Save to my preferences*, *Pin*. **Passport** shows the stamp.
6. **Trip DNA**: interests sit in coloured **theme sections**. *Keep* a suggestion (it says "Because you like …"), *Restore* the avoided one, **drop** one with × (forgotten, not disliked; Undo brings it back). Type "evening street markets": it merges into *Night Markets*. Type "board games, ramen" → **Update DNA**, **Create archetype**, change the **Social Battery**. **Create New Trip** → Florence: your interests come along (drop one there and it is gone on every trip). In **Past trip loadouts**, open "What this trip's DNA was".
7. **Why this quest?** Tap ⓘ on a quest card (interests it came from, what the checks said, why there is no fit estimate yet) or on an interest pill.
8. **Developer Mode** (wrench icon; plain language by default, a *Technical* switch shows θ, v, ids): **Overview** (the **learning-method switch** first, is the AI learning? + how the last board was made), **Interests** (Liking bars, Confidence meters), **Last board** (what passed, what was removed and why), **Activity**, **System** (Undo, Reset, cost, prompts).

`backend/tests/test_smoke_flow.py` runs this walkthrough through the API.

## How it works

```
 Trip DNA interests ("bubbles", one set per traveller) ──► pick 3 favourites + 2 uncertain probes
        │                                              │
        │                                   LLM writes 12 quests (5 exploit + 5 probe + 2 new)  ← the LLM only does language
        │                                              │
        │                         verify in code: interest rules · hard filters (battery, rain, budget)
        │                                  · real place (geocoding) · distance from "I'm near…"
        │                                              │
        │                             learner.score → learner.select → 5 cards (3 exploit + 2 probe)
        ▼                                              │
  you answer: accept · decline (+ reason) · abandon · complete + rate · Field Notes · Replan chips
        │                                              │
        └──► every answer is an EVENT (data/events.jsonl) ──► signal y ──► learner.update ──► bubble changes (also events)
                               state = replay(seed state, events)   ·   Undo skips the last answer and what it caused
```

- **LLM vs code.** The LLM only does *language* (7 calls: write quests, extract/judge interests, classify a decline reason, answer Field Notes, archetype, suggest interests). Everything that is maths, memory, rules, distances or verification is deterministic Python. Hard constraints (Social Battery, raining → indoor, budget, ≤ 1 km when tired) are enforced in code, never trusted to a prompt.
- **Interests ("bubbles")** are short tags with a weight θ, a precision v, a decline counter d and a status (`active`, `suggested`, `avoided`). **One set per traveller** (decision #95): every trip uses it, and a new trip starts with it; trips keep their own city, settings and archetype. θ and v only move through the user's explicit controls (Keep, Restore, drop, typing) or through a **learner**. The skeleton has none.
- **Board = 5 cards: 3 exploit** (built from your favourites, safe bets) **+ 2 probe** (test something uncertain, so your answer teaches the AI). Cards show `Because: …` / `Testing: …` (built in code) and a *fit estimate* when a learner gives one (an estimate, never a calibrated probability).
- **Constraints** (Raining, Tired, "vegetarian only", …) change the next board but **never** your taste.
- **Everything is an event.** The event log is the source of truth; `user_state.json` is a cache. Undo is append-only. Boards are reproducible from `(seed, board counter)`.
- **Mock mode** replaces the LLM with deterministic fixtures and Nominatim with the landmark list, so everything runs offline. A `MOCK` badge is shown in the UI.
- **Transparency in the UI:** ⓘ "Why this quest?" on cards, interest info on pills, and Developer Mode (the AI's workbench).

## What the team does next

**Goal.** The professor asked us to *compare several learning methods* (active learning, few-shot, chain of thought, "fusional" = fusion of learners, to be confirmed with the professor). The skeleton deliberately learns nothing; every method is a **plug-in** that runs on the same board, the same feedback and the same evaluation, so the comparison is fair.

**The shared structure every method plugs into.** One file in `backend/learners/` plus one registry line. The contract (do not change signatures without recording it in [`docs/DECISIONS.md`](docs/DECISIONS.md)):

```python
class Learner(Protocol):
    name: str
    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]: ...   # quest_id -> p in [0, 1]; {} allowed
    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]: ...  # up to 5 cards
    def update(self, fb: Feedback, hist: History) -> None: ...                         # called after every answer
```

| Piece | What it is |
|---|---|
| `History` | the **current trip's** bubbles (θ, v, d, status), the trip, `past` = Undo-aware `(candidate, feedback)` pairs, a seeded `rng` |
| `Feedback` | `quest_id`, `bubble_ids`, `kind`, `y` (a number in [0, 1], or `None` = nothing to learn), `shown_with` |
| `hist.apply_bubble_deltas(name, [BubbleDelta(...)])` | the **only** way to change a bubble: it writes `LEARNER_UPDATE` events, so Undo, replay and Developer Mode work for free |
| `select_exploit_probe(...)` in `app/selection.py` | the shared helper: 3 exploit + 2 probe, honest roles, `Because:` / `Testing:` text. Reuse it |
| `backend/app/config.py` | shared constants (η, ν, λ, θ clip, promote/avoid rules) |
| What the UI gives you | the fit estimate on cards, the learner switch (Developer Mode → Overview, the first tab), learner deltas in Activity, your docstring under "Is the AI learning?" |

> **Know this before you write `update`:** a fresh learner object is created for every board and every answer, so nothing kept in `self` survives.
> State lives in the bubbles (through deltas) or is recomputed from `hist.past`. Details and other gotchas: [`docs/HOW_TO_ADD_A_LEARNER.md`](docs/HOW_TO_ADD_A_LEARNER.md).

**The tasks** (mirrors [`docs/LEARNING_METHODS.md`](docs/LEARNING_METHODS.md), where the formulas, test vectors and examples are; nothing is assigned yet):

| ID | Task | Depends on | Size | Taken by |
|---|---|---|---|---|
| T1 | Plug-in A: bandit + UCB probe (`bandit_ucb.py`, §6 test vectors, promote/avoid rules, Dev Mode shows θ/v/p/u) | skeleton | M |  skeleton owner (agreed)  |
| T2 | Baseline 0a random board | skeleton | S |   |
| T3 | Baseline 0b static prior | skeleton | S |   |
| T4 | Active-learning probe strategies B (none, random, uncertainty, Thompson) + ablation run | T1, T8 | S–M | Gonzalo: strategies done (#105, #106); ablation waits for T8 |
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

Suggested grouping (the team decides): **bandit family** T1, T4, T15 · **LLM learners** T5, T6, T9, T10 · **comparison** T2, T3, T7, T8 · everyone at the end T11–T14. The bandit (T1) is first and is taken by the skeleton owner; the evaluation harness (T8) is the critical path.
How each method is evaluated: [`docs/EVALUATION_PLAN.md`](docs/EVALUATION_PLAN.md) (five simulated personas, 25 rounds × 5 seeds, hit rate, regret, Brier, log loss, cost). The hooks already exist: every board's verified candidates are saved to `data/candidate_pool/<city>/<n>.json`, randomness is seeded, and every board logs learner, scores, cost and latency.

**How to work.**
1. Pick a task and write your name in the "Taken by" column of `docs/LEARNING_METHODS.md` (one small commit).
2. Branch `learner/<name>` (a method) or `task/<id>` (anything else). Keep `master` green: run both test suites before pushing.
3. For a learner follow [`docs/HOW_TO_ADD_A_LEARNER.md`](docs/HOW_TO_ADD_A_LEARNER.md): the class, the registry line, three tests (scores in [0, 1]; ≤ 5 cards with valid roles; `update` touches only what it should), try it in Developer Mode, add a row to the feature table below (status: done / placeholder / mock-only / planned).
4. LLM prompts you write are **drafts**: a `# STATUS: DRAFT` header, a `# TODO(prompt-review)` comment where the prompt is built, a row in [`docs/PROMPTS.md`](docs/PROMPTS.md); changing a prompt means a new `v2` file, never a silent edit.
5. Record every design choice in [`docs/DECISIONS.md`](docs/DECISIONS.md) (append, never silently change one) and unresolved ones in [`docs/OPEN_QUESTIONS.md`](docs/OPEN_QUESTIONS.md).
6. Never commit `backend/.env` or any key. Everything must keep working with `LLM_MOCK=1`.

**Before the demo** (also in `docs/OPEN_QUESTIONS.md`): get the OpenRouter key and run one real board (read `data/llm_usage.jsonl` for the cost, then update "real path: tested" here); verify the Taipei coordinates (`python backend/scripts/check_landmarks.py taipei`, needs network and a real `NOMINATIM_USER_AGENT` contact); review the 7 draft prompts; review and extend `backend/tests/fixtures/bubble_pairs.json` (add Chinese pairs); freeze a candidate pool (T9); ask the professor what "fusional" means.
Deliverables (due 2 Dec 2026): a 6–8 page report, the source ZIP (README, `.env.example`, no secrets) and a 2–4 minute demo video of the real system: see [`docs/PROJECT_OVERVIEW.md`](docs/PROJECT_OVERVIEW.md).

## Features
Status: **done** · **placeholder** · **mock-only** · **planned**.

| Feature | What it does | Status | Where | How to try |
|---|---|---|---|---|
| Event log, replay, Undo | every state change is an event in `events.jsonl`; state = replay(seed, events); Undo is append-only (an `UNDO` event; skips the last answer or bubble drop and what it caused) | done | `backend/app/{models,state}.py` | `POST /undo`; `pytest tests/test_state.py` |
| Feedback signals | accept → y = 1; "not interested" → y = 0; rating → (stars − 1) / 4, "Save to my preferences" → y = 1 (one event); situational reasons → no y, a constraint instead | done | `backend/app/signals.py` | decline with different reasons |
| Open-ended constraints | known kinds (raining, tired, too far, budget) are hard filters in code; any other text is a soft hint to the LLM; used ones are remembered as "Frequent constraints" | done | `signals.py`, `verifier.py`, `ReplanSheet.tsx` | Replan |
| Explicit user controls | Keep (θ ≥ 0.4), Restore (θ = 0.2), **Drop** (remove from this trip, no negative meaning, undoable), typed interests (θ = 0.8), negative interests → avoided | done | `backend/app/controls.py` | Trip DNA pills |
| LLM service | 9 calls; strict JSON schema (length bounds checked by Pydantic, not sent to the provider); an invalid reply gets ONE **repair retry on the same model that is told the exact validation errors**, then the fallback model, then a safe fallback; per-request timeout (30 s / 90 s for quest writing), `max_tokens`, no hidden SDK retries; usage log with `retry_reason`, error detail and cost source | done: **real path tested** with `openai/gpt-4o-mini` (18 Nov 2026, Phase 2 P2; first live run: every call valid on the first try, $0.0016) | `backend/app/{llm,llm_schemas,mock_llm}.py` | `pytest tests/test_llm_*.py`; `pytest -m live -s` |
| Board retry with feedback | if the first batch leaves the board short (fewer than 3 exploit / 2 probe verified quests), ONE `quest_retry` call asks only for the missing quests and lists every dropped quest with its reason and a fix hint ("place not found", "social level 3 > battery 2", "raining: outdoor quest"…); audit rows carry `attempt` and `role`; Developer Mode says it in plain words | done (Phase 2 P2) | `backend/app/board.py`, `prompts/quest_retry.v2.txt` | `pytest tests/test_board_retry.py`; Developer Mode → Overview |
| Place checks (wrong place, same venue) | a geocoder match must share the query's proper-name words, not only "night market" / "old street" (Jingmei is not Shilin); non-venues (car chargers, map boards, offices, clinics) are never used; a result named only in Chinese must sound like the query (pinyin, Wade-Giles spellings folded) or else only a curated landmark can place it (The Red House is not 小紅厝月經博物館); old cache entries are looked up again once; every name of a venue (query, map name, landmark) becomes "seen" on an answer, and a batch never holds the same venue twice | done (DECISIONS #109, #111) | `backend/app/verifier.py`, `backend/app/state.py` | `pytest tests/test_verifier.py tests/test_geocoder_photon.py` |
| Tailored quest cards | `quest_batch.v9`: places from the films / books / games the traveller loves (naming the scene) or a lesser-known angle for broad interests; concrete action titles, no stock phrases, at most 2 headline sights per batch, honest interest tags | done, prompt unreviewed (DECISIONS #110) | `backend/app/prompts/quest_batch.v9.txt`, `quest_retry.v9.txt` | `python scripts/live_learners.py --traveller specific` |
| No AI call under the lock | every route and background task snapshots the state, calls the AI without the store lock, then writes events; one board is generated at a time (`board_lock`), so a slow real call never freezes the app | done (Phase 2 P2) | `routes_*.py`, `bubbles.py`, `flows.py`, `pregen.py`, `suggest.py` | `pytest tests/test_no_lock_during_llm.py` |
| LLM budget guard | every real request is checked against `LLM_BUDGET_USD` (all-time `cost_usd` in `llm_usage.jsonl`, read incrementally); over budget → no request, HTTP 402 with a clear message shown in the app; the background suggester and pre-generation skip silently; cost = OpenRouter's reported `usage.cost`, else the price table, else a conservative default (never $0) | done (Phase 2 P1) | `backend/app/llm.py`, `config.py` | Developer Mode → System → AI budget; `pytest tests/test_budget.py` |
| Live tests | opt-in `live` pytest marker: real OpenRouter calls with a temporary state but the real usage log (spend counts); skipped unless `pytest -m live`; refuses to start below `LIVE_MIN_REMAINING_USD`; prints the run's cost | done: board, decline reason, Field Notes answer, interest extraction + similarity judge (about $0.002 per run); quest details arrive in P4 | `backend/tests/live/` | `cd backend && pytest -m live -s` |
| Live smoke run | `backend/scripts/live_smoke.py` (or `python scripts/live_smoke.py` from the root): on a temporary copy of the state, 3 real boards (one of them pre-generated and served as on Refresh) and one full mission; prints and writes `docs/LIVE_RUN_REPORT.md` (cards per role, drops per stage, retries, latency LLM vs rest, tokens and cost per call type, budget left). Usage counts against the budget. About $0.004 per run | done (Phase 2 P5; run on 19 Nov 2026) | `backend/scripts/live_smoke.py` | `cd backend && python scripts/live_smoke.py [--boards 3] [--no-write]` |
| Live learner run | `backend/scripts/live_learners.py`: every registered learner (or `--learners ...`) on its own temporary copy of the state, 4 real boards each, answered by a simulated traveller with hidden tastes (accept / decline "not interested" / no answer). Writes `docs/LIVE_LEARNERS_REPORT.md`: errors and cost per learner, the learning signal (simulation), mission checks in code (place shown again after an answer, near-duplicate titles, too-broad places, interest ids, interests covered) and every card with its interests for a hand review. `--harvest N` saves N full real missions to `data/live_harvest/`; `--promote <file> --pick i ...` adds reviewed ones to the mock bank (`tests/fixtures/mock_quests_taipei.json`, marked `"source": "live <date>"`). Card-writing metrics (generic titles, stock phrases, headline-sight share, cited sources). `--traveller specific` tests tailoring (films, a game, books, architecture, secret bars); `--model` / `--mission-model` A/B the card / mission writer, `--reasoning low|medium|high` the thinking effort (the "Calls by type" table shows the thinking share of the output tokens). About $0.06–0.10 per full run (each harvested mission ≈ $0.011) | done | `backend/scripts/live_learners.py` | `cd backend && LLM_MOCK=0 GEO_MOCK=0 python scripts/live_learners.py [--learners bandit fewshot] [--boards 4] [--harvest 10] [--traveller specific] [--model openai/gpt-4.1-mini] [--reasoning low]` |
| Prompt templates | 7 versioned DRAFT templates, indexed in `docs/PROMPTS.md` | **placeholder** (drafts pending review) | `backend/app/prompts/*.v1.txt` | `grep -rn "TODO(prompt-review)" backend` |
| Blank start | the committed seed is an empty Taipei trip ("Traveller", no interests): the app only knows what the user tells it. Tests, live tests and the smoke run use their own seed with 9 interests (decision #89) | done | `data/seed_state.json`, `backend/tests/fixtures/seed_state.json` | Developer Mode → System → Reset to seed |
| First-run destination + interests asked once | a fresh install shows "Where are you travelling?" (the curated cities, grouped by region), then "What are you into?" (the Trip DNA text + voice box), then the Quests tab with the first board. Interests are asked only once (one set per traveller, #95): a new trip goes straight to Quests. Changing a trip's city clears its board and "I'm near…" point. Existing travellers never see the first-run screens (decision #97) | done | `frontend/src/App.tsx` (gate), `pages/DestinationPage.tsx`, `pages/InterestsStep.tsx`, `components/dna/InterestInput.tsx`; `StateView.needs_destination / needs_interests / destinations` | Developer Mode → System → Reset to seed |
| Curated destination cities | **Taipei** (hand-written, 42 landmarks) and **Tokyo** (72 hand-picked places: shrines and temples, yokocho alleys, markets and food streets, kissaten, gardens, museums, viewpoints, sento, youth culture, sumo and theatre). Each city file has its centre, map box (centre ± radius), time zone, region and landmarks with coordinates from Wikipedia or the map (hand-checked where they disagreed) and the local-language name as an alias. The builder script keeps Tokyo reproducible; its Wikipedia nearby search is still there for a future city. A trip in a city that is no longer curated asks for a destination again (decisions #96, #99) | done | `data/cities/*.json`, `backend/scripts/build_city.py`, `backend/scripts/cities.json` | `python backend/scripts/build_city.py tokyo --dry-run` (needs network) |
| Mock quest banks | **hand-written** missions for **Taipei (54)** and **Tokyo (68)**, each with a hook, a specific angle, a lore paragraph (the "Story & mission"), steps and notes, plus language-help phrases in the city's language (Mandarin + pinyin, Japanese + romaji). Tokyo adds yokocho, sentō, kissaten, sumo and theatre missions. The mock `quest_batch` maps the prompt's interests to them by theme; a future city without a bank gets one generic quest per landmark (decision #100) | mock-only | `backend/tests/fixtures/mock_quests_<city>.json`, `app/mock_llm.py` | create a Tokyo trip, open "Story & mission" |
| City language and local guide | each city file has a `language` (Taipei: Mandarin, Traditional characters, pinyin; Tokyo: Japanese, romaji) and a `guide` of stable local knowledge (neighbourhoods, local experiences, etiquette). The guide goes into the board and mission prompts (`quest_batch.v9`, `quest_retry.v9`, `quest_details.v4`) so the AI mixes famous sights with everyday local places; language help in Field Notes is written in the city's language (decision #100) | done (real AI untested in Tokyo) | `data/cities/*.json`, `app/config.py` (`city_language`, `city_guide`), `app/details.py` | open a Tokyo mission's Field Notes |
| Verifier | interest rules (1–3 interests), hard filters (Social Battery, raining → indoor, budget), place lookup (cache → **Photon in parallel** → Nominatim within a time budget → landmark list; venues ranked before streets and transport stops; a result in English must share the query's distinctive words), **areas are not places** (a city, district or administrative area is dropped as "too broad", named neighbourhoods like Ximending stay), distance from the anchor within "How far will you go?" (tired / too far ≤ 1 km) | done (Photon / Nominatim paths tested with mocked HTTP and a live check, Phase 2 fixes) | `backend/app/verifier.py` | Developer Mode → Last board |
| Board | top-3 favourites + 2 most uncertain probes (avoided → `<avoid_themes>`) → quest_batch (12 quests: 5 exploit, 5 probe, 2 wildcard; decision #105) → verify (1 targeted retry with feedback) → learner picks 5 (one exploit card per favourite when possible, #108) → + 1 wildcard = **6 cards**; probes use only existing interests | done (real AI tested in P2; 6-card board mock-tested, P3) | `backend/app/{board,selection,flows}.py` | `GET /board`, Quests tab |
| Learner interface + `passthrough` | the team contract (`score` / `select` / `update`), registry `LEARNERS`, placeholder learner | **placeholder: no learning** | `backend/learners/` | `pytest tests/test_learner_contract.py` |
| Learner `bandit` (logistic bandit + UCB probes, T1) | the first non-LLM learning method, no AI cost. Every interest has a **liking θ** and an **evidence v**. Fit estimate p = σ(average θ of the quest's 1–3 interests); uncertainty u = √(Σ(1/k)²/v). Safe cards = highest p; the 2 test cards = highest **p + ν·u** (exploration bonus for little evidence). Each answer with a taste signal (accept 1, "not interested" 0, rating (stars−1)/4, save 1; tired / too far / rain teach nothing) moves θ by η(y − p)/k − λθ/k and adds 1/k² evidence; suggested interests that reach θ ≥ 0.15 become active, θ < −0.5 (or 2 "not interested" in a row with θ < 0) become avoided. The next board is written about the interests with the highest θ, so learning changes the board. Adaptability ("How quickly should the app adapt to you?") sets η = .25/.35/.50 and ν = .25/.45/.70. Changes are `LEARNER_UPDATE` events (Activity, Undo, replay); Developer Mode → Last board shows each card's fit / uncertainty / probe score (decision #104) | done | `backend/learners/bandit_ucb.py`, `components/dev/BoardTab.tsx`; `pytest tests/test_bandit_ucb.py` (SKELETON_SPEC §6 vectors) | Developer Mode → Overview → Learning method → `bandit`; decline one favourite twice as "not interested": its Liking bar drops and the next board is about other interests |
| Learners `al_none`, `al_random`, `al_entropy`, `al_thompson` (active-learning probe strategies, T4) | the bandit with another rule for **which 2 quests to test**; liking θ, evidence v, fit, safe cards and learning are the bandit's. `al_none` = next-best fits (no exploration, control) · `al_random` = seeded random (control) · `al_entropy` = uncertainty sampling, highest 4·p(1−p)·u (coin-flip quests with thin evidence) · `al_thompson` = Thompson sampling, best σ(mean θ′) with θ′ = θ + s·z/√v sampled once per interest per board (s = 1.0, `config.AL_THOMPSON_S`). The LLM now writes 5 probe candidates (was 3), so each strategy picks 2 of up to 5 (decisions #105, #106). Developer Mode → Last board names the rule and lists "All N quests it could test" with the chosen ones ticked. Which strategy learns fastest is measured by the evaluation harness (T8, not built yet) | done (comparison pending T8) | `backend/learners/active_learning.py`, `components/dev/BoardTab.tsx`; `pytest tests/test_active_learning.py tests/test_board_all_learners.py` | Developer Mode → Overview → Learning method → e.g. "active learning: uncertainty"; answer a few cards, refresh, then Last board → "All 5 quests it could test" |
| Learners `random` and `static` (control baselines, T2 / T3) | the two controls every method is compared with; neither learns. Same 3 exploit + 2 probe board as every learner. `random` ("random (control)") draws each pool at random (seeded) and shows the **share accepted so far** as the fit estimate on every card (50% before any answer); its cards read "Random pick (control) · Because: …". `static` ("static prior (control)") ranks by the interests you **typed** only: fit = σ(mean θ⁰), θ⁰ = 0.8 typed, 0 otherwise (69% / 60% / 50%), forever; it reads the interest's origin, never its learned θ (decision #114) | done | `backend/learners/baselines.py`; `pytest tests/test_baselines.py` | Developer Mode → Overview → Learning method → "random (control)" / "static prior (control)" |
| Learner `fewshot` (few-shot AI ranker, T5) | the first learning method: on every board an AI model gets the trip's interests (status, strength θ, confidence) and up to **5 past missions retrieved by relevance first, recency second** (they must share an interest with the new quests; unrelated ones are never sent) with what you did (accepted / rated / declined / abandoned; situational answers like "too far" are skipped); the reply must follow the **shared ranker JSON schema** that is also printed in the prompt, scores each candidate 0–100 → **fit estimate** on the card. Exploit = highest estimates, probes = closest to 50 %. Learns only from those examples (re-read every board, so Undo just works); never changes θ. Settings `FEWSHOT_K` (5), `FEWSHOT_EXAMPLES` (`relevant` default, or `recent` = 3 liked + 2 disliked, the ablation baseline) (decisions #90, #91) | done (mock: interest-overlap rule; real path tested on gemini-3.8-flash low, 23 Nov 2026, `docs/live_runs/2026-11-23-run4_gemini_low_all.md`: every ranking valid on the first try; prompt is a draft) | `backend/learners/fewshot.py`, `learners/llm_ranking.py` (shared schema + parsing), `app/prompts/fewshot_rank.v2.txt` | Developer Mode → Overview → Learning method → `fewshot`, or `GET /board?refresh=true&learner=fewshot` |
| Learner `chain_of_thoughts` (shown as "chain of thoughts"; chain-of-thought AI ranker, T6) | same inputs as `fewshot`, but the AI model must **reason before it scores**: evidence (citing missions / interests) → a ≤ 40-word picture of the traveller → scores → a one-line reason per card. One call per board (temperature 0); probes = closest to 50 %. The reason is appended to the card's line (`Because: … — another food crawl, like the ones you enjoyed`); the reasoning is shown in Developer Mode → Last board ("How the learner reasoned") (decisions #92–#94) | done (mock: fewshot rule + template reasoning; real path tested on gemini-3.8-flash low, 23 Nov 2026, run 4: valid on the first try, ~6 s per board; prompt is a draft) | `backend/learners/cot.py`, `app/prompts/cot_rank.v1.txt`, `components/dev/BoardTab.tsx` | Developer Mode → Overview → Learning method → "chain of thoughts" |
| Background pre-generation | after each answer the next board is prepared in the background and served instantly on Refresh; dropped if the situation changed | done (`PREGEN=0` turns it off) | `backend/app/pregen.py` | answer a card, press Refresh (`pregenerated: true` in `GET /board`) |
| Candidate pool (evaluation hook) | every verified candidate set is saved to `data/candidate_pool/<city>/<n>.json` | done | `backend/app/board.py` | generate a board, look in `data/candidate_pool/` |
| "How far will you go?" | per trip, 4 plain levels (My neighbourhood ~2 km · Nearby areas ~5 km · Anywhere in the city (default) · Day trip ~40 km, nearby towns allowed; decision #103 replaced "Around the corner" ~0.5 km, old settings become My neighbourhood). Code tells the quest writer where to look, sets the place-lookup area (a day trip searches a wider box), and with "I'm near…" set drops quests beyond the level's radius ("2.6 km > 2 km (your “My neighbourhood” range)"); tired / too far still cap at 1 km. A `SETTING_CHANGE` event; a pre-generated board is dropped when it changes | done (Phase 2 fixes) | `backend/app/mobility.py`, `verifier.distance_filter`, `components/dna/MobilitySlider.tsx`, Replan sheet | Trip DNA → "How far will you go?"; `pytest tests/test_mobility.py` |
| Interests on every quest | each exploit / probe quest carries **1–3 interests** (exploit: favourites; probe: exactly 1 interest to test + up to 2 favourites): the prompt states the rule per role, and code (`tagging.fill_bubbles`) attaches the prompt interests the quest's own text matches when the AI leaves them out, "better too many than too few"; a quest that still has none is dropped ("no interest matches this quest") and the retry is told why. "Why this quest?" marks the matched ones | done (Phase 2 fixes) | `backend/app/{tagging,verifier,selection}.py`, `prompts/quest_batch.v4.txt` | `pytest tests/test_tagging.py` |
| Wildcard card ("Something new") | the 6th card tests a brand-new interest (`new_tag`), the same for every learner (added after `select`; learners never see wildcard candidates). Code aims the 2 wildcards at 2 rotating themes, rejects tags you already have / avoid / dropped (slug or synonym), picks one with the seeded rng; if none survives, the retry asks for 1; else 5 cards + a note. **Answering it:** accept → a *suggested* interest (origin `wildcard_probe`) + the learner gets y = 1 for it; "not interested" → the same interest is created, y = 0, and it is **on hold** (never used as a probe until a learner / Keep / Restore / re-typing touches it) and never proposed again; situational reasons → nothing created. All by events, so Undo removes the interest too. Extension point for a discovery list / web search: `wildcard.wildcard_ideas()` | done (Phase 2 P3; mock-tested, real AI in P5) | `backend/app/{wildcard,board,flows}.py`, `QuestCard.tsx` | Quests tab: the amber dashed card; `pytest tests/test_wildcard.py` |
| Quest board UI | 6 short cards (the 6th, "Something new", in amber with a dashed border and a ✨ map pin), hook, "Story & mission" (writes the full mission on first open, with a loading state and "Try again"), role, fit estimate or an honest "no estimate", Story & Context, Accept / Decline with a reason sheet (an accepted card stays in place on Discovery, its button reads "✓ Accepted"; DECISIONS #98), Refresh, Undo toast | done | `frontend/src/pages/QuestsPage.tsx`, `components/quests/` | Quests tab |
| Immersive "Story & mission" | the panel reads at a glance: a **real photo of the place** (a free Wikimedia Commons photo with its credit: author, licence, file page), then the **steps, each with an icon** chosen by code from its wording (eat → bowl, climb → mountain, bath → tub, photo → camera…), and the lore paragraph folded behind **"Read the story"**. Photos come from the city files' landmarks (Taipei 43/55, Tokyo 49/72, `build_city.py --photos`) or, in real mode, the lead photo of the place's Wikipedia article; only photographs of an article in the city, never logos or AI images (decision #101) | done | `components/quests/MissionVisuals.tsx`, `lib/steps.ts`, `app/photos.py`, `app/details.py` | open "Story & mission" on a Tokyo card (e.g. Sensō-ji) |
| "I'm near…" + map | pick a landmark or tap the map; Discovery vs Active pins (react-leaflet + OSM tiles, tiles need internet) | done | `AnchorPicker.tsx`, `QuestMap.tsx` | map toggle in the header |
| Active missions | subquest checklist with an icon per step (ticks stay in the browser), Complete, Abandon (optional reason that can teach the learner) | done | `ActiveMissionCard.tsx` | accept a quest |
| Grounded quests and missions | the board looks the 5 prompt interests up on **Wikipedia** live (2 good searches per interest written once by a small call, articles' lead + relevant sections, parallel, time-budgeted, cached 7 days) and gives them to the quest writer as `[S#]` sources; each card states its **angle**, the specific real link between the place and the interest, with the sources that support it (invented ids dropped). The full mission is written by its own model setting (`LLM_MISSION_MODEL`, gemini-3.8-flash at reasoning low, DECISIONS #113) from those sources plus the place's own article: **specific facts (films, people, events, years) only when a source says them, cited**; the mission shows its **Sources** (links), notes link to theirs, Developer Mode lists the sources sent. Nothing is scripted: every lookup starts from the traveller's interests or the quest's place | done (G1; mock-tested, real run in G3) | `backend/app/research.py`, `board.py`, `details.py`, prompts `quest_batch.v5`, `quest_details.v3`, `research_queries.v1` | open "Story & mission" → Sources; `pytest tests/test_research.py` |
| Web sources and today's events | with `RESEARCH=web`: per interest a live **web search** (OpenRouter web plugin, Exa engine, 3 results, ~$0.007) adds specific facts with their page, and once a day a search for **public events happening today** in the city (5 results). Code keeps only facts and events whose URL the search really returned, and only events whose dates include today in the city's timezone and that have a venue (dates are never guessed). Events reach the quest writer as `[E#]`; a quest built on one shows a **Today** badge with the event page and its times ("check before going"). Cached per city, interest and day; a search that outlives the board's time budget serves the next board | done (G2; mock-tested, real run in G3) | `backend/app/research.py`, prompts `web_research.v1`, `events_today.v1`, `quest_batch.v6` | `RESEARCH=web` in `backend/.env`; `pytest tests/test_web_research.py` |
| Two-stage missions | the board shows **short cards** (`quest_batch.v3`: a 1–2 sentence hook, no mission); the **full mission** is written by a new call, `quest_details`, only when you open "Story & mission" or accept the quest: a lore paragraph (why this place fits your interests), the main mission, 3–5 sub-quests and 2–12 Field Notes. Stored as a `QUEST_DETAILS_WRITTEN` event (written once per quest; replay never calls the AI; a double tap or open-after-accept makes one call). The prompt forbids invented hours / prices / phone numbers / event dates and asks for hedged wording; the UI says "Written by the AI guide: check locally" | done (Phase 2 P4; real AI tested: ~8 s, ~$0.0005 per mission) | `backend/app/details.py`, `POST /quests/{id}/details`, `prompts/quest_details.v1.txt`, `QuestCard.tsx` | Quests tab → "Story & mission"; `pytest tests/test_details.py` |
| Field Notes | colour-coded LORE / HINT / SURVIVAL notes, as many as useful (2–12, written with the mission); SURVIVAL notes may carry a **phrase in the city's language with its romanisation and the English meaning** (中文 + pinyin in Taipei, 日本語 + romaji in Tokyo; kept only when all 3 parts are there); every note is marked AI-written; 👍 Helpful (kept in `helpful_counts`); Ask your guide (`field_note_answer.v2`, with the full mission as context) | done (real AI tested, P4) | `FieldNotesDrawer.tsx`, `/field-notes/*` | Active Missions → book button |
| Passport | stars, note, Save to my preferences, Pin → code-drawn wax-seal stamp; journal entry; Showcase | done | `components/passport/`, `CompleteDialog.tsx` | complete a mission |
| "How quickly should the app adapt to you?" | per trip, 3 levels Steady · Balanced · Quick = the `adaptability` setting (rigid / balanced / flexible): how much each answer changes the next suggestions. Learners read it from the trip (the bandit maps it to η and ν, `config.ETA` / `config.NU`); the placeholder ignores it. A `SETTING_CHANGE` event (decision #102; was a dropdown in Developer Mode → System) | done (UI); used once a learner reads it | `components/dna/AdaptabilitySlider.tsx`, `pages/TripDnaPage.tsx` | Trip DNA → "How quickly should the app adapt to you?" |
| Similar interests + themes | one entry point for every new interest: a **synonym** is merged into the existing one (the original keeps its name, the other is remembered as an alias), a **related** one becomes a suggestion "Because you like X", and every interest gets one of 8 cosmetic **themes** (LLM `bubble_relate`; a deterministic lexical fallback in mock mode). No embeddings yet (decision #62; task T16) | done (LLM part mock-only, prompt is a draft) | `backend/app/{bubbles,similarity,badges}.py` | Trip DNA → type "evening street markets" |
| Trips, one interest set | interests are the traveller's, not the trip's: a new trip (or switching back to one) gets the current set with everything learned; typing, Keep / Restore / drop and learner updates apply on every trip. Each trip keeps its city, settings, archetype and a snapshot of the DNA from when it was last used ("What this trip's DNA was") (decision #95, replaces the per-trip sets of #56/#57) | done | `backend/app/state.py` (`_carry_interests`), `components/dna/TripList.tsx` | Trip DNA → Create New Trip |
| Trip DNA | name, archetype (only on its button), pinned showcase, social battery, coloured theme sections (Keep / Restore / drop, "Because you like X", "N suggestions to review"), free-text Update DNA, create / load trips, a memory view of past trips | done (mock LLM) | `frontend/src/pages/TripDnaPage.tsx`, `components/dna/` | Trip DNA tab |
| Background suggestions | every 3rd answer (≥ 10 min apart) the guide adds up to 2 *suggested* interests | done (mock LLM) | `backend/app/suggest.py` | `BUBBLE_SUGGEST_MIN_MINUTES=0`, give 3 answers, open Trip DNA |
| Developer Mode | five tabs in plain language with a Simple / Technical switch: is the AI learning?, the board pipeline, Liking bars and Confidence meters, why candidates were removed, activity timeline, system status, cost, prompts; the learner switch first on Overview (decision #102), Undo, Reset | done | `frontend/src/components/dev/`, `backend/app/{routes_dev,explain}.py` | wrench icon; `GET /dev/telemetry` |
| "Why this quest?" + interest info | ⓘ on each card and pill explains in plain sentences where it came from, what the checks said and what the fit estimate means | done | `frontend/src/lib/explain.ts`, `components/quests/WhySheet.tsx`, `components/dna/BubbleInfoSheet.tsx` | ⓘ on a card or pill |
| Voice input (Trip DNA) | a mic button in the Trip DNA box: speech appears live in the box (after anything already typed), the user checks it and presses **Update DNA** as usual. Uses the browser's own speech recognition (no backend call, no key; Chrome/Edge send audio to the browser vendor's service); hidden where unsupported (Firefox). English (`en-US`) (decision #88) | done (Chrome/Edge/Safari) | `frontend/src/lib/speech.ts`, `pages/TripDnaPage.tsx` | Trip DNA → mic button (allow the microphone) |
| Voice elsewhere, photo upload, opening-hours checks | not built (Field Notes mic and "Add Photo" are hidden) | planned | | |
| Learning methods, evaluation harness | the next phase | planned | `backend/learners/`, `eval/` | the tasks above |

## API (Swagger at `/docs`)
`GET /state` · `POST /trips` · `POST /settings` (battery, adaptability, anchor, learner, city, display_name, add/remove constraint) · `POST /bubbles/{id}/{keep|restore|drop}` · `POST /dna/text` ·
`GET /board?refresh=&learner=` · `POST /feedback` (accept, decline) · `POST /undo` · `POST /missions/{id}/complete` · `POST /missions/{id}/abandon` · `POST /stamps/{id}/{pin|unpin}` ·
`POST /field-notes/{ask|helpful}` · `POST /archetype` · `GET /dev/telemetry` · `POST /dev/reset` · `GET /health`.

## Project layout
```
backend/app/        FastAPI app: models, state (events / replay / undo), signals, controls, selection, board, flows, verifier,
                    llm (+ mock_llm, prompts/), bubbles + similarity, suggest, pregen, badges, explain, routes_*.py
backend/learners/   the Learner contract (base.py), passthrough.py (placeholder), registry (__init__.py)
backend/tests/      644 pytest tests (+ fixtures/: mock quest banks, labelled bubble pairs, the test seed)
frontend/src/       React + Vite + Tailwind v4: pages/, components/{quests,passport,dna,dev,layout,ui}, lib/ (api, queries, explain, icons)
data/               cities/*.json (landmarks, viewbox), seed_state.json (a blank trip); runtime files are gitignored
docs/               see the index below
reference/lovable-poc/   READ-ONLY visual reference from the first prototype (its data and scripted "AI" are fake and were not copied)
eval/               stub: the hooks the evaluation harness will use
```

## Docs index
| File | What it is |
|---|---|
| `docs/SKELETON_BRIEFING.md` | the current state on one page: architecture, schemas, features, **the algorithms to implement with worked examples and test vectors**, what is left. Also written to be pasted into a Claude session to build an interactive explainer |
| `docs/HOW_TO_ADD_A_LEARNER.md` | the recipe and gotchas for a plug-in |
| `docs/LEARNING_METHODS.md` | the methods, formulas, test vectors and the task list |
| `docs/EVALUATION_PLAN.md` | personas, loop, metrics, budget, the small live test |
| `docs/SKELETON_SPEC.md` | the original spec (with amendment notes at the top where decisions changed it) |
| `docs/DECISIONS.md` | every design decision, numbered (append only) · `docs/OPEN_QUESTIONS.md` provisional choices and to-dos |
| `docs/PROMPTS.md` | index and review status of the 7 LLM prompts |
| `docs/PROJECT_OVERVIEW.md` · `docs/REFERENCES.md` | product, course context, deliverables · papers and verified citations |
| `docs/POC_NOTES.md` | text version of the first prototype's screenshots and comments |
| `docs/SETUP.md` | short onboarding checklist (the README is the full version) |
| `docs/ARCHITECTURE.md` | the system in Lecture 9 terms (agentic workflow, prompt chaining, routing, evaluator–optimizer; a learning agent with memory, reflection and human control), with a Mermaid diagram: for the report |
| `docs/LIVE_RUN_REPORT.md` | measured real-AI numbers (latency, cost, drops) from the smoke run, and the findings |
| `docs/LIVE_LEARNERS_REPORT.md` | every learner with the real AI: learning signal (simulated traveller), mission-quality checks, all cards, hand-written findings |
| `docs/LIVE_FIXES_REPORT.md` | the live check of DECISIONS #108–#110 (exploit spread, place checks, tailored v9 cards, gpt-4o-mini vs gpt-4.1-mini); full runs in `docs/live_runs/` |
| `docs/PHASE2_PLAN.md` · `docs/PHASE2_AUDIT.md` | Phase 2 (real AI, wildcard card, two-stage missions): the plan and the pre-flight audit of every AI call |
| `docs/SKELETON_PLAN.md` · `docs/BUBBLES_V2_PLAN.md` · `docs/NIGHT_REPORT.md` · `docs/KICKOFF_PROMPTS.md` | history of how the skeleton was built (read only if curious) |

## Going real (Phase 2: `docs/PHASE2_PLAN.md`; measured numbers in `docs/LIVE_RUN_REPORT.md`)
The key exists (in `backend/.env`, never committed). Real calls are capped by `LLM_BUDGET_USD` (default $5). Put the key in `backend/.env`, set `LLM_MOCK=0` (and `GEO_MOCK=0` for Nominatim; set `NOMINATIM_USER_AGENT` to a real contact: with `GEO_MOCK=1` only the city's landmark list resolves, so real quests at other places are dropped as "place not found"), then `cd backend && pytest -m live -s` (prints its cost) and look at `data/llm_usage.jsonl`. Real path: **tested** on 18 Nov 2026 (P2). Budget: US$80 course credit, target ≤ US$40.

## Known limits
- With real geocoding (`GEO_MOCK=0`) a fresh board took **36–65 s** in the smoke run: ~15–22 s of AI plus 18–43 s of Nominatim (≤ 1 request/s). Pre-generation hides it after the first board (served in ms). See `docs/LIVE_RUN_REPORT.md` for the findings (empty bubble ids in some batches, too-broad geocoding results).
- The OpenRouter path works, but one board takes about **15–17 s** with `gpt-4o-mini` even with short cards (P4 measured ~1,000 output tokens at ~65 tokens/s; a board that needs the retry takes ~25 s). Background pre-generation hides it after the first board; the full mission takes ~8 s on first open. All prompts are **drafts**; the offline similarity fallback cannot judge other languages (only the LLM can).
- Nominatim says a place exists and where, **not** its opening hours or prices. Taipei landmark coordinates were written from memory (not verified yet).
- The mock quest banks are hand-written (Taipei 54, Tokyo 68): after many refreshes quests repeat, and an interest no theme covers gets a generic quest ("A Taste of …").
- Fit estimates (when a learner provides them) are estimates, not calibrated probabilities, and are labelled so in the UI.
- With no learner nothing is learned: θ and v only change through explicit user controls.
- Single user, single process (the event log is guarded by an in-process lock); the log grows with every board and Undo replays it all. No authentication.
