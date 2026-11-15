# Prompt index (all DRAFT — to review, `grep -rn "TODO(prompt-review)" backend`)
Rules: one file per call in `backend/app/prompts/<call>.v<N>.txt`, XML-structured, `{placeholders}` only (no other
braces). Changing a prompt = a new `v<N+1>` file, never a silent edit, so evaluation runs stay comparable.
Every call uses strict `json_schema` (from the Pydantic model in `backend/app/llm_schemas.py`), 1 retry on the
fallback model, then a safe fallback. Usage (tokens, cost, version) goes to `data/llm_usage.jsonl`.
Reviewing = change `last reviewed` in the file header, set Status here to `reviewed`, record in DECISIONS.md.

| Call | File | Status | Purpose | Inputs (placeholders) | Output schema | Known issues |
|---|---|---|---|---|---|---|
| quest_batch | `quest_batch.v1.txt` | draft | Write 8 candidate quests: 5 exploit (1–2 favourite bubbles) + 3 probe (1 probe bubble), optionally 1 wildcard tag | city, favourites, probes, avoid_themes, helpful_counts, social_battery, constraints, do_not_reuse, wildcard_instruction | `QuestBatch{quests[8]: RawQuest}` | Unreviewed. No few-shot example. LLM may invent places (verifier geocodes and drops them). Constraints are hints only; code enforces them. |
| bubble_extract | `bubble_extract.v1.txt` | draft | Turn free text (Trip DNA, Passport note, Field Notes question) into interest bubbles | source, existing, message | `BubbleExtract{bubbles[]: merge_id, new_tag, avoid}` | `avoid` flag added to the spec's schema (DECISIONS #42). Merge quality unmeasured. |
| decline_reason | `decline_reason.v1.txt` | draft | Classify a custom decline/abandon reason: SITUATIONAL (→ constraint) vs TASTE_DISLIKE (→ avoid theme) | quest_title, quest_place, quest_bubbles, text | `DeclineReason{parts[]: kind, constraint, avoid_theme, text}` | Temperature 0. Mixed reasons are split into parts. |
| field_note_answer | `field_note_answer.v1.txt` | draft | Answer a Field Notes question about one quest; choose note category; optionally extract a new bubble | quest_title, quest_place, quest_city, quest_mission, helpful_counts, question | `FieldNoteAnswer{category, title, answer, extracted_bubble}` | Facts are not verified. Told not to invent hours/prices. |
| archetype | `archetype.v1.txt` | draft | "Traveler Archetype" title (≤ 4 words) + 2-sentence bio. Only on the "Refresh archetype" click (DECISIONS #44) | top_bubbles, stamps | `ArchetypeOut{title, bio}` | Title length is not enforced by the schema. |
| bubble_suggest | `bubble_suggest.v1.txt` | draft | Background: suggest up to 2 new interest bubbles from recent activity (DECISIONS #44) | city, existing, activity | `BubbleSuggest{bubbles[≤2]: tag, reason}` | New 6th call (not in the original spec). Cadence in config (`BUBBLE_SUGGEST_EVERY`). |
| bubble_relate | `bubble_relate.v1.txt` | draft | Judge each NEW bubble tag against the trip's existing bubbles: **same** (synonym → merge into the original, keep its name), **related** (→ "Because you like X", linked suggestion) or **different**; also picks its theme from a fixed list. One batched call for every creation path (Trip DNA text, Passport note, Field Notes, suggester, wildcard) | city, themes, existing, new_tags | `BubbleRelate{items[]: tag, relation, same_as, related_to[≤2], theme, reason}` | Unreviewed. Deterministic fallback `backend/app/similarity.py` (mock mode, LLM failure). Embeddings are a possible later pre-filter (DECISIONS #62). Conservative about "same" on purpose |

The stamp design (icon, colours) is a code lookup keyed by bubble/category; the LLM only writes `badge_motto`.
