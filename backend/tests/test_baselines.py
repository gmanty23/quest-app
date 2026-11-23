"""T2 / T3 control baselines (learners/baselines.py; LEARNING_METHODS §0a / §0b, DECISIONS #114)."""
import numpy as np
import pytest

from learners import LEARNERS
from learners.baselines import RANDOM_WHY, RandomBoard, StaticPrior, mean_answer
from learners.base import Feedback

from .test_bandit_ucb import TOL, bub, cand, history


def board(seed=0):
    """3 typed favourites, 2 AI-suggested probe interests; 5 exploit + 5 probe candidates (the live batch shape)."""
    h = history([bub("b_a", 0.8, status="active"), bub("b_b", 0.8, status="active"), bub("b_c", 0.8, status="active"),
                 bub("b_x"), bub("b_y")], favourites=["b_a", "b_b", "b_c"], probes=["b_x", "b_y"])
    h.rng = np.random.default_rng(seed)
    cands = [cand("e1", ["b_a"]), cand("e2", ["b_b"]), cand("e3", ["b_c"]), cand("e4", ["b_a", "b_b"]), cand("e5", ["b_c"]),
             cand("p1", ["b_x"], "probe"), cand("p2", ["b_y"], "probe"), cand("p3", ["b_x", "b_a"], "probe"),
             cand("p4", ["b_y"], "probe"), cand("p5", ["b_x"], "probe")]
    return h, cands


def run(learner, h, cands):
    scores = learner.score(cands, h)
    return scores, learner.select(cands, scores, h)


def test_both_are_registered():
    assert LEARNERS["random"] is RandomBoard and LEARNERS["static"] is StaticPrior


@pytest.mark.parametrize("learner", [RandomBoard(), StaticPrior()])
def test_board_shape_scores_and_no_update(learner):
    h, cands = board()
    scores, cards = run(learner, h, cands)
    assert all(0.0 <= p <= 1.0 for p in scores.values()) and set(scores) == {c.quest_id for c in cands}
    assert [c.role for c in cards] == ["exploit"] * 3 + ["probe"] * 2
    assert all(c.role == c.candidate.llm_role for c in cards)  # roles stay honest
    assert len({c.candidate.quest_id for c in cards}) == 5
    before = {b.id: b.model_copy() for b in h.bubbles.values()}
    deltas = []
    h.sink = lambda name, ds: deltas.append(ds)
    learner.update(Feedback("e1", ["b_a"], "decline", 0.0), h)
    learner.update(Feedback("p1", ["b_x"], "accept", 1.0), h)
    assert deltas == [] and h.bubbles == before  # learns nothing


def test_random_is_reproducible_per_seed_and_varies_across_seeds():
    picks = []
    for seed in range(8):
        h, cands = board(seed)
        picks.append(tuple(c.candidate.quest_id for c in run(RandomBoard(), h, cands)[1]))
    h, cands = board(3)
    assert tuple(c.candidate.quest_id for c in run(RandomBoard(), h, cands)[1]) == picks[3]
    assert len(set(picks)) > 1


def test_random_fit_estimate_is_the_mean_answer_so_far():
    h, cands = board()
    assert mean_answer(h) == 0.5  # nothing answered yet
    _, cards = run(RandomBoard(), h, cands)
    assert {c.p for c in cards} == {0.5} and all(c.why.startswith(RANDOM_WHY + " · ") for c in cards)
    h.past = [(cands[0], Feedback("e1", ["b_a"], "accept", 1.0)), (cands[1], Feedback("e2", ["b_b"], "decline", 0.0)),
              (cands[2], Feedback("e3", ["b_c"], "accept", 1.0)), (cands[3], Feedback("e4", ["b_a"], "save", None))]
    _, cards = run(RandomBoard(), h, cands)
    assert all(c.p == pytest.approx(2 / 3) for c in cards)  # the answer without a signal is skipped


def test_static_worked_example():
    """§0b: typed bubble quest 69.0%, typed + untyped pair 59.9%, others 50.0%, forever."""
    h, cands = board()
    scores, cards = run(StaticPrior(), h, cands)
    assert scores["e1"] == pytest.approx(0.690, abs=TOL) and scores["e4"] == pytest.approx(0.690, abs=TOL)
    assert scores["p3"] == pytest.approx(0.599, abs=TOL)
    assert scores["p1"] == pytest.approx(0.5) and scores["p2"] == pytest.approx(0.5)
    assert [c.candidate.quest_id for c in cards if c.role == "probe"][0] == "p3"  # greedy: highest fit probe first


def test_static_ignores_learned_theta():
    h, cands = board()
    first, _ = run(StaticPrior(), h, cands)
    h.bubbles["b_a"].theta = -1.5  # another learner (or Keep / Restore) moved the shared interests
    h.bubbles["b_x"].theta = 2.0
    again, _ = run(StaticPrior(), h, cands)
    assert again == first
