# Live model A/B: who writes the cards and the full missions (23 Nov 2026)

**Goal:** test whether a stronger model writes more attractive, tailored quests for both LLM calls that write them:
the board cards (`LLM_MODEL`, `quest_batch`) and the full mission opened from a card (`LLM_MISSION_MODEL`,
`quest_details`).

**Setup:** each run uses the bandit learner, 2 boards and 2 full missions (harvest), the `specific` traveller (Edward Yang
films, *Detention*, Jimmy Liao, colonial architecture…) and seed 7, with real geocoding (Photon was up) and the same
prompts (`quest_batch.v9`, `quest_details.v4`). The cards and full mission come from the same model in each run, except
the baseline (gpt-4.1-mini cards + gpt-4.1 missions, the current recommendation). Each run's cards are in
`docs/live_runs/models-<run>.md`; its missions are in `data/live_harvest/taipei-20261123-{1356,1401,1407,1411}.json`.
Two runs of two boards each is a small sample: the numbers show direction, not proof.

**Total cost: $0.48**, over the $0.40 cap announced beforehand. The first Claude runs were void (see the bug below), and
re-running Sonnet cost $0.33 on its own. I only checked the cap between runs, not during one.

## Bug found and fixed: Claude never actually ran
Claude 5.x models on OpenRouter do not accept `temperature`. We send `require_parameters: true`, so OpenRouter answered
**404 "No endpoints found"** to every Claude call, and each one fell back silently to gpt-4.1-mini. Neither the app nor
the report flags this. The fix in `app/llm.py` (`takes_temperature`, tested) drops `temperature` for those models. The
Claude runs were then re-run.

## Results

| run | cards: generic titles | cards at headline sights | cards citing a source | $ per board (cards) | card call latency | $ per full mission | mission latency |
|---|---|---|---|---|---|---|---|
| gpt-4.1-mini / gpt-4.1 (baseline) | 8% | 75% | 83% | **$0.005** | 14 s | $0.012 | 8 s |
| claude-haiku-5.5 | 25% | 67% | 83% | ~$0.005* | 21–28 s | **$0.002** | 15–18 s |
| gemini-3.8-flash | **0%** | **25%** | 67% | $0.017–0.029 | 34–48 s | $0.009 | 20 s |
| claude-sonnet-5.5 | 8% | 75% | 83% | **$0.08–0.19** | 34–47 s | $0.022–0.034 | 11–21 s |

\* Both Claude models used up the 6 000-token output cap (`quest_batch.max_tokens`) on every first try and returned cut-off
JSON. Haiku was saved by a retry or the gpt-4.1-mini fallback every time; Sonnet was saved by a repair on board 1, and
board 2's cards are gpt-4.1-mini's. So the Claude card rows are partly gpt-4.1-mini's writing.

### Cards (the eye-catching part)
- **gemini-3.8-flash writes the best cards.** It has no "Explore/Visit X" titles and only 3 of 12 cards at the famous
  sights. It picks the lesser-known places the v9 prompt asks for: Kishu An's 1917 tatami pavilion, Yongle Fabric
  Market's second floor for *Taipei Story*, the Railway Department Park's timber trusses, Machangding for *Detention*, and
  the Junjianyan ridge. The hooks are concrete and sensory ("remove your shoes and step onto the polished timber
  floorboards"). Its links are honest ("the historical dread that shaped *Detention*") rather than invented ("filmed
  here"). The drawbacks: cards cost 4–6× more, the card call takes 34–48 s (the next board is pre-generated in the
  background, but the first board waits), research sources are cited less often, and `research_queries` returned cut-off
  JSON twice (fixed by the repair retry).
