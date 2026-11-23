"""T4: active-learning probe strategies (learners/active_learning.py; LEARNING_METHODS §B worked example, DECISIONS #106)."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app
from learners import LEARNERS, make_learner
from learners.active_learning import ALEntropy, ALNone, ALRandom, ALThompson, entropy_score, thompson_theta
from learners.bandit_ucb import BanditUCB
from learners.base import Feedback

from .test_bandit_ucb import TOL, bub, cand, history

AL = ["al_none", "al_random", "al_entropy", "al_thompson"]


def worked_example():
    """LEARNING_METHODS §B: Markets θ 0 v 1, Artisans θ −0.1 v 1.25, Café θ 0.6 v 2 (ν 0.45 = balanced)."""
    h = history([bub("b_market", theta=0.0, v=1.0), bub("b_artisan", theta=-0.1, v=1.25), bub("b_cafe", theta=0.6, v=2.0),
                 bub("b_fav", theta=0.8, status="active")], favourites=["b_fav"], probes=["b_market", "b_artisan", "b_cafe"])
    cands = [cand("e1", ["b_fav"]), cand("e2", ["b_fav"]), cand("e3", ["b_fav"]),
             cand("pa", ["b_artisan"], "probe"), cand("pm", ["b_market"], "probe"), cand("pc", ["b_cafe"], "probe")]
    return h, cands


def probes_of(learner, h, cands):
    scores = learner.score(cands, h)
    cards = learner.select(cands, scores, h)
    assert [c.role for c in cards] == ["exploit"] * 3 + ["probe"] * 2
    return [c.candidate.quest_id for c in cards if c.role == "probe"], cards


class FixedNormal:
    """A stand-in rng whose standard normals are given (in the sorted bubble-id order ALThompson draws them)."""

    def __init__(self, z):
        self.z = list(z)

    def standard_normal(self, n):
        assert n == len(self.z)
        return np.array(self.z)


# ---- the formulas --------------------------------------------------------------------------------------------------------
def test_entropy_and_thompson_formulas():
    assert entropy_score(0.5, 1.0) == 1.0 and entropy_score(0.0, 1.0) == 0.0 and entropy_score(1.0, 0.7) == 0.0
    assert entropy_score(0.475, 0.894) == pytest.approx(0.892, abs=TOL)
    assert thompson_theta(0.0, 1.0, 0.9, 1.0) == pytest.approx(0.9)
    assert thompson_theta(0.6, 4.0, 1.0, 1.0) == pytest.approx(1.1)  # more evidence, smaller spread


# ---- the worked example: each strategy picks its own pair ------------------------------------------------------------------
def test_uncertainty_sampling_picks_market_and_artisans():
    h, cands = worked_example()
    learner = ALEntropy()
    picks, _ = probes_of(learner, h, cands)
    assert picks == ["pm", "pa"]  # unc 1.000 and .892 beat the café's .647
    assert learner.probe_score(cands[5]) == pytest.approx(0.647, abs=TOL)


def test_thompson_picks_market_and_cafe_with_the_worked_example_draws():
    h, cands = worked_example()
    h.rng = FixedNormal([-0.4, 0.2, 0.0, 0.9])  # sorted ids: b_artisan, b_cafe, b_fav, b_market
    learner = ALThompson()
    picks, _ = probes_of(learner, h, cands)
    assert picks == ["pm", "pc"]
    by = {c.quest_id: learner.probe_score(c) for c in cands}
    assert (by["pm"], by["pa"], by["pc"]) == (pytest.approx(0.711, abs=TOL), pytest.approx(0.387, abs=TOL),
                                              pytest.approx(0.677, abs=TOL))


def test_none_picks_the_next_best_fits_and_ucb_is_unchanged():
    h, cands = worked_example()
    assert probes_of(ALNone(), h, cands)[0] == ["pc", "pm"]  # p .646 and .500 beat .475
    assert probes_of(BanditUCB(), h, cands)[0] == ["pc", "pm"]  # the bandit's own rule, as before the refactor


def test_random_is_seeded_and_varies_with_the_seed():
    h, cands = worked_example()
    runs = {}
    for seed in range(8):
        h.rng = np.random.default_rng(seed)
        runs[seed] = tuple(probes_of(ALRandom(), h, cands)[0])
    h.rng = np.random.default_rng(3)
    assert tuple(probes_of(ALRandom(), h, cands)[0]) == runs[3]  # same seed, same pair
    assert len(set(runs.values())) > 1  # not always the same pair


# ---- everything except the probe choice is the bandit's -------------------------------------------------------------------
@pytest.mark.parametrize("cls", [ALNone, ALRandom, ALEntropy, ALThompson])
def test_scores_exploit_cards_and_update_match_the_bandit(cls):
    h, cands = worked_example()
    h2, _ = worked_example()
    al, bandit = cls(), BanditUCB()
    s_al, s_b = al.score(cands, h), bandit.score(cands, h2)
    assert s_al == s_b and all(0.0 <= p <= 1.0 for p in s_al.values())
    exploit = lambda L, s, hh: [c.candidate.quest_id for c in L.select(cands, s, hh) if c.role == "exploit"]
    assert exploit(al, s_al, h) == exploit(bandit, s_b, h2)
    fb = Feedback("pa", ["b_artisan"], "decline", 0.0)
    al.update(fb, h)
    bandit.update(fb, h2)
    assert h.bubbles["b_artisan"] == h2.bubbles["b_artisan"] and h.bubbles["b_cafe"] == h2.bubbles["b_cafe"]


@pytest.mark.parametrize("cls", [ALNone, ALRandom, ALEntropy, ALThompson, BanditUCB])
def test_notes_list_the_strategy_and_every_probe_candidate(cls):
    h, cands = worked_example()
    learner = cls()
    picks, _ = probes_of(learner, h, cands)
    n = learner.notes
    assert n["strategy"] == learner.strategy and n["strategy_text"]
    assert {r["quest_id"] for r in n["probe_pool"]} == {"pa", "pm", "pc"}
    assert {r["quest_id"] for r in n["probe_pool"] if r["chosen"]} == set(picks)
    assert all({"p", "u", "ucb", "probe_score"} <= set(r) for r in n["cards"] + n["probe_pool"])
    assert (n["probe_pool"][0]["probe_score"] is None) == (cls is ALRandom)


# ---- through the app --------------------------------------------------------------------------------------------------------
def test_registered_and_documented():
    for name in AL:
        assert name in LEARNERS and make_learner(name).name == name
        assert LEARNERS[name].__doc__ and "bandit" in LEARNERS[name].__doc__


@pytest.mark.parametrize("name", AL)
def test_a_board_per_strategy_shows_the_choice(name):
    c = TestClient(app)
    c.post("/settings", json={"learner": name})
    c.get("/board")
    notes = c.get("/dev/telemetry").json()["last_board"]["learner_notes"]
    assert notes["strategy"] == LEARNERS[name].strategy
    assert len(notes["probe_pool"]) >= 3 and sum(r["chosen"] for r in notes["probe_pool"]) == config.BOARD_PROBE
