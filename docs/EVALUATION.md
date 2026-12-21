# Technical evaluation (Milestone 4)

This is §1 and §2 of the Milestone 4 report (evaluation objectives and technical evaluation) together with its appendices, which the report itself does not carry.

Where the numbers come from: the evaluation scripts in this repository, `eval/` for the learner trials (Results 2 and 3, how to run: [`eval/README.md`](../eval/README.md)) and `backend/scripts/harness_eval.py`, `scenario_eval.py` and `place_check_eval.py` for the cards, the whole-app stories and the place test. Their result files, raw logs and a copy that recomputes every number offline are in the supplementary materials, supplied separately.

**Contents:** [1. Objectives](#1-evaluation-objectives) · [2. Technical evaluation](#2-technical-evaluation) · [A. Test cases](#appendix-a-test-cases) · [B. Detailed results](#appendix-b-detailed-results) · [C. Whole-app checks](#appendix-c-whole-app-checks-failure-cases-and-the-place-test) · [D. The AI judge](#appendix-d-the-ai-judge) · [E. How the learning methods work](#appendix-e-how-the-learning-methods-work)

## 1. Evaluation Objectives

Quest Companion is a travel companion for people who are already in a city. It shows a *board* of six short real-world missions, called *quests*. The traveller accepts or declines each card, and the next board adapts to what they like and to their situation today.

**What we mean by a preference.** A preference is a *score from −2 (dislikes) to +2 (loves) for each of the traveller's interests*, such as temples or street food, together with how much evidence supports it. Today's situation (rain, tiredness, budget, social energy) is deliberately **not** a preference: it changes only today's board. Table 1 shows how each action becomes a learning signal; Appendix E gives the exact update.

*Table 1. What the traveller does, and what the learner is told.*

| Traveller's action | Learner is told |
|---|---|
| Accepts a card / declines it as “not interested” | Liked (1) / not liked (0) |
| Rates a finished quest, 1–5 stars | A value from 0 to 1 |
| Declines: tired, raining, too far, too expensive | Nothing; today's board is filtered |
| Declines with a typed reason | An AI sorts it first: as above |
| Drops an interest, or does not answer | Nothing |

**How the scores are used.** Every board is planned from them. The 3 interests with the highest scores become *safe bets*, and 2 interests the app knows least about become *test cards*. A sixth card, the *wildcard* (“something new”), proposes an interest the traveller has not mentioned at all; code adds it, the same for every learner. An AI model writes candidate quests for these interests, and code checks them and ranks them by the scores. Each answer then moves the scores of the card's interests (Appendix E, Figure E1).

The app is designed to offer three advantages over a general chatbot, each resting on a technical decision: **trusted suggestions**, because the AI writes cards inside a *harness* (Wikipedia research first, code checks after); **preferences that improve with use**, kept by a separate *learner* that the traveller can see and correct; and **today not confused with preference** (Table 1). Our research questions:

- **RQ1 (harness).** Does the harness write better cards than the same AI model with a plain prompt, and at what cost?
- **RQ2 (learner).** Which method learns a traveller's preferences best? Does a separate learner beat an AI model that reads the whole history?
- **RQ3 (today or preference).** What happens if “not today” is learned as “I do not like this”?

## 2. Technical Evaluation

### 2.1 Experimental Setup, Tasks & Test Cases

**This section is not the user study.** No study participant appears in it. Here we test whether the AI and the learner *work*, using fixed test cases and simulated travellers whose right answer we know. The user study (report §3) asks whether the app *helps real people*, who come with no answer key (Table 2).

*Table 2. The two evaluations answer different questions.*

|  | Technical evaluation (§2) | User study (report §3) |
|---|---|---|
| Who answers | Simulated travellers and fixed cases | Real participants |
| What is “right” | Known in advance: hidden preferences, a rule, a map | No answer key: their opinions and choices |
| Length | 25 boards per simulated trip | Two rounds per system |
| It can show | Which method works better, and why | Whether people find the app useful |

**Simulated travellers.** To measure learning we must know the true preferences, and nobody can read them from a real person. So each simulated traveller has *hidden preferences*: a score from −2 to +2 for each of 16 interests, as in §1. They are small programs that follow a formula (Appendix E, E5), not AI models. We wrote 5 by hand to cover typical and difficult characters, and generated 200 at random. Our running example is the *temple lover*, one of the five. They love temples, tea houses and hot springs, but tell the app only about temples, tea and history (Figure 1).

**One time step is one board.** The learner picks 5 cards: 3 safe bets and 2 test cards. The traveller answers, the learner updates its scores, and the next board follows. One trip is 25 boards. The better a card fits the hidden preferences, the more likely it is accepted, but chance always plays a part. About one card in ten is declined because of the day (tired, raining, too far), and about one in ten gets no answer. The cards come from a fixed list, so no AI writes them, and the wildcard is left out, because it is the same for every learner.

![Figure 1. One simulated trip of the temple lover. The app sees only the answers.](images/evaluation/fig1_setup.png)

*Figure 1. One simulated trip of the temple lover. The app sees only the answers.*

**The ideal result: “knows the truth”.** As a ceiling we run a method that is *given* the hidden preferences. It plans every board around the truly loved interests and shows the cards most likely to be accepted. Even it does not reach 100 %: a loved card is still declined now and then by chance. On our trips it reaches about 85–90 % of safe bets accepted. The floor is “no learning”, which always plans from the typed interests. A good method moves from the floor towards the ceiling.

**How many trips.** All 205 travellers play 5 trips each: 1,025 trips. AI calls cost money, so the AI-only methods played 15 (the 5 handwritten travellers, 3 times each) and the combined method 40; the main comparison uses the same 15 trips for all. We dropped a test with 12 AI-played travellers: they accepted random suggestions more often (88 %) than ones chosen with knowledge of their preferences (76 %).

**Fixed cases.** Writing cards and sorting typed reasons need no simulated travellers: 8 fixed situations × 3 runs (e.g. rain, tired, small budget, Tokyo) and 40 typed reasons × 3 runs. Appendix A lists all 15 test cases with input, expected output and result. We fixed cases and labels before the runs, and drafted them with an AI assistant.

### 2.2 Methods Compared

For the cards we compare the **app's harness** with a **plain prompt**: the same AI model (GPT-5.6 Terra) with the same facts, but no research and no code checks. We also remove the research and the checks one at a time (Appendix B). For learning we compare three kinds of method, plus the floor and the ceiling (formulas and prompts: Appendix E):

- **No-AI learner.** It keeps the scores of §1. An accept raises the score of the card's interests and “not interested” lowers it, more strongly when the answer surprised it. Safe bets come from the highest scores, test cards from the interests with the least evidence. In textbook terms it is a *contextual bandit*, a method that balances using what it knows with trying what it does not. Its 6 versions differ mainly in how they pick test cards; the app's default picks the ones it can predict least.
- **AI only (“AI rankers”).** An AI model reads every past answer and gives each candidate card a fit score from 0 to 100, and the best cards are shown. It keeps no scores of its own, so the interests the cards are written about never change. We test 4 versions: a plain prompt with two models, a prompt with examples, and one that reasons step by step.
- **Both combined (“fusion”).** A weighted average of the two fit estimates. The AI counts more while the learner has little evidence, and less as evidence grows.

For RQ3 we turn the split off: every “not today” then counts as “not liked”. For typed reasons the alternative is a keyword rule.

### 2.3 Evaluation Metrics

*Table 3. Each metric, the ground truth it is measured against, and its ideal value.*

| Metric (result that uses it) | Ground truth | Ideal |
|---|---|---|
| **Breaks a hard rule** (1): cards outdoors in rain, too social, over budget or beyond 1 km, in the 3 situations with such rules | Code (distance); AI judge | 0 % |
| **Fact backed by a source** (1): factual claims that the research states | AI judge | 100 % |
| **Place found on the map** (1): cards whose place the map service locates | Map service | 100 % |
| **Safe bets accepted** (2, 3): accepted ÷ answered safe bets, boards 6–25, “not today” not counted | Simulated answers | ≈ 85 %, the ceiling |
| **Hidden love found** (2): a loved, never-typed interest accepted by board 5 | Hidden preferences | 100 % |
| **Loves wrongly avoided** (3): truly loved interests the learner ends up avoiding | Hidden preferences | 0 % |
| **Reasons sorted correctly** (3): typed reasons put in the right group | Labels written before | 100 % |
| **Cost** (1, 2): dollars and seconds per board | Usage log | Low |

Reading a card needs judgement, so a second AI model from another company (Gemini 3.8 Flash) labels the cards without knowing who wrote them. We checked this judge: one team member labelled 24 cards blind. They agreed on 88 % for “works in the rain”, so we trust that label, but on only 58 % for “how social is it”, so we do not treat that one as truth (rubric and check: Appendix D). Statistical tests are described in Appendix B.

### 2.4 Results & Discussion

| | Question | Main number | Verdict |
|---|---|---|---|
| **Result 1** | `cards` Harness or plain prompt? | rules broken 4 % vs 12 %; facts backed 27 % vs 13 %; $0.049 vs $0.016 and 50 s vs 21 s per board | harness safer, slower, dearer |
| **Result 2** | `learner` Which method learns best? | safe bets accepted: fusion 83 %, no-AI bandits 77–80 %, AI only 70–73 %, no learning 68 % (ceiling 85 %) | separate learner wins; no single winner |
| **Result 3** | `learner` Must "not today" be kept apart? | loves wrongly avoided: 1 % with the split, 97 % without | clearest result |

**Result 1 (RQ1): the harness puts every place on the map and keeps the rules better, but it is slower and more expensive.**

With the plain prompt, 78 % of the cards name a place the map service finds; with our prompt and its Wikipedia sources 97 %, and after the code checks 100 %: every card the app shows is on the map (Figure 2). The largest gain is on niche interests. For a traveller into indie culture, 60 % of the plain prompt's places are on the map, against 100 % with sources.

![Figure 2. The same AI model with a plain prompt, with our prompt and its sources, and after the code checks (what the app shows). 8 situations × 3 runs.](images/evaluation/fig2_harness.png)

*Figure 2. The same AI model with a plain prompt, with our prompt and its sources, and after the code checks (what the app shows). 8 situations × 3 runs.*

In the three situations with hard rules (cases in Appendix A, each part removed in turn in Table B2), 12 % of the plain prompt's cards break one, 9 % with sources and 4 % after the checks: 11 of 90 cards against 3 of 68, so the sample is small. The type of mistake matters more: the plain prompt sent a tired traveller too far and proposed outdoor quests in the rain. The app did neither, because code removes such cards. All 3 remaining cases are “too social”, the label on which our judge is weak.

The sources also help the facts. Twice as many claims are backed by a source (27 % against 13 %), and the judge found no false one, against 3 with the plain prompt. Still, most claims cannot be traced to a source, so “checked” does not mean “fact-checked”. The price is time and money: a board takes 50 s with the harness against 21 s with the plain prompt (2.4 times as long) and costs three times as much ($0.049 against $0.016 a board), and it does not make cards more personal (3–6 % off-topic in every version). *For the design:* put rules that can be computed into code.

**Result 2 (RQ2): a separate learner beats the AI alone, and combining both works best.**

On the same 15 trips, travellers accept 83 % of the safe bets when both are combined, close to the ceiling of 85 % (Figure 3). The no-AI learner reaches 77–80 % and the AI alone 70–73 %, little more than the floor of no learning (68 %). The lead over the plain AI prompt is statistically significant for the combined method and for 4 of the 6 no-AI versions, but not for our app's default (all 14 methods: Figure B1 and Table B1).

![Figure 3. Left: true chance of acceptance, smoothed over 5 boards (40 trips; dashed: AI only, plain prompt, 15 trips). Right: share really accepted, same 15 trips for all; in brackets, the number of versions.](images/evaluation/fig3_learning.png)

*Figure 3. Left: true chance of acceptance, smoothed over 5 boards (40 trips; dashed: AI only, plain prompt, 15 trips). Right: share really accepted, same 15 trips for all; in brackets, the number of versions.*

Why does the AI alone gain so little? Not because it misreads the traveller. After 25 boards it rated hot springs highly for the temple lover, and history low. But it can only *rank* the cards it is given, and the app kept writing cards about temples, tea and history. Our learner also *changes what is written*: on all five of the temple lover's trips, hot springs had replaced history by the last board. So this test compares ranking with ranking plus steering. It does not prove that an AI model cannot learn preferences.

Learning takes time. Over all 1,025 trips, our default learner is only 4 points above the floor at board 5, but 17 at board 10, so a user session of two rounds can hardly show it. Hidden loves are found early: by board 5 one is accepted on 94 % of trips (random boards: 67 %). *For the design:* there is no single winner. The combined method recommends best but needs an AI call of about 3 s per board, which repeats its top three cards only 65 % of the time. The no-AI learner is free, instant and close behind, so it is our default.

**Result 3 (RQ3): if “not today” is learned as “never”, the app stops working.**

We took trips on which half of all cards are declined because of the day, and turned the split off. The learner then avoids 97 % of the interests the traveller truly loves, against 1 % with the split (Figure 4; statistics in Appendix B). The temple lover ends up avoiding temples, tea *and* hot springs on every trip. Soon nothing is left to suggest, and travellers accept 18 quests per trip instead of 37.

Safe bets accepted alone would have hidden this: it falls by only 4.5 points, because it cannot count cards that were never shown. The split also needs the AI to sort typed reasons correctly, and it did: all 40, in all 3 runs, including typos and five languages. Appendix A lists the reason test. A keyword rule would have taught 75 % of the “not today” reasons as dislikes. *For the design:* this is our clearest result, and the split costs one small AI call per typed reason.

![Figure 4. Our default learner with the split between today and preference on and off. 1,025 trips each.](images/evaluation/fig4_split.png)

*Figure 4. Our default learner with the split between today and preference on and off. 1,025 trips each.*

**The whole app.** We also played three scripted stories through the real app (change of plans, learning, 30 declines in a row). 12 of 17 checks passed in every run. The failures, such as a typed dislike that our code lost (since fixed) and no rule for a time limit like “dinner in an hour”, are in Appendix C.

**Limitations.** The simulated travellers follow a formula similar to the one our learner assumes, which may favour it. They can rank methods, but cannot predict how real people will answer. The AI-only results rest on 15 trips and the card tests on 3 runs per case, almost all in Taipei. One AI judge labelled the cards, checked by one person on two labels. Whether people like the suggestions is a question for the user study (report §3).

## Appendix A. Test cases

S1–S3 are the scripted stories of Table C1. Hit rate = safe bets accepted. Fusion = both combined; bandit = the no-AI learner; θ = the learner's score for an interest (§1); Δθ = its change; κ = Cohen's kappa (agreement beyond chance; 1 = perfect).

*Table A1. All 15 test cases (1–6 from the team's first draft, 7–15 added).*

**Tags.** Kind: `typical` · `challenging` · `generalisation`. What is tested: `cards` (the harness writes them) · `learner` (simulated trips) · `whole app` (scripted stories S1–S3) · `places` (the map check) · `reasons` (sorting typed decline reasons). Outcome: `pass` · `partial` (some checks failed, named in the result) · `compared` (a ranking, no pass mark).

**At a glance:** 10 `pass` · 4 `partial` (cases 2, 5, 6, 10) · 1 `compared`.

| # | Case | Tags | Input | Expected output | Result |
|---|---|---|---|---|---|
| 1 | **Typical board** | `typical` `cards` | traveller's interests, place, situation, Wikipedia research | 12 → 6 cards (3 + 2 + 1), real places, cited facts, nothing generic | `pass` places on the map 100 % shown (plain prompt 78 %); generic titles 0 % (7 %); 3 + 2 + 1 cards on every scenario board (27/27); claims backed by a source 27 % (13 %); false claims 0 (3) |
| 2 | **Context shift** | `challenging` `whole app` | Da'an Forest Park; rain on/off; an outdoor mission abandoned for a dinner in 1 h; "I don't like hiking" typed | 0 outdoor in rain, outdoor back after; hiking θ unchanged by the abandon; hiking down only on the dislike | `partial` no outdoor card in rain 3/3, back after 3/3; abandoning: Δθ = 0, 3/3. **Failed:** the typed dislike was lost (code bug, 0/3; plain prompt 3/3; fixed, 0 hiking cards in a re-run); the time limit does not shape the board (S1) |
| 3 | **Learning loop** | `typical` `whole app` | Ximending; 5★ + "want more hidden food stalls" | gradual rise, a food suggestion, next board not all food | `pass` θ 0.80 → 0.98 in two small steps; "Hidden Food Stalls" suggested 3/3 and tested on the next board; 4 of 6 next cards not food (S2) |
| 4 | **Method comparison** | `typical` `learner` | same trips, same answers for every learner | ranked learners on hit rate, discovery, recovery, cost | `compared` fusion 83 %, bandit versions 77–80 %, plain AI prompt 70 %, no learning 68 % (15 trips); no single winner when cost and other criteria count equally |
| 5 | **Stress** | `challenging` `whole app` | Taipei Main Station; 5 boards declined in full, "too touristy", then restore + "board game cafés" | no repeated places, fresh themes, usable boards, recovery | `partial` 0 repeats 3/3; 6 cards on every board; at least 1 new theme per round; headline sights 9/18 → 2–5/12. **Failed:** recovery 2–4 of 6 cards (S3) |
| 6 | **Place check edge cases** | `challenging` `places` | 52 names: other spellings, Chinese names, typos, look-alikes, invented, districts | real places kept at the right spot, invented / wrong ones not shown as exact | `partial` right spot 20/29 (14/29 before a bug fix); districts dropped 5/5; **11/12 invented names kept as approximate**; 3 of 4 look-alikes placed wrongly or on the other place |
| 7 | **Niche tastes** | `challenging` `cards` | Edward Yang films, zines, brutalism … | real, specific places | `pass` plain prompt finds 60–83 % of its places, the app 100 % shown |
| 8 | **Another city** | `generalisation` `cards` | Tokyo, case 1's interests | same quality | `pass` 100 % shown vs plain prompt 83 % |
| 9 | **Tired, stay within 1 km** | `challenging` `cards` | Beitou anchor, "tired" | 0 cards beyond 1 km | `pass` app 0 cards too far; plain prompt 6 of 30 (20 %). Distance is only known for places on the map or placed at their neighbourhood |
| 10 | **Rain + social battery 1** | `challenging` `cards` | outdoor tastes | 0 outdoor, 0 social | `partial` rule broken: app 21 % (only "too social", where judge and writer often disagree, κ 0.56), our prompt before the checks 27 %, plain prompt 17 %; code removed every outdoor card |
| 11 | **Budget only** | `challenging` `cards` | shopping + fine dining | 0 over budget | `pass` 0 % in both versions (judge's cost label, not human-checked) |
| 12 | **Free-text decline reasons** | `challenging` `reasons` | 40 reasons, 5 languages, typos, mixed | situational never taught as a preference | `pass` AI: 40/40 in 3/3 runs; a keyword rule teaches 75 % of the "not today" reasons as dislikes |
| 13 | **Situational storm + no-split ablation** | `challenging` `learner` | half the answers are situational declines | situational answers teach nothing | `pass` with the split 1 % of loves avoided; without it 97 %, and 4.5 points fewer safe bets accepted |
| 14 | **Preference drift, noise, sparse, fussy, conjunctive** | `challenging` `learner` | simulated travellers | graceful degradation, recovery | `pass` fusion and the bandit versions within 1 point on the 28 trips where the preferences change |
| 15 | **Secret interests** | `challenging` `learner` | loves never typed | found by probes | `pass` first accepted after 2.7 boards (fusion) and 2.9 (bandit, UCB) on average |

## Appendix B. Detailed results

*Statistics.* All methods played the same trips, so differences are paired. We use the Wilcoxon signed-rank test, because the differences need not follow a normal distribution, with Holm's correction for testing several methods, and bootstrap 95 % confidence intervals.

![Figure B1. Every method (bandit = no-AI learner; probe = test card) against the plain AI prompt (GPT-5.6 Terra), same 15 trips, boards 6–25. Lines: 95 % confidence interval of the paired difference. A line that does not touch 0 is not proof on its own: the corrected p-values are in Table B1.](images/evaluation/figA1_learners.png)

*Figure B1. Every method (bandit = no-AI learner; probe = test card) against the plain AI prompt (GPT-5.6 Terra), same 15 trips, boards 6–25. Lines: 95 % confidence interval of the paired difference. A line that does not touch 0 is not proof on its own: the corrected p-values are in Table B1.*

*Table B1. All 14 methods on the same 15 trips. Preference match: Kendall's τ between learned and hidden preferences (1 = same order, 0 = unrelated). p: against the last AI-only row, Holm-corrected.*

| Method | Safe bets accepted | Preference match | $ per board | p |
|---|---|---|---|---|
| Knows the truth | 84.7 % | 1.00 | 0 | not tested |
| Both combined (fusion) | 82.8 % | 0.62 | 0.0012 | 0.002 |
| No-AI learner, random test cards | 79.8 % | 0.66 | 0 | 0.034 |
| No-AI learner, Thompson sampling | 78.1 % | 0.63 | 0 | 0.034 |
| No-AI learner, no exploration | 77.5 % | 0.68 | 0 | 0.007 |
| No-AI learner with pairs of interests | 77.3 % | 0.66 | 0 | 0.007 |
| No-AI learner, UCB | 77.1 % | 0.62 | 0 | 0.181 |
| No-AI learner, most uncertain card (default) | 77.1 % | 0.68 | 0 | 0.106 |
| AI only, step by step | 72.8 % | 0.34 | 0.0039 | 0.675 |
| AI only, with examples | 71.8 % | 0.47 | 0.0022 | 0.715 |
| AI only, plain prompt, Gemini 3.8 Flash | 70.8 % | 0.52 | 0.0043 | 0.720 |
| AI only, plain prompt, GPT-5.6 Terra | 70.2 % | 0.61 | 0.0149 | – |
| No learning | 67.8 % | 0.32 | 0 | 0.675 |
| Random boards | 67.3 % | 0.00 | 0 | 0.365 |

*More trips.* On the 40 trips that the combined method played, it reaches 86.5 %, against 82–84 % for the no-AI versions. On 28 trips where the preferences change at board 12, they are equal (80.3 % against 81.1 % for our default). Test cards hardly matter: without exploration a hidden love is also accepted by board 5 on 94 % of trips.

*The split.* Safe bets accepted: 80.4 % with and 76.0 % without it (difference 4.5 points, 95 % CI 3.3–5.8, p < 0.001). Preference match falls from 0.63 to 0.33. At board 25 the learner has no card left on 89 % of trips (0.1 % with the split).

*Table B2. The harness, one part at a time (8 situations × 3 runs). Place on map as counted in the test.*

| Version | Breaks a rule | Fact backed | Place on map | Cost per board ($; time) |
|---|---|---|---|---|
| Plain prompt | 12 % | 13 % | 78 % | 0.016; 21 s |
| Our prompt, no research, before the checks | 30 % | not judged | 98 % | 0.048; 52 s |
| Our prompt, no research, after the checks | 4 % | 8 % | 100 % | 0.048; 52 s |
| Our prompt with research, before the checks | 9 % | not judged | 97 % | 0.049; 50 s |
| The app: research and checks | 4 % | 27 % | 100 % | 0.049; 50 s |

The harness did not change how well cards fit the traveller's interests (3–6 % off-topic in every version) or how often they name headline sights (36–42 %).

## Appendix C. Whole-app checks, failure cases and the place test

*Table C1. Checks in the three stories (3 runs each). The plain prompt was told the same first story.*

| Check | App | Plain prompt |
|---|---|---|
| S1 (change of plans). Rain: no outdoor cards; they return afterwards | 3/3; 3/3 | 3/3; 3/3 |
| S1. Abandoning a mission for dinner changes no interest | 3/3 | – |
| S1. Typed “I don't like hiking” removes hiking cards | 0/3 (after the fix: 1/1) | 3/3 |
| S1. “Dinner in an hour” gives short cards | 0/3 | mostly |
| S2 (learning). 5 stars and “more hidden food stalls”: street food rises gently, a new food interest is suggested, 4 of 6 next cards are not food | 3/3 | – |
| S3 (stress). 30 declines: no repeated place, full boards, fewer headline sights after “too touristy” | 3/3 | – |
| S3. After restoring interests, at least 4 of 6 cards follow them | 1/3 | – |

*Failure cases.* (1) **A correct answer lost by our code.** The traveller typed “I don't like hiking”. The AI understood, but our code ignored the result and hiking stayed; the plain prompt got this right. We fixed the bug, and one new run confirmed it. (2) **No sense of a deadline.** After “dinner in an hour” the board did not change, while the plain prompt moved to shorter ideas: the app has no rule for a time limit. (3) **Slow recovery.** Interests the traveller restored came back too weakly: only 1 of 3 runs passed this check.

*Place test.* We looked up 52 place names written before the run. All 29 real names were kept, 20 of them at the right spot (within 0.6 km), the rest mostly as approximate. District names were dropped (5 of 5). Of 12 invented names, 11 were kept as approximate and 1 was placed on a wrong spot. The test also found a bug that put every Chinese name at the same spot (14 of 29 right before the fix).

## Appendix D. The AI judge

The judge sees each card with its place, the traveller's situation and interests, and returns four labels. **Indoor:** mostly under a roof, so it works in heavy rain. **Social level:** 1 = alone and quiet, including ordering by pointing; 2 = some interaction, such as asking a vendor; 3 = talking to strangers, performing or joining a group; a card is “too social” above the traveller's limit. **Cost:** free; under 10 USD; 10–40 USD; over 40 USD. **Interest served:** the one interest the card really serves, or none. Our first version of these instructions did not match the app's social scale, so we corrected it and labelled every version's cards again. A second prompt labels each factual claim as supported, unsupported or contradicted by the research.

*Table D1. Human check of the judge (one team member, 24 cards, blind).*

| Label | Agreement | Cohen's κ | Use in the report |
|---|---|---|---|
| Works in rain | 88 % | 0.73 | Trusted |
| Social level | 58 % (96 % within one step) | 0.18 | The judge's reading, not ground truth |
| Cost, interest | not checked | – | Not human-checked |

## Appendix E. How the learning methods work

*Notation.* Each interest *i* has a preference score θ*ᵢ* ∈ [−2, 2] and an evidence count *vᵢ* (§1). An interest the traveller typed starts at θ = 0.8 and is *active*; one the app suggested starts at θ = 0 and is *suggested*; every *v* starts at 1. A candidate quest *m* is about *k* = 1–3 interests, the set *S*;

*Planning a board (the same for every method, Figure E1).* The 3 active interests with the highest θ are the favourites; the 2 other interests that are not avoided and have the least evidence (largest 1/√*v*) are the test interests. The AI writer then produces 12 candidates: 5 about favourites only, 5 that each contain one test interest, and 2 wildcards. Code checks them (§2.4). The learner gives every remaining candidate a score and picks 3 safe bets from the first group and 2 test cards from the second; code adds the wildcard. Only the learner's scores and its update differ between methods (orange in Figure E1).

![Figure E1. How one board is built. Every method shares steps 1–4, 6 and 7; the methods differ only in steps 5 and 8 (orange).](images/evaluation/figE1_board.png)

*Figure E1. How one board is built. Every method shares steps 1–4, 6 and 7; the methods differ only in steps 5 and 8 (orange).*

*The no-AI learner (bandit).* It is a logistic model with one weight per interest, updated online after each answer. Its fit, the chance that the traveller accepts quest *m*, and its uncertainty are

```math
p(m) = \sigma\left( \frac{1}{k} \sum_{i \in S} \theta_i \right), \qquad \sigma(x) = \frac{1}{1 + e^{-x}} \qquad \text{(E1)}
```

```math
u(m) = \sqrt{ \sum_{i \in S} \frac{1}{k^2 v_i} } \qquad \text{(E2)}
```

After an answer with signal *y* (Table 1; nothing happens when *y* is empty), every interest *i* of the quest is updated with η = 0.35 and λ = 0.02:

```math
\theta_i \leftarrow \mathrm{clip}_{[-2,2]}\left( \theta_i + \eta \frac{y - p(m)}{k} - \lambda \frac{\theta_i}{k} \right), \qquad v_i \leftarrow v_i + \frac{1}{k^2} \qquad \text{(E3)}
```

A suggested interest becomes active when θ ≥ 0.15. An interest is avoided when θ < −0.5, or after 2 “not interested” in a row on quests about it alone while θ < 0.

The update is one step of gradient descent on the log-loss: *y* − *p* is the surprise, so an expected answer moves θ little and a surprising one a lot. λ pulls scores slowly back towards 0, so old evidence fades.

*Example.* The temple lover never typed hot springs, so its θ is 0 and *p* = σ(0) = 0.5. When they accept a test card about hot springs (*y* = 1, *k* = 1), θ rises by 0.35 × (1 − 0.5) = 0.175. That passes 0.15, so hot springs becomes active and can be a favourite on the next board. A “not interested” on the same card would have lowered θ by the same amount. Safe bets are the candidates with the highest *p*. The versions differ only in the score used to pick the 2 test cards (Table E1).

*Table E1. How each version picks its test cards.*

| Version | Test-card score | Idea |
|---|---|---|
| No exploration | *p* | Ask only about likely hits |
| Random test cards | a seeded random order | Explore without a model |
| UCB (upper confidence bound) | *p* + ν·*u*, ν = 0.45 | Optimism about little-known interests |
| Most uncertain card (app default) | 4·*p*(1 − *p*)·*u* | Ask where a yes or no is a coin flip and evidence is thin |
| Thompson sampling | σ( (1/*k*) Σ θ′*ᵢ* ), θ′*ᵢ* = θ*ᵢ* + *z*/√*vᵢ*, *z* ~ N(0, 1) | Act on one plausible version of the preferences |
| With pairs of interests | UCB, with an extra weight θ*ᵢⱼ* in *p* for quests about exactly two interests | Learn “only together” likings |

*Which version won.* Over all 1,025 trips the six versions are almost tied: 84.7–85.4 % of safe bets accepted (boards 6–25). Most uncertain card is first (85.4 %), then UCB (85.3 %), random test cards (85.1 %), Thompson sampling (85.0 %), pairs (84.8 %) and no exploration (84.7 %). On the trials' scoreboard, which scores each learner from 0 (random boards) to 100 (knows the truth) on hit rate, hidden loves, drift, stress, preference match and cost, with equal weights, most uncertain card and UCB tie at 71.5, ahead of Thompson sampling (70.9). Most uncertain card has the highest chance of winning when the scoring is resampled (P(win) 0.40, UCB 0.35, fusion 0.25). For a close call (top P(win) below 0.6) the trials' rule picks the cheaper and better-explained method, so **most uncertain card is the winning version and the app's default for new trips**. The win depends on the weights: if discovery counts most, UCB wins; if robustness counts most, or cost not at all, fusion wins (weight-sensitivity table of the trials report, in the supplementary materials). The test-card rule matters little, because the board already plans 2 test interests with the least evidence for every version: even without exploration, a hidden love is accepted by board 5 on 94 % of trips. Table B1 shows another order (random test cards first, the default last among the bandits) because it uses only the 15 trips that the AI-only methods also played. On so few trips the 77–80 % of the six versions do not separate, and its p-values compare each method with the plain AI prompt, not the versions with each other.

*The AI rankers.* The AI model gets the city, the trip's interests, earlier quests with the traveller's answers, and the new candidates in random order, and returns one fit score from 0 to 100 per candidate; *p* = score / 100. Safe bets are the highest *p*, test cards the *p* closest to 0.5. They keep no state: every board re-reads the history, and nothing ever updates θ, so the favourites never change (Result 2). The harness of these calls is the app's usual one: the reply must follow a strict JSON schema, temperature 0, one retry, and if the reply is still invalid the board keeps the writer's order.

- **With examples (few-shot), Gemini 3.8 Flash.** The interests with their status, strength and confidence, and up to 5 earlier quests as examples, chosen first because they share interests with the candidates, then by recency. Rules: judge preference only (distance and weather are checked by code), stay close to 50 where the examples say nothing.
- **Step by step (chain of thought), Gemini 3.8 Flash.** The same input; the reply must first list up to 5 observations from the data, then a model of the traveller in at most 40 words, then the scores, then one short reason per card.
- **Plain prompt (“ChatGPT-style”), GPT-5.6 Terra or Gemini 3.8 Flash.** Like a chat assistant: the interests typed at the start and the *whole* history of quests and answers in order, with the rule that a decline for tiredness, rain or distance is about the moment, not about preference.

*Both combined (fusion).* On every board the bandit gives its fit *p*ᴮ and uncertainty *u*ᴮ (E1, E2), and the few-shot ranker gives its fit *p*ᴬᴵ. They are combined as

```math
p = w \, p^{B} + (1 - w) \, p^{AI}, \qquad w = 1 - \min(u^{B}, 1) \qquad \text{(E4)}
```

With no evidence (*u*ᴮ = 1) the AI decides, and as evidence grows the bandit takes over. Test cards are the highest 4·*p*(1 − *p*)·*u*ᴮ, and the update is the bandit's (E3). If the AI call fails, the board is the bandit's.

*Floor and ceiling.* No learning plans every board from the typed interests and never updates. Random boards pick cards at random. *Knows the truth* uses the simulator's true chance of acceptance, with the hidden preferences *hᵢ*, β = 2 and the traveller's pickiness *b* (−0.5 by default):

```math
q(m) = \sigma\left( \beta \, \frac{1}{k} \sum_{i \in S} h_i + b \right) \qquad \text{(E5)}
```

It plans the board around the truly top interests and picks the highest *q*. The simulated traveller answers with exactly this chance, so even the ceiling stays below 100 %.

