# Phase 2, P0: real-call audit (read-only)

> Written 18 Nov 2026 on branch `task/phase2-real-ai`, before any real OpenRouter call. Plan: `docs/PHASE2_PLAN.md`.
> No code was changed for this audit. Model facts come from OpenRouter's public `GET /api/v1/models` list, which needs no key, fetched the same day.

## 1. How a call is made today (`backend/app/llm.py`)

| Aspect | Today | Risk with real calls | Fixed in |
|---|---|---|---|
| Entry point | `LLMService.call(call_type, variables, context)` renders `prompts/<call>.v1.txt`; then mock, or `LLMConfigError` if there is no key, or `_real_call` | — | — |
| Client | `OpenAI(base_url=openrouter, api_key=…)`, built lazily, one per `LLMService` (routes create one per request) | **No `timeout`** (SDK default is about 600 s) and **`max_retries` left at the SDK default of 2**, so each "attempt" can hide 3 HTTP requests and a 10-minute hang | P2 |
| Request | one user message, the per-call temperature, `response_format = json_schema strict` from `strict_schema()`, `extra_body.provider.require_parameters = true` | OK for the OpenAI models (see §3); no `max_tokens` cap | P2 (`max_tokens` per call) |
| Retry | primary model once, then the fallback model once, then `fallback_output()` | The retry never tells the model what was wrong; validation errors are logged only as `"<Type>: invalid output"` | P2 |
| Cost | `cost_usd()` from `config.LLM_PRICES`; **an unknown model costs $0.0**; OpenRouter's own `usage.cost` is ignored | Budget could be under-counted silently | P1 |
| Budget | none | Unbounded spend | P1 |
| Usage log | `data/llm_usage.jsonl`, one row per attempt: `t, call_type, model, prompt_version, prompt_tokens, completion_tokens, cost_usd, latency_s, ok, attempt[, error]` | Survives `/dev/reset`, which archives only `events.jsonl`, so spend stays cumulative ✔ | — |

## 2. The seven calls

All prompts are `v1`, DRAFT, and "last reviewed: never". The schemas are built by `strict_schema()`: titles and defaults are stripped, every object has `additionalProperties: false` and lists all its properties in `required`. A test (`tests/test_llm_schemas.py`) checks this for all 7 calls.

