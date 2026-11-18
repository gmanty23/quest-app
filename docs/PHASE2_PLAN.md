# Phase 2 plan: real AI, wildcard card, rich missions

> Branch `task/phase2-real-ai`. Approved 18 Nov 2026. One commit per milestone (P0–P5), and the user OKs each one before the next starts.

## Context
The skeleton has only ever run in mock mode, and now there is an OpenRouter key. Phase 2 makes the app work with the real model while staying safe for the budget. It also adds a 6th "wildcard" card per board and has the AI write rich missions in two stages: a short card first, the full mission on demand. Scope and rules come from the user's Phase 2 brief.

**Out of scope:** learners (only `passthrough`), the evaluation harness, deep prompt tuning, the discovery list, web search, a card redesign, and the Taipei data checks.

**Work happens on a branch, not on `master`:** `task/phase2-real-ai`, created from `master`. There is one commit per milestone, and I stop for the user's OK after each one. Merging to `master` is the user's call at the end. The first commit on the branch copies this plan to `docs/PHASE2_PLAN.md`, as the brief asks.

**Real API runs happen only in P2, P4 and P5.** Each one is announced first with what will run and its estimated cost. At gpt-4o-mini prices ($0.15 in / $0.60 out per 1M tokens), a 10-quest batch costs about $0.002 and a details call about $0.001. Each live test run should cost under $0.02, and the P5 smoke run under $0.05.

### User answers (recorded in DECISIONS.md during P1/P3/P4)
- **Over budget:** user-facing calls return a friendly error that names the limit and how to raise it, and the UI shows it. Background calls (the suggester and pre-generation) skip silently. There is never a mock fallback in real mode.
- **Wildcard declined as "not interested":** the bubble is created as `suggested` (origin `wildcard_probe`) and the learner gets y = 0 for it. The bubble is put **on hold**: prompt-bubble selection does not pick it as a probe until a learner update, Keep, Restore or re-typing touches it.
- **Fallback model:** `openai/gpt-4.1-mini` ($0.40 / $1.60 per 1M tokens, structured outputs supported), which has the same strict json_schema behaviour as the primary. This was checked in P0 against OpenRouter's public model list, see `docs/PHASE2_AUDIT.md` §3. The old fallback, `anthropic/claude-haiku-5.5`, turned out to be a valid id with a correct price; it is replaced by user choice.
- **Details trigger:** the card shows the hook. Tapping "Story & mission" or accepting calls `quest_details` once. The result is stored as an event and cached by quest id.

## Key findings from exploration
- **Lock:** `routes_board.get_board` holds `store.lock` around `build_board`. Other routes do the same: `/dna/text`, `/complete`, `/field-notes/ask`, `/archetype`, `record_feedback`'s `decline_reason` call, and `suggest.maybe_suggest`. With real calls, one slow call blocks the whole app.
- **Timeout:** `llm._get_client` (`llm.py:267`) sets no `timeout` and no `max_retries`. The SDK defaults are about 600 s and 2 hidden retries.
- **Error logging:** validation errors are logged only as "invalid output", without the details.
- **Cost:** cost comes only from the `LLM_PRICES` table (`config.py:87`), and an unknown model costs $0.
- **Schemas:** `strict_schema()` (`llm.py:95`) already produces strict-compatible schemas. Several counts exist only in prompts (8 quests, 3 subquests, 3 notes), so nothing checks them.
- **Current wildcard:** `board.to_candidates` (`board.py:55-87`) turns a `wildcard_tag` into a one-off probe bubble.
  - It bypasses `register_bubbles`, which contradicts DECISIONS #62.
  - Its `BUBBLE_EXTRACTED` event is emitted together with `BOARD_SHOWN` and cannot be undone.
  - Decisions #41 and #51 describe this behaviour.
