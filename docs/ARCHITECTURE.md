# Architecture

**The AI writes; code decides.** The AI is used for language: quests, stories, answers and understanding free text.
Rules, distances, places, memory and learning are ordinary code that can be tested and repeated.

![Architecture](images/architecture.png)

## From interests to a board

```mermaid
flowchart TD
    I[Interests of the traveller] --> S["Choose 3 favourites and 2 uncertain interests"]
    S --> R["Look them up on Wikipedia"]
    R --> W["AI writes 12 short quests"]
    W --> C{"Checks in code"}
    C -->|too few pass| T["AI rewrites the missing ones, told what was wrong"]
    T --> C
    C --> L["Learning method scores and picks 5 cards"]
    L --> N["Add 1 'Something new' card"]
    N --> B[Board of 6 cards]
    B --> A["Traveller answers"]
    A -->|taste| U["Learning method updates the interests"]
    A -->|situation| X["Limits for the next board"]
    U --> I
    X --> S
```

## The checks

| Check | What it does |
|---|---|
| Format | the answer must match a strict schema; otherwise one retry with the exact errors, then a fallback model |
| Interests | exploit quests use favourites; probe quests test exactly one uncertain interest |
| Hard limits | Social Battery, rain → indoor only, budget, and 1 km when tired |
| Place | the place is looked up on OpenStreetMap. Exact match, or an approximate pin at the neighbourhood, or the quest is dropped |
| Distance | measured in code from "I'm near…" and compared with "How far will you go?" |
| Repeats | places already answered are not offered again |

The AI labels its own quests as indoor, quiet or cheap, and code filters on those labels. A wrong label can therefore still get through.

## Two steps per quest

A board has short cards only. The full mission (story, steps, photo ideas, notes, phrases) is written when the traveller opens
or accepts a card. While the traveller reads, the next board is prepared in the background, and it is thrown away if the
situation changes.

## Memory

Every change is one line in `data/events.jsonl`, and the state is rebuilt by replaying those lines from `data/seed_state.json`.
This makes Undo possible (it skips the last answer and everything it caused) and lets Developer Mode show what caused what.
Random choices are seeded.

## Where the traveller stays in control

- Every card explains itself under "Why this quest?".
- A reason is asked when a quest is declined, so a rainy day is not mistaken for a dislike.
- Interests can be kept, restored, dropped or typed. These choices are applied directly, without waiting for the learning method.
- The last answer can be undone.
- Fit estimates are shown as estimates.

## Code map

| Folder | What is in it |
|---|---|
| `backend/app/` | the API, the board pipeline (`board.py`), checks (`verifier.py`), AI client (`llm.py`), events and Undo (`state.py`), signals (`signals.py`) |
| `backend/app/prompts/` | the prompts ([index](PROMPTS.md)) |
| `backend/learners/` | the learning methods ([explained](LEARNING_METHODS.md)) |
| `backend/scripts/` | city builder and evaluation scripts |
| `backend/tests/` | tests; they never use the network or a key |
| `frontend/src/` | React app: `pages/`, `components/`, `lib/` |
| `data/cities/` | Taipei and Tokyo: landmarks, local guide, language |
| `data/custom_cities/` | cities added with the search, built by `backend/app/any_city.py` (not committed) |
| `eval/` | simulated travellers that compare the learning methods |
