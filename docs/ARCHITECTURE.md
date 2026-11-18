# Architecture: Quest Companion as an agentic workflow and a learning agent

> For the Milestone 3 report (19 Nov 2026, after Phase 2). The vocabulary follows Lecture 9 (agentic workflows vs autonomous
> agents; prompt chaining, routing, evaluator–optimizer; memory and reflection) and Russell & Norvig's learning agent. The
> details live in the code and in `docs/DECISIONS.md`. Measured numbers are in `docs/LIVE_RUN_REPORT.md`.

## 1. What kind of system it is

Quest Companion is an **agentic workflow**, not an autonomous LLM agent. **Code fixes the order of the steps**; the LLM
fills in the steps that need language (writing a quest, telling a story, classifying a free-text reason). The LLM never
decides which tool to call next, never loops on its own, and never touches state. It returns JSON that code validates.

The workflow uses three of Lecture 9's patterns:

| Pattern | Where |
|---|---|
| **Prompt chaining** | interests → `quest_batch` (short cards) → verification → learner → board; later, on demand, `quest_details` (the full mission) → `field_note_answer` (questions about it). Each call gets the previous step's *checked* output, never raw text. |
| **Routing** | code routes each input to its own prompt: free text in Trip DNA → `bubble_extract`; a free-text decline → `decline_reason` (SITUATIONAL → a constraint, TASTE_DISLIKE → evidence); a new tag → `bubble_relate` (same / related / different); a wildcard answer → a new interest or nothing. |
| **Evaluator–optimizer** (verify and retry) | the **evaluator is code**: Pydantic validation, business rules, hard filters (social battery, rain → indoor, budget), geocoding and distance. When it rejects output, the **optimizer is the same LLM with feedback**: a *repair retry* names the exact validation errors, and the board's *targeted retry* lists every dropped quest with its reason and asks only for what is missing. One round each, then a safe fallback. |

Seen as a whole, the app is a **learning agent** in Russell & Norvig's sense:

| R&N component | In Quest Companion |
|---|---|
| Environment | the traveller and the city (places, weather as the traveller reports it, where they are) |
| Percepts (sensors) | answers on cards (accept / decline + reason / abandon / rating), Trip DNA text, Replanner constraints, the "I'm near…" anchor, Field Notes questions and 👍 |
| Actions (actuators) | a board of 6 quest cards; mission texts and Field Notes; suggested interests |
| Performance measure | quests accepted and well rated (the signal `y`), measured by the evaluation harness (task T8) |
| Performance element | the board pipeline: prompt bubbles → LLM → verifier → `learner.select` |
| Learning element | the **learner plug-in** (`backend/learners/`): `update(feedback)` changes per-trip interest weights θ, v (only through `LEARNER_UPDATE` events) |
| Critic | `signals.py`: turns each answer into `y` (or "nothing to learn" for situational reasons) |
| Problem generator | the 2 probe cards (uncertain interests) and the **wildcard** card (a brand-new interest), the exploration slots |

The skeleton's learner, `passthrough`, learns nothing on purpose, so every learning method (bandit, active learning, few-shot,
chain of thought, fusion) is a plug-in compared on the same workflow.

## 2. The board cycle

```mermaid
flowchart TD
    subgraph Human["Traveller (human in the loop)"]
        A[Answers: accept / decline + reason / rate]
        C[Controls: Keep / Restore / Drop, Undo, constraints, anchor]
        DM[Developer Mode: sees every step]
    end
    subgraph Memory["Long-term memory"]
        EV[(events.jsonl: append-only log)]
        BU[(per-trip interests θ, v, d, status)]
    end
    EV -->|replay| BU
    BU --> SEL[select 3 favourites + 2 probes = working memory, K = 5]
    SEL --> QB["LLM quest_batch: 10 short cards (5 exploit, 3 probe, 2 wildcard)"]
    QB --> V{"Code evaluator: schema, rules, hard filters, geocode, distance"}
    V -->|invalid JSON| R1[LLM repair retry with the exact errors] --> V
    V -->|too few survive| R2["LLM quest_retry: the drops + reasons, ask only for what is missing"] --> V
    V --> L[Learner plug-in: score + select 3 + 2]
    L --> W["+ 1 wildcard (same for every learner)"]
    W --> B[BOARD_SHOWN event: 6 cards]
    B --> A
    B -->|open / accept| QD[LLM quest_details: lore, mission, 2-12 notes] --> E2[QUEST_DETAILS_WRITTEN event]
    A --> S["Critic: signals.py, y or nothing"]
    S --> LU["learner.update: LEARNER_UPDATE events"]
    LU --> EV
    C --> EV
    A -.->|wildcard answer| NB[new suggested interest, caused by the answer] --> EV
    GEO[(External: Nominatim + geo cache)] --- V
    BU2[Budget guard: every real call] -.- QB
```