| Call | Temp | Call site(s) | Output model (`llm_schemas.py`) | Schema features sent | Fallback when both models fail |
|---|---|---|---|---|---|
| `quest_batch` | 0.7 | `board.prepare_board` (`board.py:177`), up to 2 per board | `QuestBatch{quests: RawQuest[]}` | `$defs`/`$ref`, string enums, **integer enum** `social_level ∈ {1,2,3}`, `anyOf[string,null]` (`wildcard_tag`) | empty batch; the board shows what survived, plus a note |
| `bubble_extract` | 0 | `/dna/text` (`routes_flows.py:55`), passport note in `/complete` (`:101`) | `BubbleExtract{bubbles: {merge_id?, new_tag?, avoid}[]}` | `$defs`, nullable strings | no bubbles |
| `decline_reason` | 0 | `flows.classify_custom` (custom decline / abandon text) | `DeclineReason{parts: {kind, constraint?, avoid_theme?, text}[]}` | `$defs`, nullable enum (`anyOf[enum,null]`) | SITUATIONAL soft constraint (y = null) |
| `field_note_answer` | 0.7 | `/field-notes/ask` (`routes_flows.py:165`) | `FieldNoteAnswer{category, title, answer, extracted_bubble?}` | enum, nullable string | "No answer right now" → the route returns **503** |
| `archetype` | 0.7 | `/archetype` (`routes_flows.py:207`) | `ArchetypeOut{title, bio}` | plain | keeps the current archetype or a default |
| `bubble_suggest` | 0.7 | background `suggest.maybe_suggest` (`suggest.py:60`) | `BubbleSuggest{bubbles: {tag, reason}[]}` | `$defs` | nothing suggested |
| `bubble_relate` | 0 | `bubbles.judge` (every `register_bubbles` path) and `board.to_candidates` (today's wildcard) | `BubbleRelate{items: {tag, relation, same_as?, related_to[], theme, reason}[]}` | `$defs`, enums, nullable string | the deterministic lexical `similarity.relate` |

**Will the provider reject a schema?** No. OpenAI strict structured outputs accept `$defs`/`$ref`, `anyOf` with `null`, and string and integer `enum`s, and nothing unsupported is sent: no `minItems`/`maxItems`, `pattern`, `format`, numeric bounds or free-form objects. The integer enum is the one unusual feature, and the first live `quest_batch` in P2 confirms it.

## 3. Models (OpenRouter public list, 18 Nov 2026)

| Model id | $ in / 1M | $ out / 1M | `structured_outputs` | `response_format` | Role |
|---|---|---|---|---|---|
| `openai/gpt-4o-mini` | 0.15 | 0.60 | ✔ | ✔ | **primary** (unchanged, DECISIONS #12) |
| `openai/gpt-4.1-mini` | 0.40 | 1.60 | ✔ | ✔ | **new fallback** (user choice: same strict-schema behaviour as the primary) |
| `anthropic/claude-haiku-5.5` | 0.10 | 0.50 | ✔ | ✔ | old fallback: the id **exists** and its price matches `LLM_PRICES`; replaced by the user's choice anyway |

Correction to the exploration notes: the old fallback id and price were valid, not wrong. The price table only needs a `gpt-4.1-mini` row.

## 4. What the mock hides

1. **Counts are only in prompts.** Nothing checks exactly 8 quests, 3 subquests, 3 notes (one per type), ≤ 5 extracted bubbles, ≤ 2 suggestions or ≤ 2 `related_to` (the last two are sliced in code). The mock always returns the right counts. A real model may not. → P2: Pydantic validators plus retry with feedback. The prompt keeps the targets; the code enforces the bounds.
2. **Wrong bubble ids or roles.** The mock always uses ids from the prompt pool. A real model can invent ids or mix roles; `verifier.business_checks` drops those quests, but nobody tells the model why. → P2: targeted retry with feedback.
3. **Geocoding.** The mock picks `place_query` from the landmark list, so geocoding always succeeds. Real place names go to Nominatim (`GEO_MOCK=0`) or to the landmark fallback, so "place not found" drops will appear. → measured in P5; the retry message names them.
4. **Latency and locking.** Mock calls take milliseconds. These routes hold `store.lock` (an `RLock`) during the LLM call, so one slow call blocks every other request:
   - `GET /board` (`routes_board.py:38`, around `build_board`)
   - `/dna/text` (`routes_flows.py:51`)
   - `/complete` (`:94`)
   - `/field-notes/ask` (`:159`)
   - `/archetype` (`:200`)
   - `record_feedback` → `decline_reason` (`flows.py:39`)
   - `suggest.maybe_suggest` (`suggest.py:53`)
   
   → P2: snapshot under the lock, call without it, then emit under it.
5. **Background workers.** `maybe_suggest` and `pregenerate` run in Starlette's threadpool after `/feedback`, `/complete` and `/abandon`. In real mode each answer can therefore trigger a `quest_batch` (or two) in the background, even if the traveller never presses Refresh. That cost is acceptable (about $0.002 per board), but it counts against the budget. → P1: background calls skip silently when over budget.
6. **Errors are invisible.** Validation errors are logged as "invalid output" with no field detail, so prompt problems can't be diagnosed from the log. → P2.
7. **Test isolation.** `tests/conftest.py` forces `LLM_MOCK=1`, `GEO_MOCK=1`, an empty key, `DATA_DIR`, `CITY` and `SEED`. Other settings are still read from `backend/.env`: `LLM_MODEL`, `LLM_FALLBACK_MODEL`, `PREGEN`, `BUBBLE_SUGGEST_*`, `DEFAULT_LEARNER`, `NOMINATIM_USER_AGENT`. `tests/test_llm_retry.py` asserts the default model names, so a model change in `.env` breaks tests. → P1: pin them in conftest.
8. **Today's wildcard.** `board.to_candidates` creates the wildcard bubble outside `register_bubbles`, contradicting DECISIONS #62. Its `BUBBLE_EXTRACTED` is emitted next to `BOARD_SHOWN`, so Undo cannot remove it. Wildcard quests skipped as synonyms leave **no audit row**. → replaced in P3.
9. **Fallback outputs look like answers.** In real mode, a failed `quest_batch` silently yields an empty or short board, and a failed `decline_reason` silently becomes a situational constraint. That is acceptable, but the audit and log must show it. P2 logs the reason, and the board note already mentions it.

## 5. Cost model used for the estimates

At gpt-4o-mini prices, with token counts estimated from the current templates and mock outputs:

| Call | ~prompt tokens | ~output tokens | ~$ per call |
|---|---|---|---|
| `quest_batch` v1 (8 full quests) | 1,500 | 3,000 | 0.0020 |
| `quest_batch` v2 (10 short cards, P4) | 1,800 | 1,500 | 0.0012 |
| `quest_details` (P4) | 800 | 1,500 | 0.0010 |
| classification calls (`decline_reason`, `bubble_relate`, `bubble_extract`) | 400–800 | 100–300 | 0.0002 |
| `field_note_answer`, `archetype`, `bubble_suggest` | 500 | 200 | 0.0002 |

A board in real mode therefore costs about $0.002–0.005 including the retry, and the $5 budget covers more than 1,000 boards. These are estimates; P5 replaces them with measured numbers in `docs/LIVE_RUN_REPORT.md`.
