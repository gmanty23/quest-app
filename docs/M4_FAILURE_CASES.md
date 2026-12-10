# Milestone 4: failure cases, learner trials (X1, technical evaluation TE-L)

Every failure found in the learner trials, tagged with a Lecture 10 failure mode (§2: hallucination, wrong action,
reward hacking, bias from data, prompt injection, over-reliance) or a local one. Numbers come from
`docs/live_runs/2026-12-10-learner-trials-summary.json` (report: `docs/LIVE_TRIALS_REPORT.md`). Everything here is a
**simulation**. The harness tests (TE-H) and the user study add their own rows.

| # | What failed | Evidence | Failure mode | What it means / fix |
|---|---|---|---|---|
| F1 | **Situational declines taught as dislikes** (the ablation): without the code split, "tired / raining / too far" becomes "not interested" | storm, 1,025 trips per bandit: hit rate −0.04 (p < 0.001), Mirror τ 0.62 → 0.33, **97 % of true loves end "avoided"** (1 % with the split) | Bias from data (a spurious correlation: the moment's context read as taste) | The split in `app/signals.py` is what keeps the learner honest. In the app the user's free-text reason is classified by the LLM (`decline_reason`): its situational→taste errors are the remaining risk (test H5) |
| F2 | **A strong LLM alone does not learn the traveller** | Direct prompting with GPT-5.6 Terra and the whole history: hit rate 0.702 vs static prior 0.678 (n.s.), fusion 0.828; Gemini Flash: 0.708; 4 of its 15 trips are worse than the random board | Wrong action (fluent scores that do not follow the evidence) | More model capacity is not a learning method: the bandit's explicit memory (θ, v) beats raw history in the prompt. The LLM helps as a cold-start prior inside fusion |
| F3 | **AI rankers are not reliable run to run** | L9: same prompt, same board, 3 repeats: identical top 3 only 60 % (few-shot), 65 % (fusion), 70 % (chain of thought) of boards; τ 0.93 | Reliability (success ≠ reliability, pass^k) | Temperature 0 is not enough. Fusion is safer, because the bandit takes over as evidence grows. Report pass^3 next to accuracy |
| F4 | **LLM-simulated travellers are agreeable** | L6: random board accepted 0.879, oracle 0.755; the actors do not follow the hidden taste written for them | Bias (LLM sycophancy / acquiescence); invalid instrument | L6 is not scored (DECISIONS #142). A warning for any LLM-as-user evaluation: validate it with anchors first |
| F5 | **Fit estimates over-confident for the learners** | ECE: bandits ≈ 0.08, few-shot 0.085, chain of thought 0.11, direct 0.11–0.13; fusion 0.055 | Over-reliance risk (the UI shows a "fit estimate"; Lecture 10 §3 calibrated trust) | Keep the "fit estimate, not a probability" label. Fusion is the best calibrated learner. Random/static have low ECE only because they always predict the base rate |
| F6 | **Pair likings never pay off** | bandit_pairs: no gain on the conjunctive travellers (hit rate 0.781 vs 0.770–0.786 for the other bandits) | Local: pipeline mismatch | The card writer only combines the top single interests, so a liked pair of individually disliked interests rarely reaches the board (#139) |
| F7 | **Bandits lose to a random board on ~10–12 % of trips** | 104–127 of 1,025 clean trips, almost all Monte Carlo "typical" travellers with flat tastes | Local: little to learn | On a traveller who likes everything about the same, exploration costs more than it gains. Expected, and reported |
| F8 | **A metric bug: regret summed a varying number of cards** (found 10 Dec) | Fusion's regret was −1.14 ("better than the oracle"): it showed 3.22 exploit cards per board (fillers), the oracle 3.0 | Reward hacking of the metric (the proxy counted cards, not quality) | Fixed: regret per board of 3 exploit cards (fusion 4.19 vs bandits 4.6–4.8). A reminder to sanity-check any result that beats the ceiling |
| F9 | **Small-sample leads that did not hold** | 9 Dec: fusion L3 = 94 (one traveller), P(win) 0.85; with 28 drift trips L3 = 78 and drift hit rate ±0.01 of the bandits; P(win) 0.25 | Local: underpowered result | Report the power check (40 / 28 trips), not the 15-trip subset |
| F10 | **Reward-hacking check: does a learner win by narrowing?** | Themes shown on the same trips: fusion 9.6 vs random 9.6; bandits 10.5 vs 10.5 | Reward hacking: **not found** | Hit rate is not bought by showing only a few safe themes |

Not observed: situational invariance (every learner: 0 |Δθ| with the split); boards without estimates (fusion 2 of
1,000; the other AI learners 0). Hallucination and prompt injection do not apply to the rankers: they only score
cards the app wrote and verified. They belong to the harness tests (H1, H3, H8).