## 3. Memory

| Kind | What | Notes |
|---|---|---|
| **Long-term** | the append-only event log (`data/events.jsonl`) and the per-trip interest bubbles rebuilt from it | state = `replay(seed, events)`; Undo is an event; a written mission is an event, so replay never calls the AI again |
| **Working** | the prompt: K = 5 interests (3 favourites + 2 probes), avoided themes, active constraints, places not to reuse, helpful-note counts | chosen by code each time; the LLM sees nothing else of the history |
| **External** | the geocoder (OpenStreetMap via Photon in parallel, Nominatim as the fallback, `geo_cache.json`, the city's landmark list; areas rejected in code); later a discovery list or web search for wildcards (`wildcard.wildcard_ideas()`, empty today) | facts about the world come from here, not from the LLM's memory |
| **Episodic for evaluation** | every verified candidate set (`data/candidate_pool/`) | lets the harness replay the same candidates to every learner |

## 4. Reflection

Reflection is **feedback-driven and bounded**: the LLM is told what was wrong and tries once more.
- *Repair retry* (`llm.py`): invalid JSON or a Pydantic error goes back to the same model with its own reply and the exact
  errors ("quests.0.subquests: List should have at least 2 items"); then the fallback model; then a safe fallback.
- *Targeted retry* (`board.py`, `quest_retry`): "3 quests dropped: place not found 'X'; social level 3 > battery 2; …
  write 1 exploit and 1 wildcard". Developer Mode explains it in one sentence.

There is no open-ended self-critique loop: each extra round costs about 5–15 s and money, and the evaluator is deterministic code, so
one round with precise feedback gets most of the benefit.

## 5. Where the human checks or steps in

- **Answers are the learning signal**, and the traveller says *why*: "not interested" (taste) is kept apart from "too far /
  raining / tired" (situation), which never changes taste.
- **Explicit controls** beat the learner: Keep, Restore, Drop (this trip only, no negative meaning), typing an interest.
- **Undo** reverts the last answer and everything it caused (constraints, learner updates, an interest created from a wildcard).
- **Transparency**: "Why this quest?" on every card; Developer Mode shows the prompt bubbles, every dropped candidate and why,
  the retries, the learner's updates, cost and the budget. Fit estimates are labelled estimates, not probabilities, and AI-written
  notes are marked "check locally".
- **Budget guard**: real calls stop at `LLM_BUDGET_USD` with a clear message.

## 6. Why not several agents

- **Cost and latency.** One board is already 1–2 LLM calls (about 15 s and $0.001); planner / writer / critic agents
  talking to each other would multiply both, for a user standing in the street.
- **Tightly linked steps.** Each step needs the previous one's *verified* output (a quest without a real place is useless to
  the next step). A fixed chain with a code evaluator is simpler and more reliable than agents negotiating.
- **Things that must be exact are code**: distances, hard constraints, roles, learning maths, the event log. An agent cannot
  be trusted with them, and they need no language.
- **Comparable learners.** The course asks us to compare learning methods; a fixed workflow keeps everything except the learner
  identical (the wildcard is even added *after* the learner, the same for all).
- **Debuggable and replayable.** Every step is an event with a seeded RNG, so a run can be replayed exactly and audited in
  Developer Mode, which an autonomous agent's free-form trajectory would not allow.

The LLM is still used where language matters: 9 call types (`docs/PROMPTS.md`), each with a strict JSON schema, validation,
one repair retry, a fallback model, a safe fallback, and a usage row with tokens, cost and prompt version.
