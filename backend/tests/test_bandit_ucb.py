"""T1, the bandit learner (learners/bandit_ucb.py): the SKELETON_SPEC §6 maths and test vectors, the UCB probe rule,
and the live path (LEARNER_UPDATE events, Undo, replay, the next prompt follows θ)."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.models import Bubble, Candidate, Trip
from app.selection import select_prompt_bubbles
from app.state import get_store, replay
from learners import LEARNERS, make_learner
from learners.bandit_ucb import BanditUCB, fit, uncertainty, ucb, update_deltas
from learners.base import Feedback, History

TOL = 1e-3


def bub(i, theta=0.0, v=1.0, status="suggested", d=0):
    return Bubble(id=i, name=i.removeprefix("b_").replace("_", " ").title(), theta=theta, v=v, d=d, status=status,
                  origin="ai_inferred" if status == "suggested" else "user_explicit")


def cand(qid, bubbles, role="exploit"):
    return Candidate(quest_id=qid, title=f"Quest {qid}", place_query=f"Place {qid}", bubble_ids=list(bubbles), llm_role=role)


def history(bubbles, adaptability="balanced", favourites=(), probes=()):
    trip = Trip(trip_id="t", city="taipei", adaptability=adaptability, bubbles={b.id: b for b in bubbles})
    return History(bubbles=trip.bubbles, trip=trip, rng=np.random.default_rng(0),
                   favourite_ids=set(favourites), probe_ids=set(probes))  # sink=None: deltas apply in memory


def answer(h, bubble_ids, kind, y, qid="q"):
    BanditUCB().update(Feedback(qid, list(bubble_ids), kind, y), h)


# ---- formulas -------------------------------------------------------------------------------------------------------------
def test_fit_and_uncertainty_formulas():
    assert fit([0.8]) == pytest.approx(0.6900, abs=TOL)
    assert fit([0.6]) == pytest.approx(0.6457, abs=TOL)
    assert fit([1.0]) == pytest.approx(0.7311, abs=TOL)
    assert fit([1.2, 1.0]) == pytest.approx(0.7503, abs=TOL)  # σ(1.1)
    assert uncertainty([4, 3]) == pytest.approx(0.3819, abs=TOL)
    assert uncertainty([1]) == 1.0 and fit([]) == 0.5 and uncertainty([]) == 1.0


# ---- SKELETON_SPEC §6 test vectors (k = 1, λ = 0.02), for each adaptability ----------------------------------------------
VECTORS = {  # adaptability: (accept, accept again, rated 5★), user bubble declined twice, neutral probe declined twice
    "rigid": ((0.1250, 0.2397, 0.3450), (0.6115, 0.4372), (-0.1250, -0.2397)),
    "balanced": ((0.1750, 0.3312, 0.4709), (0.5425, 0.3103), (-0.1750, -0.3312)),
    "flexible": ((0.2500, 0.4639, 0.6477), (0.4390, 0.1262), (-0.2500, -0.4639)),
}


@pytest.mark.parametrize("level", list(VECTORS))
def test_probe_accepted_accepted_again_and_rated_five_stars(level):
    expected = VECTORS[level][0]
    h = history([bub("b_x")], level)
    answer(h, ["b_x"], "accept", 1.0)
    assert h.bubbles["b_x"].theta == pytest.approx(expected[0], abs=TOL)
    assert h.bubbles["b_x"].status == ("suggested" if level == "rigid" else "active")  # 0.125 < 0.15 is not promoted
    answer(h, ["b_x"], "accept", 1.0)
    assert h.bubbles["b_x"].theta == pytest.approx(expected[1], abs=TOL) and h.bubbles["b_x"].status == "active"
    answer(h, ["b_x"], "rate", 1.0)  # 5 stars -> y = (5 - 1) / 4
    assert h.bubbles["b_x"].theta == pytest.approx(expected[2], abs=TOL)
    assert h.bubbles["b_x"].v == pytest.approx(4.0)


@pytest.mark.parametrize("level", list(VECTORS))
def test_a_user_bubble_declined_twice_drops_but_stays_active(level):
    first, second = VECTORS[level][1]
    h = history([bub("b_x", theta=0.8, status="active")], level)
    answer(h, ["b_x"], "decline", 0.0)
    assert h.bubbles["b_x"].theta == pytest.approx(first, abs=TOL) and h.bubbles["b_x"].d == 1
    answer(h, ["b_x"], "decline", 0.0)
    b = h.bubbles["b_x"]
    assert b.theta == pytest.approx(second, abs=TOL) and b.d == 2 and b.status == "active"  # d ≥ 2 but θ ≥ 0


@pytest.mark.parametrize("level", list(VECTORS))
def test_a_neutral_probe_declined_twice_is_avoided(level):
    first, second = VECTORS[level][2]
    h = history([bub("b_x")], level)
    answer(h, ["b_x"], "decline", 0.0)
    assert h.bubbles["b_x"].theta == pytest.approx(first, abs=TOL) and h.bubbles["b_x"].status == "suggested"
    answer(h, ["b_x"], "decline", 0.0)
    assert h.bubbles["b_x"].theta == pytest.approx(second, abs=TOL) and h.bubbles["b_x"].status == "avoided"


def test_two_bubble_accept_spec_example():
    h = history([bub("b_a", theta=1.2, v=4, status="active"), bub("b_b", theta=1.0, v=3, status="active")])
    answer(h, ["b_a", "b_b"], "accept", 1.0)
    assert h.bubbles["b_a"].theta == pytest.approx(1.2317, abs=TOL) and h.bubbles["b_b"].theta == pytest.approx(1.0337, abs=TOL)
    assert h.bubbles["b_a"].v == pytest.approx(4.25) and h.bubbles["b_b"].v == pytest.approx(3.25)


def test_three_interests_use_the_same_formulas_with_k_3():
    bs = [bub("b_a", theta=0.9, status="active"), bub("b_b", theta=0.6, status="active"), bub("b_c", theta=0.0)]
    deltas = update_deltas(bs, 1.0, "accept", 0.35)
    p = fit([0.9, 0.6, 0.0])
    for b, d in zip(bs, deltas):
        assert d.dtheta == pytest.approx(0.35 * (1 - p) / 3 - 0.02 * b.theta / 3)
        assert d.dv == pytest.approx(1 / 9)


# ---- rules around the update ---------------------------------------------------------------------------------------------
def test_no_signal_changes_nothing():
    h = history([bub("b_x", theta=0.8, status="active")])
    answer(h, ["b_x"], "decline", None)  # tired / too far / raining
    b = h.bubbles["b_x"]
    assert (b.theta, b.v, b.d) == (0.8, 1.0, 0)


def test_the_decline_counter_only_counts_single_interest_not_interested():
    h = history([bub("b_a", theta=0.8, status="active"), bub("b_b", theta=0.8, status="active")])
    answer(h, ["b_a", "b_b"], "decline", 0.0)
    assert h.bubbles["b_a"].d == 0 and h.bubbles["b_b"].d == 0
    answer(h, ["b_a"], "abandon", 0.0)  # abandoned as "not interested" counts like a decline
    assert h.bubbles["b_a"].d == 1
    answer(h, ["b_a"], "rate", 0.0)  # a 1-star rating is a low score, not a "not interested"
    assert h.bubbles["b_a"].d == 1
    answer(h, ["b_a"], "accept", 1.0)
    assert h.bubbles["b_a"].d == 0


def test_theta_is_clipped_and_strong_dislike_is_avoided_even_from_active():
    h = history([bub("b_x", theta=1.99, status="active")], "flexible")
    for _ in range(5):
        answer(h, ["b_x"], "accept", 1.0)
    assert h.bubbles["b_x"].theta <= config.THETA_CLIP
    h = history([bub("b_y", theta=-0.45, status="active")], "flexible")
    answer(h, ["b_y", "b_unknown"], "rate", 0.0)  # an unknown id is skipped, k = 1
    assert h.bubbles["b_y"].theta < config.AVOID_THETA and h.bubbles["b_y"].status == "avoided"


# ---- scoring and the UCB probe rule ---------------------------------------------------------------------------------------
def test_ucb_orders_probes_like_the_worked_example():
    """LEARNING_METHODS.md §B, ν 0.45: Markets .950, Artisans .877, Café .964 -> café and market win the 2 slots."""
    h = history([bub("b_market", theta=0.0, v=1.0), bub("b_artisan", theta=-0.1, v=1.25), bub("b_cafe", theta=0.6, v=2.0),
                 bub("b_fav", theta=0.8, status="active")], favourites=["b_fav"], probes=["b_market", "b_artisan", "b_cafe"])
    cands = [cand("e1", ["b_fav"]), cand("e2", ["b_fav"]), cand("e3", ["b_fav"]),
             cand("pa", ["b_artisan"], "probe"), cand("pm", ["b_market"], "probe"), cand("pc", ["b_cafe"], "probe")]
    learner = BanditUCB()
    scores = learner.score(cands, h)
    assert ucb(scores["pm"], learner._u["pm"], 0.45) == pytest.approx(0.950, abs=TOL)
    assert ucb(scores["pa"], learner._u["pa"], 0.45) == pytest.approx(0.877, abs=TOL)
    assert ucb(scores["pc"], learner._u["pc"], 0.45) == pytest.approx(0.964, abs=TOL)
    cards = learner.select(cands, scores, h)
    assert [c.candidate.quest_id for c in cards if c.role == "probe"] == ["pc", "pm"]
    assert all(c.p is not None and c.u is not None for c in cards)
    assert learner.notes["nu"] == 0.45 and len(learner.notes["cards"]) == 5


def test_adaptability_sets_exploration():
    h = history([bub("b_x")], "flexible")
    learner = BanditUCB()
    learner.score([cand("q", ["b_x"])], h)
    assert learner._nu == config.NU["flexible"]


# ---- the next prompt follows what was learned ----------------------------------------------------------------------------
def test_two_declines_push_a_favourite_out_of_the_next_prompt():
    favs = [bub(f"b_{n}", theta=0.8, status="active") for n in ("a", "b", "c", "d")]
    h = history(favs)
    trip = h.trip
    first = {b.id for b in select_prompt_bubbles(trip, 0).favourites}
    victim = sorted(first)[0]
    answer(h, [victim], "decline", 0.0)
    answer(h, [victim], "decline", 0.0)
    after = {b.id for b in select_prompt_bubbles(trip, 0).favourites}
    assert victim not in after and len(after) == 3


def test_an_accepted_probe_becomes_active_and_can_be_a_favourite_later():
    h = history([bub("b_new")])
    answer(h, ["b_new"], "accept", 1.0)
    assert h.bubbles["b_new"].status == "active"
    assert "b_new" in {b.id for b in select_prompt_bubbles(h.trip, 0).favourites}  # the only active interest


# ---- live path: events, Undo, replay ---------------------------------------------------------------------------------------
@pytest.fixture
def client():
    return TestClient(app)


def test_registered_and_selectable(client):
    assert "bandit" in LEARNERS and make_learner("bandit").name == "bandit"
    assert client.post("/settings", json={"learner": "bandit"}).json()["trip"]["learner"] == "bandit"
    tel = client.get("/dev/telemetry").json()
    assert "liking" in tel["learner_summary"].lower()


def test_live_board_answer_undo_and_replay(client):
    client.post("/settings", json={"learner": "bandit"})
    j = client.get("/board").json()
    cards = [c for c in j["board"] if c["role"] != "wildcard"]
    assert all(0 < c["p"] < 1 and c["u"] > 0 for c in cards)
    assert j["meta"]["learner"] == "bandit"
    store = get_store()
    card = next((c for c in cards if c["role"] == "probe"), cards[0])
    qid, bids = card["candidate"]["quest_id"], card["candidate"]["bubble_ids"]
    before = {b: store.state.trip.bubbles[b].model_copy() for b in bids}
    expected = update_deltas([before[b] for b in bids], 1.0, "accept", config.ETA[store.state.trip.adaptability])

    client.post("/feedback", json={"quest_id": qid, "kind": "accept"})
    lu = [e for e in store.events if e.type == "LEARNER_UPDATE"]
    assert len(lu) == 1 and lu[0].learner == "bandit"
    for d, e in zip(lu[0].deltas, expected):
        assert d.bubble_id == e.bubble_id and d.dtheta == pytest.approx(e.dtheta) and d.dv == pytest.approx(e.dv)
        assert store.state.trip.bubbles[d.bubble_id].theta == pytest.approx(before[d.bubble_id].theta + e.dtheta)
    assert replay(store.initial(), store.events).model_dump() == store.state.model_dump()

    client.post("/undo")
    for b in bids:
        assert store.state.trip.bubbles[b].theta == pytest.approx(before[b].theta)
        assert store.state.trip.bubbles[b].v == pytest.approx(before[b].v)


def test_a_situational_decline_writes_no_learner_update(client):
    client.post("/settings", json={"learner": "bandit"})
    card = client.get("/board").json()["board"][0]
    client.post("/feedback", json={"quest_id": card["candidate"]["quest_id"], "kind": "decline", "reason": "tired"})
    assert not [e for e in get_store().events if e.type == "LEARNER_UPDATE"]


def test_last_board_notes_show_fit_uncertainty_and_ucb(client):
    client.post("/settings", json={"learner": "bandit"})
    client.get("/board")
    notes = client.get("/dev/telemetry").json()["last_board"]["learner_notes"]
    assert notes["eta"] == config.ETA["balanced"] and notes["nu"] == config.NU["balanced"]
    assert {"p", "u", "ucb", "role", "title"} <= set(notes["cards"][0])
