import numpy as np

from app.models import Bubble, BubbleDelta, Candidate, Trip
from learners import LEARNERS, make_learner
from learners.base import Feedback, History


def hist():
    b = {"f1": Bubble(id="f1", name="F1", theta=0.8, status="active", origin="user_explicit")}
    return History(bubbles=b, trip=Trip(trip_id="t", city="taipei"), rng=np.random.default_rng(0),
                   favourite_ids={"f1"}, probe_ids=set())


def cand(i):
    return Candidate(quest_id=f"q{i}", title="t", place_query=f"p{i}", bubble_ids=["f1"], llm_role="exploit", main_mission="m")


def test_registry_lists_every_learner():
    assert sorted(LEARNERS) == ["al_entropy", "al_none", "al_random", "al_thompson", "bandit", "bandit_pairs", "chain_of_thoughts", "fewshot", "fusion", "llm_direct", "llm_direct_flash", "passthrough", "random", "static"]
    assert make_learner("passthrough").name == "passthrough"


def test_no_scores_llm_order_no_estimates():
    L, h = make_learner("passthrough"), hist()
    cands = [cand(i) for i in range(4)]
    assert L.score(cands, h) == {}
    cards = L.select(cands, {}, h)
    assert [c.candidate.quest_id for c in cards] == ["q0", "q1", "q2", "q3"]
    assert all(c.p is None for c in cards)


def test_update_changes_nothing():
    L, h = make_learner("passthrough"), hist()
    h.sink = lambda *a: (_ for _ in ()).throw(AssertionError("passthrough must not write events"))
    before = h.bubbles["f1"].model_dump()
    assert L.update(Feedback("q0", ["f1"], "accept", 1.0), h) is None
    assert h.bubbles["f1"].model_dump() == before


def test_history_applies_deltas_offline_and_via_sink():
    h = hist()
    h.apply_bubble_deltas("x", [BubbleDelta(bubble_id="f1", dtheta=0.5, dv=1, dd=2), BubbleDelta(bubble_id="nope", dtheta=1)])
    b = h.bubbles["f1"]
    assert (b.theta, b.v, b.d) == (1.3, 2.0, 2)
    h.apply_bubble_deltas("x", [BubbleDelta(bubble_id="f1", dtheta=5)])
    assert b.theta == 2.0  # clipped
    h.apply_bubble_deltas("x", [BubbleDelta(bubble_id="f1", reset_d=True, status="avoided")])
    assert (b.d, b.status) == (0, "avoided")
    got = []
    h2 = hist()
    h2.sink = lambda name, deltas: got.append((name, deltas))
    h2.apply_bubble_deltas("x", [BubbleDelta(bubble_id="f1", dtheta=1)])
    assert got and h2.bubbles["f1"].theta == 0.8  # live: the event log, not History, changes the bubbles