- **Existing retry:** `prepare_board` (`board.py:166-189`) already has one retry, but it asks for a whole new batch and gives no feedback.
- **Test settings leak:** `conftest.py` forces `LLM_MOCK`, `GEO_MOCK` and the key, but `.env` still leaks `LLM_MODEL`, `LLM_FALLBACK_MODEL`, `PREGEN` and `BUBBLE_SUGGEST_*` into tests.
- **Dev Mode spend:** Developer Mode already shows spend (`routes_dev.Telemetry.llm_spend`, `SystemTab.tsx`, `OverviewTab.tsx`).

---

## P0: real-call audit (read-only) → `docs/PHASE2_AUDIT.md`
- For each of the 7 calls, record:
  - its call site
  - its schema, as printed by `strict_schema`
  - its prompt version
  - what the mock hides: integer enums, counts that are not enforced, fallback behaviour, lock holding, timeouts, the unknown-model price, and the `.env` leak into tests
- Check OpenRouter's public model list for the primary and fallback ids, their prices, and `structured_outputs`/`response_format` support. This needs no key. Record the chosen fallback.
- Deliverable: the audit doc plus `docs/PHASE2_PLAN.md`. There are no code changes. One commit.

## P1: budget guard + live test harness (no real calls)
- **`backend/app/config.py`**
  - Add `llm_budget_usd: float = 5.0`, `llm_timeout_s` (45 s for `quest_batch`/`quest_details`, 25 s for the rest), `live_min_remaining_usd = 0.5`, and the corrected fallback model and prices.
  - Update `.env.example` to match. It is at the repo root.
- **`backend/app/llm.py`**
  - **`BudgetGuard`:** reads the total `cost_usd` from `llm_usage.jsonl` once, keeps a running total in memory under a small lock, and checks before every real attempt.
    - When over budget it raises `LLMBudgetError`, with the message "LLM budget of $5.00 reached; raise LLM_BUDGET_USD in backend/.env".
    - Mock calls are never blocked.
    - `/dev/reset` must not reset spend: either keep `llm_usage.jsonl` or sum it together with the archived usage files (check what reset does today).
  - **Cost:**
    - Send `extra_body.usage={"include": true}` and use OpenRouter's `usage.cost` when it is present.
    - Otherwise compute it from the price table.
    - An unknown model gets a warning in the log row and a conservative default price, never $0.
- **Routes (`_llm_guard`):** map `LLMBudgetError` to an HTTP 402/503 with `detail.code="llm_budget"`. The frontend shows the message as a toast or banner. Background tasks catch it and skip.
- **Developer Mode:**
  - `Telemetry` gets `budget_usd`, `spent_usd` and `remaining_usd`.
  - `SystemTab` and `OverviewTab` show "spent $X of $Y", with a bar.
  - Run `npm run gen:api` after the backend change.
- **Tests:**
  - `conftest.py` also pins `LLM_MODEL`, `LLM_FALLBACK_MODEL`, `PREGEN`, `BUBBLE_SUGGEST_*`, `DEFAULT_LEARNER` and `LLM_BUDGET_USD`, so `.env` can no longer leak into tests.
  - `pytest.ini` registers the `live` marker with `addopts = -m "not live"`.
  - New `tests/live/conftest.py`:
    - A fixture removes the mock overrides so settings come from `backend/.env` and the code never reads the file itself.
    - It points usage logging at the **real** `data/llm_usage.jsonl`, so spend accumulates.
    - It skips the run if remaining budget < `live_min_remaining_usd`.
    - At session end it prints the run's total cost.
    - The live test bodies themselves come in P2/P4.
- **New unit tests (FakeClient):** budget blocks a call; budget is read from the file; reported cost beats the price table; an unknown model is not $0; background tasks skip over budget; the route returns `llm_budget`; tests ignore `.env` model overrides.
- **Docs:** README rows (budget guard, live tests) and DECISIONS (budget guard, over-budget behaviour).

## P2: real calls fixed + retry with feedback (first real calls)
- **Client:**
  - Set `OpenAI(..., timeout=per-call, max_retries=0)`, because we own the retries.
  - Log the full Pydantic or JSON error, cut short, in `llm_usage.jsonl` (`error`, `retry_reason`).
