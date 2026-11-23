# How to add a learner (plug-in)

A learner is **one file + one registry line**. Nothing else in the app changes: the board, the feedback flow, Undo, replay,
Developer Mode and the learner switch all work through the `Learner` interface. `backend/tests/test_add_learner.py` is this
recipe as a test (a toy `Demo` learner: scores reach the cards, `update` receives the feedback, its bubble changes are logged
as `LEARNER_UPDATE` events and Undo reverts them). Which learners to build, and their maths: `docs/LEARNING_METHODS.md`.

## The contract (`backend/learners/base.py`, do not change without asking and recording it in `DECISIONS.md`)
```python
class Learner(Protocol):
    name: str
    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]: ...        # quest_id -> p in [0, 1] ({} allowed)
    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]: ...  # up to 5 cards
    def update(self, fb: Feedback, hist: History) -> None: ...
```
- `cands` = the verified exploit / probe candidates (hard constraints already enforced, places geocoded), up to 10 (5 exploit + 5 probe, DECISIONS #105), in the LLM's order.
  Each carries **1 to 3 interests** (`bubble_ids`; DECISIONS #81): exploit = favourites only; probe = exactly one probe interest
  plus up to 2 favourites. Some were matched by code from the quest's text (`inferred_bubble_ids`), so a quest's feedback
  reaches every interest it is really about.
- **The wildcard card (Phase 2, DECISIONS #74–#76).** The board has 6 cards: your 5 (3 exploit + 2 probe) and a 6th, "Something
  new", that the skeleton adds after `select`, identical for every learner. You never see wildcard candidates in `score` /
  `select`, and probes only use existing bubbles. You DO get the feedback: an accept, a "not interested" or a rating on the
  wildcard creates a suggested bubble (origin `wildcard_probe`) first, so `fb.bubble_ids` is `[that bubble]` and `fb.y` is 1 / 0 /
  the rating; a situational decline gives `bubble_ids = []` and `y = None`. A "not interested" bubble has `probe_hold = True`:
  the prompt never uses it as a probe until your `LEARNER_UPDATE` (or Keep / Restore / re-typing) touches it, which clears the hold.
- `History` = `bubbles` (θ, v, d, status of the traveller's **one interest set**, held by the current trip and carried to every new or switched-to trip, so what a learner learned follows the traveller; DECISIONS #95), `trip`, `past` (list of `(Candidate, Feedback)` from the event log, Undo-aware),
  `rng` (a seeded `numpy` Generator: **use it, never global randomness**), `favourite_ids` / `probe_ids` of the last prompt.
- `Feedback` = `quest_id`, `bubble_ids`, `kind` (accept | decline | rate | save | abandon), `y` (float in [0, 1] or `None` = nothing
  to learn from this), `shown_with` (quest ids on the board when the user answered).
- To change a bubble, call **`hist.apply_bubble_deltas(self.name, [BubbleDelta(...)])`**. Never mutate `hist.bubbles` yourself:
  in the live app this writes a `LEARNER_UPDATE` event (so replay, Undo and Developer Mode see it); offline (eval) it applies in memory.
  `BubbleDelta` = `dtheta`, `dv`, `dd` (change of the decline counter), `reset_d`, `status` (`active` / `suggested` / `avoided`).
- Constants for the shared maths (η, ν, λ, clip, promote/avoid rules) are in `backend/app/config.py`.

## Steps
1. `backend/learners/<name>.py` with a class that has `name`, `score`, `select`, `update`.
   For the board, reuse the shared helper (3 exploit + 2 probe, honest roles, `Because:` / `Testing:` text built in code):
   ```python
   from app.selection import select_exploit_probe
   def select(self, cands, scores, hist):
       return select_exploit_probe(cands, scores, self.probe_fn, hist.rng, hist.board_context())
   ```
   `probe_fn(remaining, rng, n)` (optional) orders the probe candidates; `None` keeps the LLM's order.
2. Register it in `backend/learners/__init__.py`: `LEARNERS = {"passthrough": Passthrough, "<name>": <Class>}`.
3. Tests in `backend/tests/test_<name>.py`: scores in [0, 1]; `select` returns ≤ 5 cards with valid roles; `update` touches only
   what it should (use `History(...)` with `sink=None` to test the arithmetic offline). Put test vectors from the spec in them.
4. Try it: Developer Mode → Overview → Learning method (the first thing in the drawer), or `GET /board?learner=<name>`, or `POST /settings {"learner": "<name>"}`.
   Cards show `Fit estimate NN%` as soon as `score` returns values; with `{}` they say "No estimate (no learning method selected)".
5. Add a README section (feature table row: what it learns from, status, where, how to try it) and mark the task in
   `docs/LEARNING_METHODS.md` ("Taken by").

## Gotchas (read before you write `update`)
- **A fresh learner object is created for every board and every feedback** (`make_learner` calls `LEARNERS[name]()`), so nothing you store on `self` survives. Persistent state lives in the **bubbles** (changed through `BubbleDelta`s) or is **recomputed from `hist.past`** each call (deterministic and Undo-safe). If a method needs extra parameters (Platt `a, b`, a running share, a fusion weight), derive them from `hist.past`, or extend the contract and record it in `docs/DECISIONS.md`.
- `hist.past` already includes the feedback that `update` is processing; an incremental learner just uses `fb`.
- `update` runs for every feedback kind, including `fb.y is None` (situational reasons): change nothing then.
- Do not write events yourself; `apply_bubble_deltas` makes them undoable. Anything kept outside the event log is not undone.

## Notes
- **Optional `notes` attribute (DECISIONS #92).** A learner may set `self.notes = {...}` (a small JSON-able dict) in `score`;
  the board stores it in `BOARD_SHOWN.learner_notes` and Developer Mode → Last board shows `traveller_model` and `evidence`
  under "How the learner reasoned". It is not part of the `score / select / update` signatures; learners without it are unaffected.
- **Shared pieces for LLM learners:** `learners/llm_ranking.py` (`output_schema_text`, `parse_scores`) and the output model
  `RankerScores` / `CandidateScore` in `app/llm_schemas.py` (DECISIONS #91).
- **Write the first paragraph of your learner class docstring for humans:** Developer Mode shows it under "Is the AI learning?" (`app/explain.py: learner_summary`). Cards that get a `p` show `Fit estimate NN%`; "Why this quest?" also names your learner next to the estimate.
- LLM-based learners call `LLMService` (`backend/app/llm.py`): add a prompt file `backend/app/prompts/<call>.v1.txt` with the DRAFT
  header, register the call in `CALLS` and `llm_schemas.py`, add a mock generator in `mock_llm.py`, list it in `docs/PROMPTS.md`
  (a test enforces the header and the index). Never put persona definitions in prompts (evaluation).
- Learners must be deterministic given `hist.rng` and the history: boards are reproducible from `(seed, board counter)`.
- A pre-generated board is built before the user answers; it is thrown away if anything the board depends on changed, and
  a learner switch never serves a board made for another learner.
- The evaluation harness (`eval/`, task T8) replays the saved candidate pool (`data/candidate_pool/<city>/<n>.json`) through
  `score` / `select` / `update` with an in-memory `History`; keep your learner free of FastAPI and the event store.