- **claude-sonnet-5.5 board 1 (really Sonnet):** good and very honest writing ("the 28 February 1947 incident that the
  game's martial-law world grows out of"), with crisp titles ("Queue for the oyster omelette at Ningxia"). But it costs
  ~$0.08 per attempt, hit the token cap, and still sent 75% of cards to the headline sights. **Not viable for cards.**
- **claude-haiku-5.5:** the cheapest, but it hit the token cap on every card batch, so it is not usable as configured.
  The cards it did write are similar to gpt-4.1-mini's.
- **gpt-4.1-mini:** still solid and cheap, but conventional (75% headline sights). It also makes stretched claims:
  "Jianguo High School, the real-life site inspiring *Detention*" is invented.

### Full missions
- **gemini-3.8-flash** writes the richest missions at a lower price than gpt-4.1. The lore is concrete (Kishu An's
  joinery, Ah-lung's cloth trade at Yongle Market) and the steps are physical and specific.
- **Claude (Haiku and Sonnet)** are the most honest. When a card's claim is not backed by the sources, the mission says
  so and turns it into a "judge for yourself" quest ("my sources don't confirm it"). That is safe, but it reads less
  attractively, and it shows the weak point is the card writer, not the mission writer. Haiku is the cheapest by far
  ($0.002 per mission).
- **gpt-4.1** is fluent but repeats the card's claim as fact (Jianguo High School "was the real-life inspiration").

## Recommendation (not applied: the owner decides)
1. **Cards: gemini-3.8-flash** if ~$0.02 per board and slower first boards are acceptable (~200 boards left in the
   budget at that price); otherwise **gpt-4.1-mini**. Before switching, a small follow-up should check whether lower
   reasoning effort for Gemini cuts its cost and latency without losing quality.
2. **Full missions: gemini-3.8-flash** (richer than gpt-4.1, cheaper). Sonnet is the safer, pricier alternative if
   factual caution matters more than flair.
3. Keep a fallback that differs from the primary (e.g. gpt-4.1-mini).
4. Claude for cards would need a larger `max_tokens` or reasoning effort set to low first (`is_reasoning_model` does not
   cover Claude 5.x). This is not worth it for Sonnet at its price.

## Follow-up: Gemini reasoning effort, low vs medium (23 Nov 2026; adopted, DECISIONS #113)
Same setup as above (bandit, 2 boards, 2 full missions, `specific` traveller, seed 7, `PREGEN=0`), gemini-3.8-flash for cards
and missions, only `--reasoning` changes. Runs: `docs/live_runs/models-gemini38flash-{low,medium}.md`; missions
`data/live_harvest/taipei-20261123-{1458,1503}.json`. **Total cost: $0.16** (low $0.044, medium $0.116), announced ~$0.12, cap $0.20.

| effort | run cost | thinking tokens | failed attempts | card call latency | mission latency | generic titles | headline sights | cited |
|---|---|---|---|---|---|---|---|---|
| low | **$0.044** | 0 | 0 | **20 s** | **9 s** | 0% | 50% | **92%** |
| medium (the old implicit default) | $0.116 | 18 600 | 4 (cut-off JSON) | 40–50 s | 20 s | 8% | 50% | 75% |

- **Medium thinking ate the token cap:** each failed card attempt spent 5 758 of its 6 000 output tokens thinking, so the
  JSON was cut off and a repair retry was needed (`research_queries` spent 576 tokens thinking and fell back to gpt-4.1-mini). This explains the
  cut-off replies in the first Gemini run.
- **Low keeps the writing:** specific, honest links (Kishu An's timber joinery, Ah-lung's cloth trade on Dihua Street,
  Si'r's schoolyard at Jianguo High School), no stock phrases. Missions are shorter (~700 vs ~2 300 output tokens) but
  as concrete and cited. Both runs put 6 of 12 cards at listed landmarks (the first Gemini run: 3), so that share varies from run to run;
  it does not depend on the effort.
- **Budget at low:** ~$0.018 per board (cards + targeted retry + research), ~$0.004 per full mission, so a 10-board session with
  5 missions costs ~$0.20; $4.05 was left after this test (~20 such sessions). Keep `PREGEN=0` in live demos unless
  needed, develop in mock mode.
