# Evaluation plan (proposal — to be agreed by the team)

> **Superseded (29 Nov 2026) by `docs/LEARNER_TRIALS.md`** (DECISIONS #135): the eight-trial tournament with weighted
> scoring. Kept for history. Note: the loop below uses `History.new` and `learner.last_cost`, which do not exist; the
> new design uses `History(..., sink=None)`, `make_learner(name)` and `data/llm_usage.jsonl`.

Principle: every learner sees the **same simulated travellers, the same saved quests, the same seeds**.
Only the learning method differs.

## Setup
- **Saved quest pool:** generate candidates once with the LLM (one pass per city), validate and geocode,
  save to `data/candidate_pool/`. Each round uses a fixed list of up to 10 candidates (5 exploit + 5 probe, DECISIONS #105; the wildcard is the skeleton's). Identical for all learners.
- **Simulated travellers (personas)** with hidden weights θ* per bubble; a persona accepts a shown quest with
  probability p* = σ(mean θ* of its bubbles), drawn with the run's seed. LLM learners only see history text.
  - A Niche gamer-historian: loves AC2 Locations, Renaissance Architecture; dislikes Shopping, Crowded Piazzas.
  - B Quiet foodie: loves Quiet Cafés, Local Markets, Street Food; dislikes Museums.
  - C Noisy explorer: like A or B with 20% of answers flipped (cf. T-POP §5 noise test).
  - D Mid-trip shifter: loves Museums for rounds 1–10, then Artisan Workshops and Outdoor Parks.
  - E Conjunctive: accepts only when AC2 and Renaissance appear together; declines either alone
    (shows the additive model's limitation; F1 pair features address it).
- 25 rounds × 5 personas × 5 seeds per learner.

## Loop (eval/run.py)
```python
for learner_name in LEARNERS:
    for persona in PERSONAS:
        for seed in range(5):
            rng = np.random.default_rng(seed); learner = make(learner_name, seed); hist = History.new(persona.typed)
            for t in range(25):
                cands = POOL[persona.city][t]
                scores = learner.score(cands, hist)                 # predictions BEFORE answers
                log_prediction_metrics(scores, persona.true_p(cands))
                cards = learner.select(cands, scores, hist)          # 5 cards
                for card in cards:
                    y = persona.answer(card.candidate, rng)
                    learner.update(Feedback(card.candidate.quest_id, card.candidate.bubble_ids,
                                            "accept" if y else "decline", float(y)), hist)
                log_board_metrics(cards, persona, t, cost=learner.last_cost)
```

## Metrics
- **Hit rate(t)** = accepted exploit cards / exploit cards shown (learning curve over rounds).
- **Regret(T)** = Σ_t [best-3 p* − Σ chosen exploit p*] vs an oracle that knows θ*.
- **Brier** = mean (p − y)² over all candidates of the round (0.25 = constant 50% guess); **log loss**.
- **Cost/board (USD), latency/board (s), explanation available** (yes / partly / no).
- Report mean ± 95% interval over seeds.

## Experiments and budget (small model, cached calls)
| Run | Compares | LLM calls | ≈ cost |
|---|---|---|---|
| Main | random, static, A, best B, C (K=8), D (N=1), E (rule 3) | ~1,900 | $1–3 |
| Active-learning ablation | none, random, UCB, uncertainty, Thompson | 0 | $0 |
| Few-shot ablation | K = 0, 4, 8, 16; recent vs similar | ~5,000 | $2–4 |
| CoT ablation | off / on / self-consistency N=3 | ~2,500 | $2–5 |
| Fusion ablation | rules 1–4 | reuses cache | ≈ $0 |

## Small live test (human side)
Each teammate + 2–3 friends: 10 boards each with 3 methods in random order (blind). Rate relevance,
surprise, trust (1–5). Good for report §1.4 and the video. Label simulation plots as simulation.

## Open questions
Same model for all LLM learners? (yes, proposed) · 8 or 10 saved candidates per round? · errors on all
candidates but answers only on shown cards? (proposed) · is mean ± 95% CI enough, or add a paired test?
