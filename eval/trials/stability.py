"""L9 LLM-learner stability (MILESTONE4_TESTS L9; Lecture 10: success is not reliability).

20 frozen boards (eval/assets/boards_stability_<city>.jsonl, built by eval/build_assets.py): the bandit plays archetypes
A, B, D and E (seed 0, clean) and the state is saved at rounds 3, 6, 10, 15 and 20 (interests, past answers, candidates).
The AI learners (`fewshot`, `chain_of_thoughts`, `fusion`) score each board k = 3 times with the IDENTICAL prompt (same shuffle seed). The disk
cache is keyed by the repeat number, so each repeat is a fresh call. Metrics: mean pairwise Kendall τ of the scores, and
pass^3 = the same top-3 exploit cards in all 3 repeats.
"""
from __future__ import annotations

import json

import numpy as np

from eval import ASSETS, budget

SNAP_ROUNDS = (3, 6, 10, 15, 20)
SNAP_TRAVELLERS = ("A", "B", "D", "E")
K = 3
LEARNERS = ("fewshot", "chain_of_thoughts", "fusion")  # every AI learner (eval.trials.AI_LEARNERS)


def build_boards(cat, travellers) -> list[dict]:
    from eval.runner import Condition, run_episode

    boards: list[dict] = []
    for t in [x for x in travellers if x.stratum in SNAP_TRAVELLERS]:
        def snap(rnd, trip, past, cands, favs, probes, t=t):
            if rnd in SNAP_ROUNDS:
                boards.append({
                    "id": f"{t.id}@{rnd}", "traveller": t.id, "round": rnd, "favs": favs, "probes": probes,
                    "bubbles": {k: b.model_dump(exclude_defaults=True) for k, b in trip.bubbles.items()},
                    "past": [{"cand": c.model_dump(exclude_defaults=True), "fb": {"quest_id": fb.quest_id, "bubble_ids": fb.bubble_ids,
                                                             "kind": fb.kind, "y": fb.y, "shown_with": fb.shown_with}}
                             for c, fb in past],
                    "cands": [c.model_dump(exclude_defaults=True) for c in cands],
                })
        run_episode(cat, "bandit", t, 0, Condition("clean", rounds=max(SNAP_ROUNDS)), on_board=snap)
    return boards


def load_boards(city: str = "taipei") -> list[dict]:
    p = ASSETS / f"boards_stability_{city}.jsonl"
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def score_board(board: dict, learner: str, city: str):
    from app.models import Bubble, Candidate, Trip
    from learners import make_learner
    from learners.base import Feedback, History

    bubbles = {k: Bubble.model_validate(v) for k, v in board["bubbles"].items()}
    trip = Trip(trip_id=f"stab-{board['id']}", city=city, bubbles=bubbles, learner=learner)
    past = [(Candidate.model_validate(p["cand"]), Feedback(**p["fb"])) for p in board["past"]]
    cands = [Candidate.model_validate(c) for c in board["cands"]]
    hist = History(bubbles=bubbles, trip=trip, past=past, rng=np.random.default_rng([board["round"], 31]),
                   favourite_ids=set(board["favs"]), probe_ids=set(board["probes"]), sink=None)
    lr = make_learner(learner)
    scores = lr.score(cands, hist) or {}
    hist.rng = np.random.default_rng([board["round"], 32])
    cards = lr.select(cands, scores, hist)
    return scores, [c.candidate.quest_id for c in cards if c.role == "exploit"]


def run(run, real: bool, cap: float, city: str = "taipei") -> None:
    from eval import llm_cache, store
    from eval.run import COST_PER_BOARD, SAFETY

    boards = load_boards(city)
    run.init({"profile": "stability", "conditions": ["stability"], "seeds": list(range(K)), "real": real, "city": city,
              "commit": store.git_commit(), "cap": cap, "catalogue_hash": store.asset_hash(f"catalogue_{city}.json"),
              "population_hash": store.asset_hash(f"boards_stability_{city}.jsonl")})
    llm_cache.install()
    done = run.done_keys()
    units = [(lr, b, k) for lr in LEARNERS for b in boards for k in range(K)]
    todo = [u for u in units if store.unit_key("stability", u[0], u[1]["id"], u[2]) not in done]
    est = sum(COST_PER_BOARD[u[0]] for u in todo) if real else 0.0
    print(f"L9 stability: {len(units) - len(todo)}/{len(units)} done, {len(todo)} to go"
          + (f", ≈ ${est:.2f} (spent ${run.spend():.2f}, cap ${cap:.2f})" if real else " (mock: $0)"))
    try:
        for learner, b, k in todo:
            if real and budget.spent() + COST_PER_BOARD[learner] * SAFETY > cap:
                print("STOP at the cap; raise --cap to continue")
                break
            llm_cache.set_repeat(k)
            before = llm_cache.meter.usd
            scores, top = score_board(b, learner, city)
            cost = llm_cache.meter.usd - before
            run.add_spend(cost)
            run.append({"condition": "stability", "learner": learner, "traveller": b["id"], "seed": k,
                        "scores": {q: round(float(v), 4) for q, v in scores.items()}, "exploit": top,
                        "cost": round(cost, 6), "mock": not real})
    except KeyboardInterrupt:
        print("\nStopped; run the same command to resume.")
    finally:
        llm_cache.set_repeat(0)
        run.close()
