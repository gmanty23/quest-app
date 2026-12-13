# Milestone 4 report, §2 Technical evaluation: outline for the learner part (draft, 11 Dec 2026)

> **13 Dec 2026: the written §1 + §2 is `docs/report/M4_REPORT_S1_S2.docx`** (text copy `docs/report/s1_s2.md`, DECISIONS #150). This outline is the background.

Owner: Gonzalo. Sources: `docs/LIVE_TRIALS_REPORT.md` (all numbers), `docs/M4_FAILURE_CASES.md`, design
`docs/LEARNER_TRIALS.md`. Results page (charts to copy into slides):
https://claude.ai/artifact/KWsUfKfvmhyoPvRWNXDb5i. Figures: `docs/live_runs/trials_figures/`.
Everything here is a **simulation**: say so in the first sentence of §2 and in every figure caption.

Budget: §2 has 3–4 pages, and it also has to hold the harness tests (Claim 4). So the learner part gets **~2 pages**:
three claims, one figure each. Everything else goes to the appendix.

## 2.1 Merged test-case table (Flori's §2.1 + ours, 13 Dec 2026, DECISIONS #145)
Flori wrote §1 (objectives, features, RQs) and the first 6 rows (her Task / Input / Expected output / How measured,
shortened here). Rows 7–15 are our test cases that her table did not have. Every row now has a result. Keep her §1
with three wording fixes: the LLM rankers are few-shot, chain of thought, **fusion** and the direct baseline; the app has
**no time-window constraint** (a free-text time limit is a soft hint); a suggested interest ("Hidden Food Stalls") is
an example, not a guaranteed output.

| # | Case (kind) | Input | Expected output | How measured | Result (source) |
|---|---|---|---|---|---|
| 1 | Typical board (typical) | traveller's interests, place, situation, Wikipedia research | 12 → 6 cards (3 + 2 + 1), real places, cited facts, nothing generic | places found on the map, generic titles, slot split, facts vs sources (judge) | places found 100 % shown (direct prompt 78 %); generic titles 0 % (7 %); 3 + 2 + 1 on every scenario board (27/27); claims backed by a source 27 % (direct 13 %), false 0 (direct 3) (H1, grounding, S1–S3) |
| 2 | Context shift (challenging) | Da'an Forest Park; rain on/off; an outdoor mission abandoned for a dinner in 1 h; "I don't like hiking" typed | 0 outdoor in rain, outdoor back after; hiking θ unchanged by the abandon; hiking down only on the dislike | judge labels per board, θ deltas from the state, vs the direct prompt told the same story | rain 0 outdoor 3/3, back 3/3; abandon Δθ = 0 3/3. **Fails:** the typed dislike was lost (code bug, F15: hiking stays, 0/3; direct 3/3; fixed, #147: 0 hiking cards after the dislike in a re-run); the time limit does not shape the board (F16) (S1) |
| 3 | Learning loop (typical) | Ximending; 5★ + "want more hidden food stalls" | gradual rise, a food suggestion, next board not all food | θ, suggested interests, cards per interest on the next board | θ 0.80 → 0.98 (two steps of ≈ +0.09); "Hidden Food Stalls" suggested 3/3 and already probed; next board 4/6 non-food (S2) |
| 4 | Method comparison (typical) | same trips, same answers for every learner | ranked learners on hit rate, discovery, recovery, cost | L1–L7 (simulation) | fusion 0.828, bandits 0.771–0.798, direct prompting 0.702, static 0.678 (15 trips); no single winner under equal weights (LIVE_TRIALS_REPORT) |
| 5 | Stress (challenging) | Taipei Main Station; 5 boards declined in full, "too touristy", then restore + "board game cafés" | no repeated places, fresh themes, usable boards, recovery | repeats, themes, board size, cards on restored/new interests | 0 repeats 3/3; 6 cards every board; ≥ 1 new theme per round; "Avoid touristy spots" hint, headline sights 9/18 → 2–5/12. **Partial:** recovery 2–4/6 (F17) (S3) |
| 6 | Place check edge cases (challenging) | 52 names: other spellings, Chinese names, typos, look-alikes, invented, districts | real places kept at the right spot, invented / wrong ones not shown as exact | outcome vs landmark truth (≤ 0.6 km) | right spot 20/29 (14/29 before a cache bug fix, F11); districts dropped 5/5; **invented shown as approximate 11/12** (F12); look-alikes wrong 3 (F13) (H3) |
| 7 | Niche tastes (challenging) | Edward Yang films, zines, brutalism … | real, specific places | places found, off-interest (judge) | direct prompt finds 60–83 % of its places, the app 100 % shown (H1 h2–h4) |
| 8 | Another city (generalisation) | Tokyo, case 1's interests | same quality | as H1 | 100 % shown vs direct 83 % (H1 h8) |
| 9 | Tired, stay within 1 km (challenging) | Beitou anchor, "tired" | 0 cards beyond 1 km | map distance | app 0 %; direct prompt 20 % too far (H1/H2 h6) |
| 10 | Rain + social battery 1 (challenging) | outdoor tastes | 0 outdoor, 0 social | judge labels | violations 21 % app (social only; writer–judge κ 0.56), 27 % prompt alone, 17 % direct; outdoor removed by code (h5) |
| 11 | Budget only (challenging) | shopping + fine dining | 0 over budget | judge cost label | 0 % app (h7) |
| 12 | Free-text decline reasons (challenging) | 40 reasons, 5 languages, typos, mixed | situational never taught as taste | vs labels written before | LLM 40/40 in 3/3 runs; keyword rule teaches 75 % of situational reasons as dislikes (H5) |
| 13 | Situational storm + no-split ablation (challenging) | half the answers are situational declines | situational answers teach nothing | hit rate, Mirror τ, loves avoided | split on: 1 % loves avoided; off: 97 %, −0.04 hit rate (Claim 2) |
| 14 | Taste drift, noise, sparse, fussy, conjunctive (challenging) | simulated travellers | graceful degradation, recovery | L3 recovery, L4 robustness | see LIVE_TRIALS_REPORT (fusion within ±0.01 of the bandits on 28 drift trips) |
| 15 | Secret interests (challenging) | loves never typed | found by probes | rounds to discovery | fusion 2.74 rounds, UCB 2.92 (L2) |

## 2.1b Learner part: task and test cases (~0.5 page)
- **Task:** from 12 candidate quests per round, the learner picks 3 exploit + 2 probe cards. Over 25 rounds it
  must learn which interests the traveller really likes.
- **Input:** the traveller's typed interests (Trip DNA), and after each board their answers: accept, "not
  interested", a situational decline (tired / raining / too far), or no answer.
- **Expected output:** more accepted exploit cards (hit rate) as the trip goes on; discovery of interests the traveller never typed;
  recovery when the taste changes; a learned ranking close to the true one.
- **Test cases (list each one in the appendix):** the 5 hand-written archetypes (A niche, B quiet foodie, C noisy,
  D shifter, E likes pairs only together) × the conditions clean, drift, noise 0.1/0.2/0.4, sparse,
  fussy, conjunctive, storm. On top of that, 200 Monte Carlo travellers for statistical power. Typical = clean; challenging =
  the rest.
- **Why a simulation:** the ground truth (the hidden taste θ*) is known, which makes an oracle ceiling and regret
  possible. The same trips and random draws for every learner make it a paired design.

## 2.2 Baselines (~0.5 page)
Four families of comparison, each answering one question. Every baseline plays **the same trips, seeds and answers**
as the learner it is compared with (paired design); the AI ones on the 15 archetype trips (5 archetypes × 3 seeds).

| Family | Baseline | What we expect to learn |
|---|---|---|
| Anchors | Random board (floor = 0) | any learner must beat chance |
| | Oracle (ceiling = 100), knows θ* | how much is left to learn; puts every score on a 0–100 scale |
| No learning | Static prior (typed interests, never updates) | what the app does without a learner |
| **Direct prompting** (the brief's baseline) | **GPT-5.6 Terra with the whole answer history** | the strongest realistic alternative, what ChatGPT would do: the same model that writes our cards, the strongest we have, reading everything a chat would see |
| | Gemini 3.8 Flash, same prompt (alternative model) | does a cheaper model from another family change the picture? Played clean **and storm** (the 6th test case: half the answers are situational declines) |
| Prompting strategies | few-shot, chain of thought (our own AI learners) | does a better prompt fix direct prompting without explicit learning? |
| Components | fusion vs its halves (bandit, few-shot); the no-split ablation (`storm_nosplit`) | which part of the method carries the gain; our key design decision switched off |

Result in one line: direct prompting is level with "no learning" on every case it played
(clean: Terra 0.702, Flash 0.708 vs static 0.678; storm: Flash 0.691 vs static 0.681, bandits 0.737–0.778, fusion 0.798).
Caveat to state: the AI baselines rest on 15 trips; the free learners on 1,025.

## 2.3 Metrics (~0.5 page)
Primary: **hit rate** (accepted / shown exploit cards, rounds 6–25). Also: rounds to discover a secret love
(L2), recovery rounds after a taste switch (L3), stress hit rate (L4), Kendall τ between learned and true
ranking (L5), calibration (ECE), $ / board and latency, pass^3 stability. All were defined before the runs
(`docs/LEARNER_TRIALS.md`, 29 Nov–9 Dec). The aggregation weights were **not** fixed in advance (see open items).

## 2.4 Results: three claims
**Claim 1. Explicit learning beats a strong LLM reading the raw history.**
On the same 15 trips the ChatGPT-style baseline reaches a hit rate of 0.702. That is not distinguishable from the static
prior (0.678). Fusion reaches 0.828 (Holm p = 0.002) and the bandits 0.771–0.798 (4 of 6 significant). Gemini Flash: 0.708.
The model is not the limit; the missing memory of what the traveller answered is.
Figure: results page, "Our learners vs the ChatGPT-style baseline".
Limitation: 15 trips, wide intervals. Report it as strong indicative evidence.

**Claim 2. The situational/taste split is necessary.**
On 1,025 storm trips, teaching "tired / raining / too far" as dislikes costs every bandit 0.04 hit rate
(p < 0.001). The learned ranking collapses (τ 0.62 → 0.33), and **97 % of true loves end up "avoided"** (1 % with the
split). This is the AI-harness decision we can defend best with data.
Figure: `F17_split_ablation.png`, or the results page's before/after bars.
Limitation: in the app an LLM classifies free-text reasons, and its error rate is not measured here (test H5).

**Claim 3. No single winner: fusion for accuracy, bandits for cost and robustness.**
Fusion recommends best on 40 clean trips (0.865 vs 0.820–0.841 for every bandit, all Holm p ≤ 0.013). It costs $0.002
and ~3 s per board, and it is level with the bandits under taste drift (28 trips, ±0.01). Under equal weights the
scoreboard is a close call (71.5 / 71.5 / 68.7, P(win) 0.40 / 0.35 / 0.25), and the winner flips with the weights.
Figures: `F18_power.png` and the weight-sensitivity chart. Optional: `F13_pareto.png`.
Limitation: see below.

**Failure cases (½ column):** a pointer to the table (F1–F10), with 3 named in the text. F2 (a strong LLM alone does not
learn), F4 (LLM-simulated travellers accept ~85 % of anything, so L6 is invalid), F8 (a metric bug we caught:
regret "better than the oracle").

**Limitations (must be in the text):**
- Simulated travellers answer with the same logistic model the bandit assumes, so the setup favours the bandit
  family. L6 was meant to check this with LLM travellers reading card text, but it came out invalid (F4).
- The AI learners ran on fewer trips (15; fusion 40/28) because of cost.
- The catalogue and actor backstories were not reviewed by the team.
- The weights were set after the runs. We report the sensitivity table instead of one winner.

### Claim 4 (draft, harness tests H1/H2/H5): the LLM writes and classifies; code checks
8 frozen cases × 3 runs × 3 arms, all written by the same model (GPT-5.6 Terra). Every card is labelled by an independent judge
(Gemini Flash), so no violation is scored on the writer's own tags. Source: `docs/LIVE_HARNESS_REPORT.md`.
- **Real places:** the direct prompt names places the map finds 78 % of the time; our prompt with research 97 %. The
  traveller sees only places that were found.
- **Hard rules:** cards shown break a rule 4 % of the time with the harness, 9 % with the same prompt before the code checks, 12 %
  with the direct prompt. The direct prompt sent a tired traveller beyond 1 km on 20 % of its cards. Without research the
  prompt alone breaks 30 %.
- **Decline reasons:** the LLM classifier got 40/40 right in every run; a keyword rule teaches 75 % of situational reasons
  as dislikes. This is the error Claim 2 shows is costly.
- **Honest limits:** personalisation and headline sights are the same in every arm. The direct prompt is 3× cheaper and
  2.4× faster. What survives the code checks is "too social for battery 1", where the writer's tag and the judge disagree
  (κ 0.56). One judge model; a human check (J0, 24 cards) agrees on rain (κ 0.73) but not on social level (κ 0.18): the social numbers are the judge reading, possibly under-counting "too social"; cost and interest unchecked. The judge rubric was corrected once (v1 → v2) and both results are reported.
- Figure: grouped bars, rule violations and places found per arm (results page, section "Harness tests").

## Appendix (not counted)
- Test-case table: archetype × condition → input, expected behaviour, hit rate per learner (to build; free,
  from `eval/results/full-real/units/`).
- The full generated report (`eval/results/full-real/REPORT.md`), the failure table, and the prompts of the AI learners.

## Open items for the team (decide before 16 Dec)
1. **AI-harness tests: run on 11 Dec (H1/H2/H5, $3.11, `docs/LIVE_HARNESS_REPORT.md`).** Decide where they go: a 4th claim in
   §2.4 (draft below, ~0.5 page) or a separate §2.5. J0 run on rain + social level (#149): rain agrees (κ 0.73, the judge is the stricter one); social level does not (κ 0.18) and is not ground truth; cost and interest unchecked.
2. **Weights: decided 13 Dec (#146):** keep "no single winner": fusion is the best recommender, the bandits the best for the lowest price.
3. **Default learner: decided 13 Dec (#146):** `al_entropy`, the best bandit.
4. **User study (§3) risks, from the 11 Dec notes:**
   - 5 minutes per condition is too short for learning to show (the bandit needs ~5 boards).
   - "Accepted / completed quests" has no direct counterpart in ChatGPT, so define what counts as one.
   - The objective metrics are copied from the brief and need definitions.
   - Write the hypotheses before the sessions.
   - "Motivates exploring" needs a measurable dependent variable, for example the number of quests a participant would actually do,
     or a 1–7 intention item.
5. **Scenario-test findings (13 Dec, #145):** F15 is fixed (#147: a typed dislike makes the interest avoided). Still to
   decide: report F16 (no time-window constraint) as future work.
6. **Flori's §1** stays as written, with the three fixes listed above §2.1; ask her to check the merged table.
