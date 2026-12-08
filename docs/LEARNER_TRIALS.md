# The Learner Trials: how Milestone 4 picks the best learning method

> **Status: BUILT (9 Dec 2026, DECISIONS #137), first designed 29 Nov 2026.** How to run it: `eval/README.md`. Replaces the proposal in `docs/EVALUATION_PLAN.md`
> (kept for history). Task T8 in `docs/LEARNING_METHODS.md`. Decision: `docs/DECISIONS.md` #135.
> The weights in §4 are a **proposal**: the team agrees on them **before** any run (pre-registration).
> **Amended 2 Dec 2026 (#136):** this file is now the learner part (TE-L, tests L0–L7) of the full Milestone 4 plan in
> `docs/MILESTONE4_TESTS.md`. Trial 7 (Blind Taste Test) is optional and uses **outsiders only**: teammates cannot be
> counted participants. The main user study compares the app with ChatGPT and a rival travel app.
> **Amended 9 Dec 2026 (#137, #138), as built:** no single frozen pool (§2.2): a seeded candidate generator over a
> hand-written experimental catalogue, because candidates depend on each learner's prompt bubbles. Travellers type some
> lukewarm interests (§2.4). L2's primary metric is rounds to discovery (the rate by round 15 saturates). L4's is the
> scaled stress hit rate. Regret is measured against the oracle's paired episode. Qualifiers, then finals with L6. L9
> folds into Practicality, and L8 runs on a held-out population. Cap $20; equal weights for now (§4, `eval/weights.json`).

## 0. In one paragraph

Every learning method plays the same **eight trials**. Each trial asks one question a traveller would care about ("does it
find what I like?", "does it notice a taste I never typed?", "does it cope when I change my mind?", "do real people prefer
it?"). Each trial gives every learner a **score from 0 to 100**, where 0 is as good as random and 100 is as good as an oracle
that knows the traveller's hidden taste. The overall winner is a **weighted sum** of those scores. We then check how
**robust** the verdict is to the weights (resampling them 10,000 times), to chance (paired statistics over travellers), and
to cost (the Pareto front). Cheap simulated trials are the **Qualifiers** and every learner plays them; the three best go to
the **Finals**, where the costly trials run: an LLM role-playing realistic travellers, and a blind test with real people.

```
 Qualifiers (all learners, simulated, ~free)          Finals (top 3)                     Verdict
 ┌──────────────┬───────────────┬────────────┐       ┌──────────────────────────┐       ┌──────────────────────┐
 │ 1 League     │ 2 Treasure    │ 3 Plot     │       │ 6 Method Actor (LLM)     │       │ weighted scoreboard  │
 │              │   Hunt        │   Twist    │  ──►  │ 7 Blind Taste Test (human)│ ──►  │ P(win) under weights │
 │ 4 Stress Lab │ 5 Mirror Test │ 8 Practic. │       │ 8 Practicality (real)    │       │ CD diagram, Pareto   │
 └──────────────┴───────────────┴────────────┘       └──────────────────────────┘       └──────────────────────┘
```

**Contestants.** Everything in the registry (`backend/learners/__init__.py`): `bandit`, `al_none`, `al_random`,
`al_entropy`, `al_thompson`, `fewshot`, `chain_of_thoughts`, plus the controls `random` and `static` (and `passthrough`,
reported but not ranked). A new learner, such as fusion (T7), takes part by being added to the registry.

## 1. Principles

1. **Paired design (common random numbers).** All learners face the same travellers, the same candidate lists, the same
   seeds and the same random draws for the answers. A difference between two learners is then the learner, not luck.
2. **Pre-registration.** The trials, primary metrics, weights and decision rule (§4) are frozen in this file, with a date,
   before the first real run. Later changes are new decisions in `DECISIONS.md`, never silent edits.
3. **Honest labels.** Every simulated result says *simulation*. The human trial reports its sample size and effect sizes,
   not only p-values.
4. **Fair to text-reading learners.** Bubble-level simulations can only reward what bubble ids carry, which favours the
   bandit family. Trial 6 (Method Actor) and trial 7 (humans) judge the text. This bias is named in the report.
5. **Same pipeline as the app.** Learners are called exactly as in `app/board.py`: `score` → `select` (the shared
   `select_exploit_probe`) → `update`, through `History(..., sink=None)`. The wildcard is the skeleton's and is the same
   for every learner.

## 2. Shared building blocks

### 2.1 Interest catalogue
The 13 themes of the city's quest bank (`backend/tests/fixtures/mock_quests_taipei.json`, `themes`) become 13 stable
bubble ids (`th_night_markets`, `th_temples`, ...). Every traveller, candidate and learner uses these ids, so results can
be compared across runs. (The runtime `data/candidate_pool/` cannot be used: its ids differ from trip to trip and most of it
is mock output.)

### 2.2 Candidate pool (frozen)
For each (traveller, round, seed), 12 candidates are built with the app's own rules: 5 exploit, 5 probe and 2 wildcard,
1–3 interests each. They come from the quest bank's templates (54 in Taipei) with the same logic as the mock writer
(`app/mock_llm.py: MockLLM._quest_batch`), with places not repeated within a trip. The pool is written once to
`eval/pools/<city>/<traveller>/<seed>.jsonl` and reused by every run and every learner. Later, a pool written by the real
LLM (task T9) can replace it without changing anything else.

### 2.3 Simulated traveller
```
hidden taste      θ*[theme] ∈ [-2, 2]                      (never shown to the learner)
typed Trip DNA    the interests the traveller "typed"      (what the learner starts with, as active bubbles)
accept prob.      p*(quest) = σ( β · mean θ*[its themes] + b )
answer            draw u ~ U(0,1) with the run's rng:
                    with prob. s  → a situational decline ("tired", "raining": y = None, a constraint)
                    with prob. m  → no answer
                    otherwise     → accept if u < p*, else "not interested" (y = 0)
                  noise ε: flip the taste answer with prob. ε
drift             optional: θ* switches to θ*₂ at round t_switch
conjunctive       optional: some pairs only like each other together (p* high only if both themes are present)
```
Defaults: β = 2.0, b = −0.5, s = 0.1, m = 0.1, ε = 0. These are the same answer kinds the app turns into y in
`app/signals.py`, so learners see exactly what they would see live. Reusable code: `utility`, `answer` and
`learning_signal` in `backend/scripts/live_learners.py`.

### 2.4 Population
- **5 hand-written archetypes** (from the old plan): A niche (two strong loves, two strong dislikes), B quiet foodie,
  C noisy (A with ε = 0.2), D shifter (drift at round 12), E conjunctive (accepts a pair only together).
- **200 Monte Carlo travellers** from a seeded generator: 2–4 typed loves, 0–2 dislikes, 1–2 *secret loves* (§3.2),
  pickiness b ∈ [−1.5, 0.5], plus a random number of mild tastes. Generator seed fixed in the code. Kept in
  `eval/population/<city>.json`.

### 2.5 Anchors: floor and ceiling
- **Floor** = `random` (the registry's random board).
- **Ceiling** = an **oracle** that knows θ\* and shows the 3 exploit candidates with the highest p\* and the 2 most
  informative probes.

Every score in §4 is placed on this scale, so "62" means "62 % of the way from random to perfect knowledge".

## 3. The trials

Each trial has the same five parts: question, setup, primary metric, secondary metrics, chart. The figure ids (F1, F2, …)
are listed in §6.

### 3.1 Trial 1: League (standard benchmark)
- **Question:** over a whole trip, who recommends best?
- **Setup:** 200 Monte Carlo travellers + the 5 archetypes, 25 rounds, 5 seeds. All learners.
- **Primary:** **exploit hit rate** averaged over rounds 6–25 (accepted exploit cards / shown exploit cards; rounds 1–5
  are reported apart as *cold start*).
- **Secondary:**
  - cumulative **regret** against the oracle: Σₜ [best-3 p\* − Σ chosen exploit p\*];
  - **Brier score** and **log loss** of the fit estimates over all candidates of a round (learners that give no estimates
    are marked "n/a");
  - **NDCG@3** of the learner's ranking against p\*;
  - **coverage** (how many different interests reach the board).
- **Charts:** F1 learning curves (hit rate per round, 95 % band); F2 cumulative regret; F3 reliability diagram
  (calibration: predicted p in 10 bins vs observed accept rate).

### 3.2 Trial 2: Hidden Treasure Hunt (original)
- **Question:** who discovers a taste the traveller never typed?
- **Setup:** each traveller has 1–2 **secret loves**: themes with high θ\* that are only *suggested* interests at the
  start (the app knows the tag but has no evidence for it). Same population and rounds as trial 1. A good probe strategy
  should test them early.
- **Primary:** **time to discovery**: the round in which a secret love is first accepted *and* becomes active
  (θ ≥ 0.15, the promotion rule). The headline number is the **discovery rate by round 15**.
- **Secondary:** the share of probe cards "wasted" on interests the traveller dislikes; the hit-rate cost of exploring
  (trial 1's hit rate, same travellers).
- **Charts:** F4 Kaplan–Meier curves of "still undiscovered" per learner (the curve that drops fastest wins); F5
  exploration vs exploitation scatter (discovery rate vs hit rate).

### 3.3 Trial 3: Plot Twist (taste drift)
- **Question:** who notices that the traveller changed their mind?
- **Setup:** at round 12 the traveller's θ\* switches: their top love becomes neutral and a former mild taste becomes a
  love (archetype D, plus 100 Monte Carlo travellers with a switch). 30 rounds.
- **Primary:** **recovery time**: rounds after the switch until the hit rate is back to 80 % of its level before the switch
  (more than 18 rounds counts as "did not recover").
- **Secondary:** the area between the learner's curve and the oracle's after the switch.
- **Chart:** F6 hit rate around the switch (rounds 6–30), with a vertical line at the switch and a marker at each
  learner's recovery.

### 3.4 Trial 4: Stress Lab (robustness)
- **Question:** who breaks when answers are messy?
- **Setup:** the trial-1 setup under 6 conditions:
  - noise ε = 0.1 / 0.2 / 0.4;
  - **sparse** (m = 0.5: half the cards get no answer);
  - **fussy** (b = −2: about 10 % accepted);
  - **conjunctive** (archetype E and 50 conjunctive Monte Carlo travellers).
- **Plus an invariance check:** a **situational storm** (s = 0.5: half the answers are "tired" / "raining"). A correct
  learner's taste estimates must not move on these answers. Metric: mean |Δθ| caused by situational declines. It should
  be 0; anything else is a bug, reported, not scored.
- **Primary:** the **robustness ratio** = hit rate under a condition / hit rate in the clean League, averaged over the 6
  conditions.
- **Chart:** F7 heatmap, learner × condition (colour = robustness ratio); F8 degradation lines over the noise level.

### 3.5 Trial 5: Mirror Test (original)
- **Question:** at the end of the trip, does the learner "know" the traveller?
- **Setup:** after trial 1's 25 rounds, read the learner's interest ranking (θ for the bandit family). For LLM learners,
  ask them to score one card per interest (the same `score` call). Compare it with the true ranking by θ\*.
- **Primary:** **Kendall τ** between the two rankings, averaged over travellers.
- **Human version (in trial 7):** each participant ranks their own interests blind, before seeing the learner's view; the
  same τ.
- **Chart:** F9 dot plot of τ with 95 % intervals; an example "mirror" for one traveller (true vs learned bars).

### 3.6 Trial 6: Method Actor (original, Finals)
- **Question:** with realistic answers based on the *text* of the cards, not their bubble ids, who does best?
- **Setup:** 12 written backstories, half a page each (e.g. "a retired architect from Porto, bad knee, loves brutalist
  buildings and quiet tea, hates queues"), with no θ\*. A cheap LLM plays the traveller. It reads each card's title, place
  and hook and answers like the app's buttons: accept, decline with a reason (free text, classified by the app's
  `decline_reason` call), or rate after "completing" it. The 3 finalists, 10 boards per backstory, 2 seeds, on the frozen
  pool.
- **Primary:** **accept rate of exploit cards** in boards 4–10.
- **Secondary:** the actor's 1–5 fit rating of each shown card; the share of reasons that are situational vs taste.
- **Control:** the actor never sees which learner is playing; the order of the cards is shuffled.
- **Chart:** F10 paired bars per backstory (finalists side by side), plus the overall mean with an interval.

### 3.7 Trial 7: Blind Taste Test (human, Finals)
- **Question:** which learner do real people prefer?
- **Participants:** the 3 teammates + 2–3 friends each (target n ≥ 9).
- **Design:** within-subject. Each participant uses the real app in 3 blocks, one per finalist, under the blind labels
  **Amber / Blue / Coral**. The block order follows a Latin square, so each learner comes first, second and third equally
  often. Each block is a fresh trip with the same Trip DNA (typed by the participant once, at the start) and **8 boards**.
- **Survey after each block** (1–7 scale):
  1. The suggestions matched what I like (*relevance*).
  2. Some suggestions surprised me in a good way (*serendipity*).
  3. It felt like the app was getting to know me (*"it gets me"*).
  4. I would trust its next suggestion (*trust*).
  5. I felt in control of what it learned (*control*).
- **At the end:** a forced ranking of Amber / Blue / Coral, one free-text comment, and the blind self-ranking of their
  own interests for the Mirror Test.
- **Behaviour (logged):** the accept rate and the time to decide per card, from the event log.
- **Analysis:**
  - Friedman test per question, then Wilcoxon signed-rank tests between pairs (Holm-corrected);
  - effect sizes (Kendall's W, rank-biserial r);
  - the ranking's Borda count.
  - With n ≈ 9 we report it as *indicative*.
- **Tooling (to build):**
  - a "blind trial" mode that assigns the learner by block and hides its name in "Why this quest?" and Developer Mode;
  - a survey page published as a private Artifact, reusing the per-rater database pattern of
    `backend/scripts/mission_ab.py page`.
- **Chart:** F11 diverging Likert bars per question; F12 ranking matrix (how often each learner was ranked 1st, 2nd, 3rd).

### 3.8 Trial 8: Practicality
- **Question:** can we ship it?
- **Measured on:** every run (from `data/llm_usage.jsonl` and timing).
- **Metrics:**
  - **$ per board**;
  - **latency** p50 / p95;
  - **failure rate** (a call that returned no estimates);
  - **explanation**: does the card say *why* (none / template / reasoned).
- **Primary:** a cost-latency index (min-max across finalists, cheaper and faster = higher).
- **Chart:** F13 Pareto scatter, overall quality score (§4) vs $ per board; the learners on the front are labelled.

### 3.9 Stretch: Replay of real logs
When the team's real use has produced ≥ 300 logged answers, the **replay method** for bandits (Li et al., WSDM 2011) can
estimate each learner offline from real data. A logged answer counts only when the learner would have shown the same
card. This is not scored; it is a sanity check of the simulations.

## 4. Scoring and choosing the winner

**Per-trial score (0–100):**
```
score = clip( 100 · (metric(learner) − metric(random)) / (metric(oracle) − metric(random)), 0, 100 )
```
For "lower is better" metrics (time to discovery, recovery time, regret), the sign is flipped. Trials 6–8 have no oracle:
there the score is min-max scaled across the finalists (best = 100, worst = 0).

**Proposed weights (to agree before running):**

| Trial | Weight | Why |
|---|---|---|
| 1 League | 25 | the core job: good suggestions |
| 2 Hidden Treasure Hunt | 15 | the professor asked for exploration, not just exploitation |
| 3 Plot Twist | 10 | real trips change |
| 4 Stress Lab | 10 | real answers are messy |
| 5 Mirror Test | 5 | transparency: what it believes should be right |
| 6 Method Actor | 10 | corrects the bubble-level bias |
| 7 Blind Taste Test | 15 | real people decide |
| 8 Practicality | 10 | cost and speed on a phone in the street |

Qualifier learners that don't reach the Finals keep their scores for trials 1–5 (shown on the scoreboard, not ranked
overall).

**How sure are we?**
1. **Weight sensitivity.** Resample the weights 10,000 times from a Dirichlet distribution centred on the proposal
   (concentration 20, i.e. each weight typically moves by about ±40 % of its value). Report **P(win)** for each finalist (F14).
2. **Rank statistics.** A Friedman test over the qualifier trials, with travellers as blocks, then a **Nemenyi
   critical-difference diagram** (Demšar, JMLR 2006): learners joined by a bar are not significantly different (F15).
3. **Pareto front.** Quality vs cost (F13).

**Decision rule.**
- The finalist with the highest weighted score wins if its P(win) ≥ 0.6.
- If P(win) < 0.6, it is a close call: among the learners whose P(win) ≥ 0.25, choose the cheaper and better-explained
  one, and say so in the report.
- The winner becomes the app's default learner (`DEFAULT_LEARNER`, a new decision).

## 5. Statistics

- **Unit of analysis:** the traveller (the seeds are averaged within a traveller first), so the intervals are not
  over-confident.
- **Intervals:** bootstrap 95 % over travellers (2,000 resamples), paired between learners.
- **Pairwise tests:** Wilcoxon signed-rank on per-traveller differences, Holm correction.
- **Reported:** mean ± CI and effect size, never bare means.
- **Reproducibility:** each run writes the git commit, all seeds, the pool hash, model ids and prompt versions into its
  `summary.json`.

## 6. Figures and the dashboard

One visual style for every figure (the same colour per learner everywhere; colour-blind-safe palette; learners are named
in plain words, e.g. "bandit (UCB)", "few-shot AI").

| Id | Figure | Trial |
|---|---|---|
| F1 | Learning curves: hit rate per round with 95 % band | 1 |
| F2 | Cumulative regret vs oracle | 1 |
| F3 | Reliability diagram (calibration) | 1 |
| F4 | Kaplan–Meier "still undiscovered" curves | 2 |
| F5 | Exploration vs exploitation scatter | 2 |
| F6 | Hit rate around the taste switch, recovery markers | 3 |
| F7 | Robustness heatmap, learner × condition | 4 |
| F8 | Degradation over noise level | 4 |
| F9 | Mirror Test τ dot plot (+ one example mirror) | 5 |
| F10 | Method Actor paired bars per backstory | 6 |
| F11 | Diverging Likert bars per survey question | 7 |
| F12 | Ranking matrix (1st / 2nd / 3rd counts) | 7 |
| F13 | Pareto front: overall score vs $ per board | 8 |
| F14 | P(win) under weight resampling | verdict |
| F15 | Critical-difference diagram | verdict |
| F16 | Scoreboard: learners × trials heat table + weighted total | verdict |

- **Static figures:** matplotlib, PNG (300 dpi) + SVG in `eval/report/figures/`, sized for the report's column width.
- **Interactive dashboard:** `eval/report/dashboard.html`, one self-contained page published as a private Artifact,
  built from the run's `summary.json`. It has:
  - a **scoreboard** with weight sliders: move a weight and the totals and winner update live (so the team can see how
    much the verdict depends on the weights);
  - a tab per trial, with its charts and a one-paragraph reading guide;
  - a "how to read this" panel: the 0 = random / 100 = oracle scale, *simulation* labels, and the sample sizes.
- Charts use Chart.js from cdnjs. All the data comes from `summary.json`.

## 7. Budget (real calls, cap $10)

Measured cost per board on `LLM_MODEL` = Gemini 3.8 Flash (`data/llm_usage.jsonl`, 26 Nov 2026):
`fewshot_rank` ≈ **$0.0016**, `cot_rank` ≈ **$0.0032**. The bandit family and the controls cost $0.

| Run | Boards (per LLM learner) | ≈ Cost |
|---|---|---|
| Qualifiers, LLM learners on a fixed subset: League + Treasure + Plot Twist, 5 archetypes × 3 seeds × 25 rounds each | 1,125 | few-shot $1.8 + CoT $3.6 = **$5.4** |
| Stress Lab, LLM learners: noise 0.2 and situational storm only, 5 × 2 × 25 | 250 | **$1.2** |
| Method Actor: 3 finalists × 12 backstories × 10 boards × 2 seeds; the actor (~$0.002 per board) + any LLM finalist | 240 | **$1–2** |
| Blind Taste Test: real use, a few boards per person (quest writing included, ~$0.06 per board) | ~220 boards in total | **covered by the app budget**, not this cap |
| **Total** | | **≈ $8–9 of $10** |

Rules:
- every run announces its estimate first;
- `eval/run.py --dry-run` measures the real cost of 10 boards before a full run;
- identical calls are cached on disk (prompt hash), so a re-run costs nothing;
- the run stops if the cap would be crossed.

The LLM learners' Qualifier subset is smaller than the bandit family's (5 vs 205 travellers), and the report says so.

## 8. How it is built (9 Dec 2026)

`eval/` (layout, commands, stop/resume, costs: `eval/README.md`; decisions #137, #138). Tests:
`backend/tests/test_eval_harness.py`. They check the answer model on known θ\*, metrics on hand-computed cases, that the
oracle beats random, that the same seed gives the same result, that `passthrough` leaves θ unchanged, that situational
declines never move θ, and that an interrupted, resumed run equals an uninterrupted one. New dependencies: `matplotlib`,
`scipy` (pinned in `requirements.lock`). Not built yet: L6 with the real card writer (`--writer real`), the human Blind
Taste Test tooling (optional since #136), and the replay of real logs (§3.9).

## 9. Open questions for the team

1. Do we agree on the weights in §4 (vote before running)?
2. 3 finalists, or 4 if the qualifier scores are close?
3. Human trial: who can each of us recruit, and when (each person needs ~40 minutes)?
4. Taipei only, or Tokyo too (its pool would double the free simulation runs, not the cost)?
5. Do we wait for fusion (T7) before the Qualifiers, or run it later as a challenger?
