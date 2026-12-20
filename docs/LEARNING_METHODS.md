# Learning methods

Every learning method (a *learner*) is one file in `backend/learners/`. All of them see the same quests, the same answers and
the same interests, so only the learning differs. Switch between them in **Developer Mode → Overview → Learning method**;
the change applies from the next board.

## What a learner does

1. **Score:** give each checked quest a fit estimate between 0 and 1.
2. **Select:** choose 5 cards: 3 **exploit** cards (likely favourites) and 2 **probe** cards (quests that test something uncertain).
3. **Update:** learn from the traveller's answer.

The app then adds a sixth card, "Something new", in the same way for every learner.

**What counts as a signal.** Accepting gives y = 1, "not interested" gives y = 0, a rating gives (stars − 1) / 4, and "Save to
my preferences" gives y = 1. Situations such as *raining*, *tired* or *too far* give no signal: they change the next board,
never the taste.

## The methods

| Name in Developer Mode | Id | Idea | Uses AI calls |
|---|---|---|---|
| **active learning: uncertainty** (default) | `al_entropy` | the bandit; tests the quests it is least sure about | no |
| bandit | `bandit` | a liking and an amount of evidence per interest; tests quests with a good chance and little evidence (UCB) | no |
| active learning: Thompson | `al_thompson` | the bandit; draws a plausible liking at random and tests the best of that draw | no |
| active learning: random | `al_random` | the bandit; picks the 2 probes at random | no |
| active learning: no exploration | `al_none` | the bandit; never tests, always picks the next best | no |
| bandit with pair likings | `bandit_pairs` | the bandit plus a liking for pairs of interests | no |
| fewshot | `fewshot` | an AI model scores the quests after seeing up to 5 relevant past answers | yes |
| chain of thoughts | `chain_of_thoughts` | as `fewshot`, but the model reasons about the traveller before scoring | yes |
| fusion (bandit + AI) | `fusion` | trusts the AI at first and the bandit more as evidence grows | yes |
| direct prompting (ChatGPT-style) | `llm_direct` | a strong model reads the whole history; no learning method | yes |
| direct prompting, flash model | `llm_direct_flash` | the same with a smaller model | yes |
| static prior (control) | `static` | only the interests the traveller typed; never learns | no |
| random (control) | `random` | random choice; never learns | no |
| no learning (control) | `passthrough` | keeps the AI writer's own order; no fit estimates | no |

## The maths of the bandit

Each interest *i* has a liking θᵢ (from −2 to 2, starting at 0.8 if typed and 0 otherwise) and evidence vᵢ (starting at 1).
For a quest about *k* interests (1 to 3), with σ the logistic function:

```
fit          p = σ( mean of θᵢ )
uncertainty  u = √( Σ (1/k)² / vᵢ )
update       θᵢ ← clip( θᵢ + η·(y − p)/k − λ·θᵢ/k , −2, 2 )      vᵢ ← vᵢ + 1/k²
```

The three exploit cards are the quests with the highest p, spread over different favourites first. The methods differ in how they choose the probes:

| Method | Probe score |
|---|---|
| `bandit` | p + ν·u |
| `al_entropy` | 4·p·(1 − p)·u |
| `al_thompson` | p computed from θᵢ′ = θᵢ + z/√vᵢ, with z drawn from N(0, 1) |
| `al_none` | p |
| `al_random` | random order |

"How quickly should the app adapt to you?" in Trip DNA sets the step size η and the exploration ν; λ is 0.02.

| Setting | η | ν |
|---|---|---|
| Steady | 0.25 | 0.25 |
| Balanced | 0.35 | 0.45 |
| Quick | 0.50 | 0.70 |

A suggested interest becomes active at θ ≥ 0.15. An interest is avoided at θ < −0.5, or after two "not interested" answers on
quests about it alone while θ is below 0.

**Fusion** blends the bandit's estimate with the AI's: p = w·p_bandit + (1 − w)·p_AI, with w = 1 − u. With no evidence the AI
decides; as evidence grows the bandit takes over.

## Adding your own

1. Create `backend/learners/<name>.py` with a class that has `name`, `score`, `select` and `update`. The contract, with
   comments, is in `backend/learners/base.py`.
2. Add one line to `LEARNERS` in `backend/learners/__init__.py`. It appears in Developer Mode by itself.

```python
class MyLearner:
    """This first paragraph is shown in Developer Mode."""
    name = "my_learner"

    def score(self, cands, hist):
        return {c.quest_id: 0.5 for c in cands}

    def select(self, cands, scores, hist):
        return select_exploit_probe(cands, scores, None, hist.rng, hist.board_context())

    def update(self, fb, hist):
        if fb.y is not None:
            hist.apply_bubble_deltas(self.name, [BubbleDelta(bubble_id=b, dtheta=0.1 * (fb.y - 0.5)) for b in fb.bubble_ids])
```

- A new object is created for each board and each answer, so nothing stored on `self` survives. Keep state in the interests,
  through `apply_bubble_deltas`, or compute it from `hist.past`. Undo then works by itself.
- Use `hist.rng` for randomness, so runs are reproducible.
- `backend/tests/test_add_learner.py` shows the whole recipe as a test.

The code that compares the methods on simulated travellers is in [`eval/`](../eval/README.md).
