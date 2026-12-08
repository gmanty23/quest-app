# Learning methods (plug-ins built on top of the skeleton)

Professor's request: compare several learning methods. Every method is a plug-in implementing the
`Learner` interface (`backend/learners/base.py`, see SKELETON_SPEC §11) and is selectable with
`?learner=<name>` and in Developer Mode. All run through the same evaluation (EVALUATION_PLAN.md).
Board in every method: **5 cards = 3 exploit + 2 probe**, from up to 10 verified exploit / probe candidates (5 + 5, DECISIONS #105); the skeleton
adds a 6th "Something new" wildcard after `select` (Phase 2, DECISIONS #74). Use the shared
helper `select_exploit_probe(cands, scores, probe_fn, rng)` unless the method needs something else.
**k = number of interests on a quest is 1 to 3** (DECISIONS #81: exploit 1–3 favourites; probe exactly 1 probe interest + up
to 2 favourites). Every formula below already averages over k (`1/k Σ`), so nothing changes; test vectors with k = 3 are
welcome. Some interests were matched by code from the quest's text (`Candidate.inferred_bubble_ids`).

Recipe for any new learner: 1) `backend/learners/<name>.py` with `name`, `score`, `select`, `update`;
2) reuse the helper; 3) register in `LEARNERS`; 4) three unit tests (scores in [0,1]; 5 cards with valid
roles; update touches only what it should); 5) `python eval/run.py --learner <name> --seeds 5`.

The skeleton contains only the `passthrough` placeholder (no learning). Everything below is a plug-in.

## Overview
| Name (registry) | What it learns from | Runs in | Effort | Extra cost/board | Depends on |
|---|---|---|---|---|---|
| `random` 0a Random board | nothing | Python | ~1 h | $0 | skeleton |
| `static` 0b Static prior | typed interests only, never updates | Python | ~1 h | $0 | skeleton |
| `bandit` A Bandit + UCB probe | weight per bubble | Python | ~1 day (maths + tests in SKELETON_SPEC §6) | $0 | skeleton |
| `al_*` B Active-learning probes | same weights; different probe choice | Python | easy | $0 | A |
| `fewshot` C Few-shot LLM ranker | past quests as examples in the prompt | LLM | easy–medium | ≈ $0.0004 | skeleton, API key |
| `chain_of_thoughts` D Chain-of-thought ranker (was `cot`) | same + written reasoning (+ self-consistency) | LLM | easy on top of C | ≈ $0.0007–0.002 | C |
| `fusion` E Fusion | combines A with C or D | Python | medium | A + C | A, C |

