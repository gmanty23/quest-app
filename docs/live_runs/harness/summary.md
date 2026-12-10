## Summary (hand-written, 11 Dec 2026)

- **Real places (H1).** The direct prompt names places the map can find **78 %** of the time. The harness prompt with research
  gets 97 %, and the code checks show only places that were found (100 %). That means about 2 in 10 direct-prompt cards would send
  the traveller to a place we cannot locate.
- **Hard rules (H2).** On the 3 rule cases (rain + social battery 1, tired at Beitou within 1 km, budget only), the cards
  the traveller sees break a rule **4 %** of the time with the harness, against **9 %** for the same prompt before the code checks and
  **12 %** for the direct prompt.
  - The code removes every outdoor card in the rain and every card beyond 1 km.
  - The direct prompt sent the tired traveller beyond 1 km on 20 % of its cards.
  - What is left after the code checks is "too social for battery 1". There the writer's own tag (which the code trusts) and the judge disagree (agreement on social level 84 %, κ 0.56).
- **Research helps the prompt keep the rules.** Without the research block, the prompt alone broke a rule on 30 % of the
  rule-case cards, mostly beyond 1 km at Beitou: 43 % of them. With research it broke 9 %. After the code checks both
  show about 4 %, but the no-research arm keeps fewer cards (8.1 against 8.9 a board).
- **The cost of safety.** On the rain + battery 1 case the code checks leave 4.7 of 10 cards. The app's targeted retry
  refills the board, but that was not counted here.
- **What the harness does not change.** The judge saw no difference in personalisation (off-interest 3–6 % in every
  arm) and none in headline sights (36–42 %). The direct prompt is 3× cheaper ($0.016 against $0.049 a board) and 2.4×
  faster (21 s against 50 s). Its titles are more generic (7 % start with "Explore / Visit / Discover…", against 0 %).
- **Decline reasons (H5).** The LLM classifier labelled all 40 reasons correctly, in all 3 runs. That includes typos,
  Spanish, German, French and Chinese, and the 6 mixed reasons. A keyword rule taught 75 % of the situational reasons as
  dislikes. That is the costly error the ablation in the learner trials measured (97 % of true loves end "avoided").
- **Measurement fix.** The first judge rubric (v1) did not match the app's social scale and inflated the "too social"
  violations: harness 16 %, direct 22 %. All arms were re-judged with v2. Both results are in the table below.