- **Validation retry with feedback (`llm.py`):**
  - Flow per call: primary attempt → on invalid JSON or Pydantic error, one retry **on the same model**, with a follow-up message containing the bad output and the validation errors ("field X: …; return the full corrected JSON") → then the fallback model → then `fallback_output()`.
  - Each step is logged with its `attempt` and `retry_reason`.
  - Count rules move into Pydantic validators: subquests 2–5, field notes 2–12, extracted bubbles ≤ 5, and so on. `strict_schema` strips `minItems`/`maxItems`, so the provider never rejects the schema and the code still enforces the counts.
- **Funnel retry with feedback (`board.py`):**
  - Replace the whole-batch retry with a targeted one.
  - After the first verify, compute the shortfall per role (exploit 3, probe 2, wildcard 1 once P3 lands).
  - If there is a shortfall, render a new `quest_retry.v2.txt` prompt. It lists each drop with its plain reason (e.g. "place not found 'X'", "social level 3 > battery 2", "place already seen") and asks for **only** the missing count per role.
  - The retry candidates go through the same funnel. The audit rows get `attempt: 1|2`.
  - The retry is logged and shown in the Developer Mode pipeline ("retry asked for 2 probe quests").
- **Lock fix:** routes that call the LLM snapshot state under the lock, call the LLM without it, and re-take the lock to emit events.
  - `get_board` reuses the existing `prepare_board`/`commit_board`, with a fingerprint re-check.
  - `/dna/text`, `/field-notes/ask`, `/archetype`, `/complete`, `decline_reason` and `maybe_suggest` follow the same pattern.
  - This keeps concurrent requests responsive.
- **Live fixes:** run each call for real once, then fix what breaks: schema or prompt mismatches, wrong types, providers rejecting parameters.
- **Live tests (`tests/live/`, `pytest -m live`):** one board (`quest_batch` + funnel), one `decline_reason`, one `field_note_answer`, one `bubble_extract` (+ `bubble_relate`). The `quest_details` live test is added in P4.
- **Tests:** a FakeClient returning invalid output, then valid → the retry message contains the errors; a funnel shortfall → the retry prompt lists the drops and asks only for the missing roles; no lock is held during the LLM call (the fake client tries to take the lock from another thread).
- **Docs:** the prompt file, PROMPTS.md, README ("Going real", live tests), DECISIONS (retry policy, timeouts, lock).
- **Real-run estimate:** a few live test runs, about $0.01–0.03 in total.

## P3: wildcard card (6 = 3 exploit + 2 probe + 1 wildcard)
- **Models and config:**
  - `Card.role` and `Candidate.llm_role` gain `"wildcard"`.
  - `Candidate` gains `new_tag: str | None`.
  - Config: `N_CANDIDATES = 10` (5/3/2), `BOARD_WILDCARD = 1`, `BOARD_SIZE_TOTAL = 6`. `BOARD_SIZE = 5` stays as the learner contract.
  - The `Learner` signatures are unchanged. The `base.py` docstring and `HOW_TO_ADD_A_LEARNER.md` gain the note "learners pick 3 + 2; the skeleton appends the wildcard after `select`; learners never see wildcard candidates".
- **Probes:** `to_candidates` no longer turns a `wildcard_tag` into a probe bubble. Probes use existing bubbles only. Decisions #41 and #51 are superseded.
- **Bubble hold (user answer):**
  - `Bubble` gains `probe_hold: bool = False`.
  - The reducer sets it when a `BUBBLE_EXTRACTED` event has `source="wildcard_decline"`.
  - It clears it on `LEARNER_UPDATE` touching the bubble, Keep, Restore and re-typing.
  - `select_prompt_bubbles` skips held bubbles as probes.
