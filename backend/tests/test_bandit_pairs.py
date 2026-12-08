"""Pair-feature bandit (learners/bandit_pairs.py, LEARNING_METHODS F1, DECISIONS #139)."""
from __future__ import annotations

import pytest

from app.models import Bubble, Candidate, Trip
from learners import BanditPairs, BanditUCB
from learners.bandit_pairs import pair_fit, pair_uncertainty, replay_pairs
from learners.base import Feedback, History


def bub(i, theta=0.0, v=1.0, status="active"):
    return Bubble(id=i, name=i, theta=theta, v=v, status=status, origin="user_explicit")


def cand(q, ids, role="exploit"):
    return Candidate(quest_id=q, title=f"Quest {q}", place_query=f"Place {q}", bubble_ids=list(ids), llm_role=role)


def hist(bubbles, past=()):
    trip = Trip(trip_id="t", city="taipei", bubbles={b.id: b for b in bubbles})
    return History(bubbles=trip.bubbles, trip=trip, past=list(past))


def test_f1_worked_example():
    assert pair_fit([-0.3, -0.2], 1.2) == pytest.approx(0.721, abs=1e-3)
    assert pair_fit([-0.3, -0.2], 0.0) == pytest.approx(0.438, abs=1e-3)
    assert pair_fit([-0.3], 1.2) == pytest.approx(0.426, abs=1e-3)  # a single quest ignores the pair
    assert pair_fit([-0.2], 1.2) == pytest.approx(0.450, abs=1e-3)
    assert pair_uncertainty([1.0, 1.0], 2.0) == pytest.approx((0.5 + 0.5) ** 0.5)
    assert pair_uncertainty([1.0], None) == 1.0


def test_without_pair_answers_it_equals_the_bandit():
    bs = [bub("a", 0.5, 2.0), bub("b", -0.2), bub("c", 1.0, 3.0)]
    cands = [cand("q1", ["a", "b"]), cand("q2", ["c"]), cand("q3", ["a", "b", "c"])]
    past = [(cand("q0", ["c"]), Feedback("q0", ["c"], "accept", 1.0))]
    assert BanditPairs().score(cands, hist(bs, past)) == pytest.approx(BanditUCB().score(cands, hist(bs, past)))


def test_pair_liking_grows_from_accepted_pair_quests_and_lifts_the_fit():
    bs = [bub("a", -0.3), bub("b", -0.2)]
    past = [(cand(f"p{i}", ["a", "b"]), Feedback(f"p{i}", ["a", "b"], "accept", 1.0)) for i in range(6)]
    past.append((cand("x", ["a", "b"]), Feedback("x", ["a", "b"], "decline", None)))  # situational: skipped
    pairs = replay_pairs(past, {b.id: b for b in bs}, eta=0.35)
    th, v = pairs[("a", "b")]
    assert th > 0.5 and v == 7.0
    p = BanditPairs().score([cand("n", ["a", "b"]), cand("s", ["a"])], hist(bs, past))
    assert p["n"] > 0.55 > pair_fit([-0.3, -0.2], 0.0) and p["s"] == pytest.approx(pair_fit([-0.3], 0.0))


def test_update_uses_the_pair_term_and_skips_situational():
    bs = [bub("a", -0.3), bub("b", -0.2)]
    past = [(cand(f"p{i}", ["a", "b"]), Feedback(f"p{i}", ["a", "b"], "accept", 1.0)) for i in range(6)]
    fb = Feedback("n", ["a", "b"], "accept", 1.0)
    h1, h2 = hist([bub("a", -0.3), bub("b", -0.2)], past), hist(bs, [])
    BanditPairs().update(fb, h1)  # the pair already explains much of the accept: smaller move
    BanditPairs().update(fb, h2)
    assert 0 < h1.bubbles["a"].theta + 0.3 < h2.bubbles["a"].theta + 0.3
    h3 = hist([bub("a", -0.3), bub("b", -0.2)], past)
    BanditPairs().update(Feedback("n", ["a", "b"], "decline", None), h3)
    assert h3.bubbles["a"].theta == -0.3


def test_update_ignores_the_trailing_copy_of_the_same_answer():
    bs = [bub("a", -0.3), bub("b", -0.2)]
    fb = Feedback("n", ["a", "b"], "accept", 1.0)
    with_copy, without = hist(bs, [(cand("n", ["a", "b"]), fb)]), hist([bub("a", -0.3), bub("b", -0.2)], [])
    BanditPairs().update(fb, with_copy)
    BanditPairs().update(fb, without)
    assert with_copy.bubbles["a"].theta == pytest.approx(without.bubbles["a"].theta)


def test_notes_carry_the_pair_liking():
    bs = [bub("a"), bub("b"), bub("c")]
    cands = [cand(f"e{i}", ["a", "b"] if i % 2 else ["c"]) for i in range(5)]
    cands += [cand(f"r{i}", ["a"], "probe") for i in range(5)]
    h = hist(bs)
    h.favourite_ids, h.probe_ids = {"a", "b", "c"}, set()
    lr = BanditPairs()
    cards = lr.select(cands, lr.score(cands, h), h)
    assert len(cards) == 5 and all("theta_pair" in r for r in lr.notes["cards"])
