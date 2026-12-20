# Prompts

Every instruction the AI receives is a text file in `backend/app/prompts/`, named `<call>.v<N>.txt`. The lines starting
with `#` at the top are notes and are not sent. Words in `{braces}` are filled in by code.

- Text calls answer in strict JSON, checked against a model in `backend/app/llm_schemas.py`. An invalid answer gets one
  retry that names the exact errors, then the fallback model, then a safe default.
- A change is always a new version. Older versions stay, so an old run can still be explained.
- `CALLS` in `backend/app/llm.py` says which version is in use. Developer Mode → System lists them too.

## Used by the app

| Call | File in use | What it does | Earlier versions |
|---|---|---|---|
| `quest_batch` | `quest_batch.v10.txt` | writes the 12 short quest cards of a board | `quest_batch.v1.txt` `quest_batch.v2.txt` `quest_batch.v3.txt` `quest_batch.v4.txt` `quest_batch.v5.txt` `quest_batch.v6.txt` `quest_batch.v7.txt` `quest_batch.v8.txt` `quest_batch.v9.txt` |
| `quest_retry` | `quest_retry.v10.txt` | replaces cards the checks removed, told why each one failed | `quest_retry.v2.txt` `quest_retry.v3.txt` `quest_retry.v4.txt` `quest_retry.v5.txt` `quest_retry.v6.txt` `quest_retry.v7.txt` `quest_retry.v8.txt` `quest_retry.v9.txt` |
| `quest_details` | `quest_details.v6.txt` | writes the full mission: story, steps, photo ideas, notes and phrases | `quest_details.v1.txt` `quest_details.v2.txt` `quest_details.v3.txt` `quest_details.v4.txt` `quest_details.v5.txt` |
| `research_queries` | `research_queries.v1.txt` | turns interests into Wikipedia searches | |
| `web_research` | `web_research.v1.txt` | finds specific facts on the web (only with `RESEARCH=web`) | |
| `events_today` | `events_today.v1.txt` | finds today's public events (only with `RESEARCH=web`) | |
| `bubble_extract` | `bubble_extract.v1.txt` | turns free text into interests | |
| `bubble_relate` | `bubble_relate.v1.txt` | decides if a new interest is the same as, related to or different from the others | |
| `bubble_suggest` | `bubble_suggest.v1.txt` | suggests new interests from recent activity | |
| `decline_reason` | `decline_reason.v1.txt` | sorts a typed reason into situation or taste | |
| `field_note_answer` | `field_note_answer.v2.txt` | answers a question about a quest | `field_note_answer.v1.txt` |
| `archetype` | `archetype.v1.txt` | writes the traveller's title and two-sentence profile | |
| `stamp_art_full` | `stamp_art_full.v2.txt` | draws the passport stamp (image model) | `stamp_art_full.v1.txt` |

## Used by the AI learning methods

| Call | File in use | Learning method | Earlier versions |
|---|---|---|---|
| `fewshot_rank` | `fewshot_rank.v2.txt` | `fewshot`, `fusion` | `fewshot_rank.v1.txt` |
| `cot_rank` | `cot_rank.v1.txt` | `chain_of_thoughts` | |
| `direct_rank` | `direct_rank.v1.txt` | `llm_direct`, `llm_direct_flash` | |

## Used only by the evaluation code

| Call | File in use | What it does | Earlier versions |
|---|---|---|---|
| `direct_quests` | `direct_quests.v1.txt` | plain prompt that the app's card writer is compared with | |
| `harness_judge` | `harness_judge.v2.txt` | independent judge that labels each card | `harness_judge.v1.txt` |
| `harness_grounding` | `harness_grounding.v1.txt` | checks the claims of a card against its sources | |
| `method_actor` | `method_actor.v1.txt` | plays a written traveller who answers cards | |