- **Prompt (`quest_batch.v2.txt`):**
  - It asks for 10 quests (5 exploit, 3 probe, 2 wildcard) with short card fields.
  - Wildcards use no `used_bubble_ids` and carry exactly one `new_tag`.
  - It lists the existing, avoided and dropped interest names and places that must not be used.
  - It names 2 **target themes** chosen in code. They rotate over the 8 themes, avoiding the themes of recent wildcards (from the event log) and the trip's dominant themes.
  - **Extension point:** `wildcard_ideas(trip, city, rng) -> list[str]` in a new `backend/app/wildcard.py`. It returns `[]` today (the model's own knowledge). Later a teammate can plug in a discovery list or web search there, and any ideas it returns are injected into the prompt.
- **Verifier business rules for wildcards:**
  - 0 bubble ids and a non-empty `new_tag`.
  - The tag must not match an existing, avoided or dropped bubble, by slug or by `similarity.is_same`. This is a lexical check, with no LLM call per board.
  - It then goes through the same hard filters, geocoding and distance stages.
  - Audit rows gain a `role` field.
- **Assembly (`prepare_board`):**
  - Split survivors into learner candidates and wildcard candidates.
  - `learner.score`/`select` see only the former.
  - Pick the wildcard with a separate seeded rng, `default_rng([seed, counter, 7])`, so the learner's `hist.rng` stream is unchanged.
  - If no wildcard survives, ask for 1 more through the P2 targeted retry. If that also fails, the board has 5 cards, with an audit note "no wildcard survived".
  - `BOARD_SHOWN` stores the wildcard card. Nothing creates a bubble at board time, so the old `source="wildcard"` emission is removed. The reducer keeps legacy events replayable.
  - The candidate pool file marks wildcard candidates.
- **Feedback (`flows.record_feedback`):**
  - If the card's role is wildcard and it is accepted, or declined as "not interested" (including a custom reason classified as TASTE_DISLIKE):
    1. Run `bubbles.judge` on `new_tag`, without emitting anything. A "same" verdict means using the existing bubble's id; otherwise use the new slug.
    2. Emit `FEEDBACK` with `bubble_ids=[id]`.
    3. Unless "same", emit `BUBBLE_EXTRACTED` (suggested, origin `wildcard_probe`, `source="wildcard"` for an accept or `"wildcard_decline"` for a decline) with `caused_by=fb.id`. This goes through a `register_bubbles(..., caused_by=)` parameter, keeping one entry point (#62).
    4. Call `learner.update`.
  - Situational declines: constraints only, no bubble, and the `FEEDBACK` keeps `bubble_ids=[]` with `y=None`.
  - Undo of the feedback skips the caused bubble through `caused_by`. A test proves `replay == live`.
  - Accepting a wildcard still emits `MISSION_ACCEPTED`.
  - A declined tag is never proposed again as a wildcard, because it now exists as a bubble and the verifier excludes it.
- **Mock:**
  - `mock_llm._quest_batch` produces 5/3/2. Wildcards come from the bank's `wildcards` themes as `new_tag`s, skipping names that already exist or were dropped.
  - Update the fixtures and the `helpers.py` contexts.
- **Frontend:**
  - `QuestCard` gets a distinct wildcard style and the label "Something new". Its why text reads "Testing a new idea: <tag>".
  - The map pin gets the same style.
  - `lib/explain.ts` gets the role text, the glossary entry "3 favourites + 2 to test + 1 new idea", and the `WhySheet` copy.
  - Developer Mode `BoardTab` shows the role per audit row. The `OverviewTab` pipeline shows the wildcard.
  - Run `npm run gen:api`.
- **Tests:**
  - Update everything that hard-codes 5 cards, 3+2 or 8 candidates (the list from exploration: `test_config`, `test_board_e2e`, `test_select_exploit_probe` (unchanged: the helper is still 3+2), `test_dev`, `test_explain`, `test_llm_mock`, `test_register_bubbles` wildcard section, and frontend `pages.test.tsx` / `fixtures.ts` / `QuestCard.test.tsx` / `explain.test.ts` / `DevDrawer.test.tsx`).
  - New tests:
    - the 6-card board, with the wildcard last
    - the learner never sees wildcards
    - probes use existing bubbles only
    - wildcard tag dedup (existing, avoided, dropped, synonym)
    - the wildcard pick is reproducible with the seed
    - the 5-card fallback with its audit note
    - accept → a bubble with origin `wildcard_probe` + update with that id
    - not interested → bubble + y=0 + `probe_hold` + not chosen as a probe
    - situational → no bubble
    - Undo removes the created bubble
    - replay equality
    - "same" verdict → uses the existing id
- **Docs:** DECISIONS (#3 updated: 6 cards; supersede #41/#51; wildcard feedback rules; the hold), README, HOW_TO_ADD_A_LEARNER, and the briefing note.

## P4: two-stage missions + rich Field Notes
- **Stage 1:** `RawQuest` v2 has `title, place_query, neighborhood, used_bubble_ids, new_tag, role, hook (1–2 sentences), indoor, social_level, cost_tier, badge_motto`. It has no mission, subquests or notes. `Candidate` gains `hook`; `main_mission`, `subquests` and `field_notes` default to empty. This also lowers the cost of `quest_batch`.
- **Stage 2:** a new call, `quest_details` (`prompts/quest_details.v2.txt`, temperature 0.7).
  - Inputs: the quest's card fields, the names of its bubbles (or the wildcard's `new_tag`), the city, helpful counts, the social battery and nearby context (neighbourhood).
  - Output `QuestDetails`:
    - `lore` (one vivid paragraph explaining why this place fits these bubbles)
    - `main_mission`
    - `subquests` (2–5)
    - `field_notes` (2–12, each LORE/HINT/SURVIVAL)
    - Optional `phrases` inside a SURVIVAL note: Traditional Chinese, pinyin and English. This is modelled as structured note fields `phrase_zh`, `phrase_pinyin` and `phrase_en`, nullable, so the UI can render them cleanly.
  - The prompt forbids invented specifics (opening hours, prices, phone numbers, event dates) and requires hedged wording ("often", "check locally").
- **Storage:**
  - A new event, `QUEST_DETAILS_WRITTEN {quest_id, details, prompt_version, model, cost_usd}`, brings the count to 19 events.
  - The reducer stores it in `state.quest_details[quest_id]`. Replay never calls the AI, and a test proves it.
  - The event is not undoable and does not change the pregen fingerprint.
  - New route: `POST /quests/{quest_id}/details`.
    - It returns the cached details if they exist.
    - Otherwise it snapshots the candidate, calls the LLM outside the lock, and emits the event.
    - It guards against duplicates: a per-quest in-flight lock, so a double tap makes one call.
  - Accepting a quest calls it if no details exist yet. This happens in a background task after `/feedback`, so the accept stays fast.
  - It returns 503 or `llm_budget` with a friendly message on failure, and the card still shows the hook.
- **Field Notes Q&A:** `field_note_answer.v2` uses the details (lore and mission) as context when they exist. It is real AI, with the same truthfulness rule.
- **Frontend:**
  - `QuestCard`: the hook, plus a "Story & mission" button. Tapping it fetches the details, shows a loading skeleton, then renders the lore, the mission and the subquests.
  - `ActiveMissionCard` and `FieldNotesDrawer` render the details. Each note gets an "AI-written: check locally" label, and phrases appear as small zh / pinyin / en rows.
  - `helpful_counts` keys are unchanged.
- **Mock:** `mock_llm._quest_details` builds the details from the bank template: a lore line plus the existing notes plus a variable number of extra notes, deterministic per quest id. Bank templates gain a `hook`. `quest_batch` mock returns stage-1 fields only.
- **Tests:**
  - details cached (a second call makes no LLM call)
  - the event is replayed without the AI (patch the LLM to raise during replay)
  - accept triggers details once
  - double tap → one call
  - the notes count is validated (2–12)
  - the truthfulness clause is present in the rendered prompt
  - the frontend loading and AI-written label
  - a live `quest_details` test
- **Docs:** PROMPTS.md (`quest_batch.v2`, `quest_retry.v2`, `quest_details.v2`, `field_note_answer.v2`; the v1 files are kept), DECISIONS (two-stage generation, the details trigger), README.
- **Real-run estimate:** about 5 details calls plus live tests, under $0.02.

## P5: smoke run + docs
- **`backend/scripts/live_smoke.py`:** placed next to the existing `backend/scripts/` so it runs with the same import path. `scripts/live_smoke.py` at the repo root would just forward to it.
  - Uses a temporary `DATA_DIR`, copying the seed, while usage goes to the real `llm_usage.jsonl` so the budget counts.
  - Generates N boards (default 3) for the demo city and opens details for one quest.
  - Prints and writes `docs/LIVE_RUN_REPORT.md`: cards per board and per role, drops per funnel stage, retries, latency per step (LLM, geocode, total board, details), tokens and cost per call type, cost per board, and budget remaining.
  - Includes no secrets, no key and no `.env` values except the model ids.
  - Refuses to start if the remaining budget is under the threshold.
- **Pre-generation:** measure it once in the report (a board prepared in the background, then served instantly on Refresh).
- **`docs/ARCHITECTURE.md`**, in Lecture 9 vocabulary:
  - It is an agentic workflow, not an autonomous agent: prompt chaining, routing, and a verify-and-retry loop that works like an evaluator–optimizer.
  - Seen as a whole, it is a learning agent in Russell & Norvig's sense: the PEAS framing, with the learner plug-in as the learning element.
  - Memory: long-term (event log and bubbles), working (the prompt with K bubbles), external (the geocoder, and later the discovery list).
  - Reflection: retry with feedback.
  - Human in the loop: Undo, Keep/Restore/Drop, decline reasons, Developer Mode.
  - Why not multiple agents: cost, latency, tightly linked steps.
  - One Mermaid diagram.
- **Final doc pass:** README (every new or changed feature, with status; live tests; smoke script; budget), CLAUDE.md commands (`pytest -m live`, the smoke script, `LLM_BUDGET_USD`), and SKELETON_BRIEFING "what is left" notes.
- **Real-run estimate:** 3 boards plus 1 details call, about $0.01–0.03.

## Verification (every milestone)
- `cd backend && pytest -q`: all green, with no network and mock forced.
- `cd frontend && npm test && npm run build`.
- After a backend route or model change, run `npm run gen:api` and confirm the generated types compile.
- Click-test in the browser in mock mode.
- P2/P4/P5 only, after announcing the cost:
  - `pytest -m live -s` (prints the cost)
  - `python scripts/live_smoke.py`
  - one manual real-mode session: board → Story & mission → accept → Field Notes question → decline the wildcard → Undo

## Critical files
- **Backend app:**
  - `backend/app/llm.py`, `config.py`, `llm_schemas.py`, `mock_llm.py`
  - `board.py`, `verifier.py`, `selection.py`, `flows.py`, `bubbles.py`
  - `models.py`, `state.py`
  - `routes_board.py`, `routes_flows.py`, `routes_dev.py`, `pregen.py`, `suggest.py`
  - new: `wildcard.py`
- **Prompts, learner docs, scripts:**
  - `backend/app/prompts/*.v2.txt`
  - `backend/learners/base.py` (docstring only)
  - `backend/scripts/live_smoke.py`
- **Tests:** `backend/tests/conftest.py`, `pytest.ini`, `tests/live/`, and the mock banks in `tests/fixtures/`
- **Frontend:** `frontend/src/components/quests/{QuestCard,ActiveMissionCard,FieldNotesDrawer,WhySheet}.tsx`, `components/dev/{SystemTab,OverviewTab,BoardTab}.tsx`, `lib/explain.ts`, `lib/api.ts`, `pages/QuestsPage.tsx`
- **Docs:** `PHASE2_PLAN.md`, `PHASE2_AUDIT.md`, `ARCHITECTURE.md`, `LIVE_RUN_REPORT.md`, `DECISIONS.md`, `PROMPTS.md`, `HOW_TO_ADD_A_LEARNER.md`, `README.md`, `CLAUDE.md`