## Task list (pick from here — not assigned yet)
Mark a task as taken by writing your name next to it in this file (one commit), work on branch
`learner/<name>` or `task/<id>`, and add a README section when done. LLM prompts written in any task are
DRAFT templates (see SKELETON_SPEC §9).
| ID | Task | Depends on | Size | Taken by |
|---|---|---|---|---|
| T1 | Plug-in A: bandit + UCB probe (`bandit_ucb.py`, §6 test vectors, promote/avoid rules, Dev Mode shows θ/v/p/u) | skeleton | M | Gonzalo — done (decision #104; the simulated-traveller evaluation is left to T8) |
| T2 | Baseline 0a random board | skeleton | S | Gonzalo — done (`random`, `learners/baselines.py`; decision #114) |
| T3 | Baseline 0b static prior | skeleton | S | Gonzalo — done (`static`, `learners/baselines.py`; decision #114) |
| T4 | Active-learning probe strategies B (none, random, uncertainty, Thompson) + ablation run | T1, T8 | S–M | Gonzalo — strategies done (decisions #105, #106: probe pool 3 → 5); the ablation run waits for T8 |
| T5 | Few-shot ranker C (recent / similar examples, K values, optional calibration) | skeleton, key | M | done (no calibration yet; decision #90) |
| T6 | Chain-of-thought ranker D (+ self-consistency N = 3) | T5 | S–M | done: `chain_of_thoughts` (self-consistency dropped by the owner; decisions #92–#94) |
| T7 | Fusion E (rules 1–4, Hedge optional) | T1, T5 | M | Gonzalo: done 9 Dec 2026 as `fusion` (rules 1–3, gated default; rule 4 and Hedge not built, DECISIONS #140) |
| T8 | Evaluation harness: personas, saved candidate pool loader, `eval/run.py`, metrics, plots | skeleton | L (critical path) | |
| T9 | Generate + freeze the saved candidate pool for the demo city (needs key) | skeleton, key | S | |
| T10 | Review and version all DRAFT prompt templates (`docs/PROMPTS.md`) | skeleton | S–M | |
| T11 | Review the Taipei data: verify landmark coordinates (`backend/scripts/check_landmarks.py taipei`, needs network), extend `data/cities/taipei.json` and the Taipei mock bank, check the prompts read well for Taipei (Taipei is already the initial city) | skeleton | S | |
| T12 | Per-method card explanations + method switch polish in the UI | T1 | S–M | |
| T13 | Small live user test (protocol, sessions, questionnaire) | T1 + 2 methods | M | |
| T14 | Report sections + video | results | M | |
| T15 | Future work F1/F2 (only if time) | T1 | M | Gonzalo: F1 done as `bandit_pairs` (9 Dec 2026, DECISIONS #139); F2 not started |
| T16 | Bubble similarity: embedding pre-filter for `bubble_relate` (nearest existing bubbles → LLM judge), compare with the lexical fallback and the LLM-only judge on `backend/tests/fixtures/bubble_pairs.json` (add Chinese pairs); a bubble-side twin of F2 | skeleton (done), key | S–M | |

**Open until T8** (waiting by design, not bugs): the T4 ablation run, tuning `AL_THOMPSON_S` (0.5–1.5 on one persona,
then freeze), and the simulated-traveller evaluation of T1. Not started: T7 fusion.

Suggested grouping (just a starting point, the team decides): **Group "bandit family"** T1, T4, T15 ·
**Group "LLM learners"** T5, T6, T9, T10 · **Group "comparison"** T2, T3, T7, T8 · shared at the end T11–T14.

## 0a Random board (control)
Done: `random` in `backend/learners/baselines.py` (DECISIONS #114). The usual 3 exploit + 2 probe board, each pool drawn
uniformly (seeded `hist.rng`); p = ā, the mean answer y of the trip's past answers (0.5 before any), the same on every card
(owner's choice over the constant 0.5: a fairer calibration baseline). `why` = "Random pick (control) · Because: …".
`update` does nothing; ā is recomputed from `hist.past`.

## 0b Static prior (control)
Initial θ (typed 0.8, else 0), η = 0. p(m) = σ((1/k) Σ θ⁰_i). Board = top-5 by p (no probes). `update` does
nothing. Worked example: typed bubble quest 69.0%, typed+untyped pair 59.9%, others 50.0%, forever.
Done: `static` in `backend/learners/baselines.py` (DECISIONS #114): the usual 3 exploit + 2 probe board instead of
"top-5, no probes", each pool by highest p (greedy). θ⁰ comes from the bubble's origin (typed = `user_explicit`), never
from its current θ, so it does not profit from another learner's updates on the shared interest set.

## A Bandit (task T1, first plug-in after the skeleton)
Formulas and test vectors in SKELETON_SPEC §6. Probe = argmax p + ν·u among probe candidates.

## B Active learning (probe strategies; exploit cards unchanged)
Active learning = the learner chooses which examples to ask about. Here: which 2 probe cards to show.
Done: `backend/learners/active_learning.py` (DECISIONS #106). Each strategy subclasses `BanditUCB` and overrides only
`probe_score(candidate)` (higher = ask first; `al_random` overrides `probe_fn(remaining, rng, n)` instead). The shared helper
still prefers 2 different probe interests. The LLM writes 5 probe candidates (DECISIONS #105), so a strategy picks 2 of ≤ 5.
| Registry | Rule |
|---|---|
| `al_none` | 4th and 5th highest p (pure exploitation, control) |
| `al_random` | 2 uniformly random |
| `bandit` | UCB: p + ν·u |
| `al_entropy` | uncertainty sampling: 4·p·(1−p)·u |
| `al_thompson` | θ′_i = θ_i + s·z_i/√v_i, z ~ N(0,1), one draw per board; score σ((1/k)Σθ′_i); s = 1.0 (tune 0.5–1.5 on one persona, then freeze) |
Worked example (ν 0.45, s 1, z = +0.9, −0.4, +0.2): Markets θ 0 v 1 → p .500 u 1.000 UCB .950 unc 1.000
Thompson .711; Artisans θ −0.1 v 1.25 → .475 .894 .877 .892 .387; Café θ 0.6 v 2 → .646 .707 .964 .647 .677.
With 2 probe slots: UCB = café + market; uncertainty = market + artisans; Thompson = market + café.

## C Few-shot ranker (in-context learning, Unit 6 §3.3)
The LLM is the preference learner: it sees K past quests with outcomes and scores new candidates 0–100.
- Example selection: `recent` (K/2 latest accepts + K/2 latest declines) or `similar` (Jaccard on bubble sets,
  J(A,B) = |A∩B|/|A∪B|; pick K most similar to the current candidates). K ∈ {0, 4, 8, 16}; K = 0 is zero-shot.
- Prompt (XML): `<task>` predict acceptance, 50 = no evidence · `<interests>` typed bubbles · `<examples>`
  `"Title" [bubbles] -> ACCEPTED, rated 5/5` / `-> DECLINED (not interested)` · `<candidates>` shuffled
  `q1 "Title" [bubbles]`. Schema `{"scores": [{"quest_id", "score": int 0-100}]}`, temperature 0.
- p = score/100. Optional Platt calibration: p′ = σ(a·logit p + b); after each answer a ← a − α(p′−y)·logit p,
  b ← b − α(p′−y); a = 1, b = 0, α = 0.05.
- Probes: the 2 scores closest to 50. `update`: append the example (and update a, b). Cache calls by prompt hash.
- Pitfalls: never leak persona definitions; shuffle candidates (position bias); cost grows with K.

## D Chain-of-thought ranker (Unit 6 §4.3–4.4)
Subclass C. Schema order forces reasoning first: `{"evidence": [≤5], "traveller_model": "≤40 words",
"scores": [...], "card_reason": {quest_id: short text}}`. `n_samples` = 1 (CoT) or 3 (self-consistency,
temperature 0.7): p = mean(score)/100, σ_LLM = std(score/100). Probes: 2 highest σ_LLM (N = 3) or 2 scores
closest to 50 (N = 1). `why` = card_reason; full reasoning only in Developer Mode.
Example: scores 70, 55, 80 → p 0.683, σ 0.103; scores 82, 80, 84 → p 0.820, σ 0.016.

## E Fusion (combines A with C or D)
Interpretation of "fusional" = fusion; confirm with the professor (alternative: federated learning).
Rules (`rule` setting): 1 linear p = w·p_B + (1−w)·p_L (w 0.5) · 2 logit p = σ(w·logit p_B + (1−w)·logit p_L)
· 3 gated w = 1 − u_B(m) (default) · 4 learned w ← clip(w − α·2(p − y)(p_B − p_L), 0, 1) before learners update
· 4b Hedge w_j ∝ exp(−β Σ(p_j − y)²). Clip p to [0.01, 0.99] before logits. Probes: highest u_B·4p(1−p).
Examples: cold start p_B .50 (u 1.0), p_L .80 → linear .650, logit .667, gated .800. Learned: w .5, y = 0 →
gradient −0.39, α .5 → w .695. Hedge L_B 1.6, L_L 2.1, β 2 → w_B .731.

## Future work (only if there is time)
- **F1 Pair features** (built: `learners/bandit_pairs.py`, #139; θ_ij is replayed from `hist.past` on every call): p = σ((1/k)Σθ_i + [k=2]·θ_ij); θ_ij ← clip(θ_ij + η_pair(y−p) − λθ_ij), η_pair ≈ η/2;
  v_ij += 1; u gains 1/v_ij. Fixes the "likes the pair, not each alone" persona (E): θ_AC2 −0.3, θ_Ren −0.2,
  θ_pair 1.2 → pair 0.721 (0.438 without), singles 0.426 / 0.450.
- **F2 Embedding similarity:** e = sentence embedding (e.g. sentence-transformers all-MiniLM-L6-v2, cached);
  s(m) = Σ_h (2y_h − 1)·cos(e_m, e_h) / Σ_h |cos|; p = σ(β·s), β ≈ 3. Example: cos .62 (acc), .71 (acc),
  .48 (dec) → s .470, p .804. Probes = most novel (lowest Σ|cos|).
- **Reuse unpicked candidates** (user decision, 23 Nov 2026): today the exploit / probe candidates a learner does not pick
  are only logged (BOARD_SHOWN + `data/candidate_pool/`); each board asks the LLM for a fresh batch. A later board could
  reuse one when its interests still match the current favourites / probes and it passes the verifier again (weather,
  social battery, distance, not answered yet), saving LLM-written quests.
- Later: expected-information-gain probe; full LinUCB (ridge, full matrix); small neural reward model
  (as in T-POP); population prior across users (federated-style); collaborative filtering (needs many
  users); LoRA/DPO on real logged choices (Milestone 4, per Unit 7's diagnose-first rule).
