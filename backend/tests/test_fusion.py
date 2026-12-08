"""Fusion learner (learners/fusion.py, LEARNING_METHODS §E, DECISIONS #140)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import Bubble, Candidate, Trip
from learners import Fusion
from learners import fusion as F
from learners.base import Feedback, History


def bub(i, theta=0.0, v=1.0):
    return Bubble(id=i, name=i, theta=theta, v=v, status="active", origin="user_explicit")


def cand(q, ids, role="exploit"):
    return Candidate(quest_id=q, title=f"Quest {q}", place_query=f"Place {q}", bubble_ids=list(ids), llm_role=role)


def hist(bubbles):
    trip = Trip(trip_id="t", city="taipei", bubbles={b.id: b for b in bubbles})
    return History(bubbles=trip.bubbles, trip=trip, favourite_ids={b.id for b in bubbles})


def test_worked_examples_of_the_design():
    # cold start: p_B .50 (u 1.0), p_L .80
    assert F.fuse(0.5, 1.0, 0.8, "linear", 0.5)[0] == pytest.approx(0.650)
    assert F.fuse(0.5, 1.0, 0.8, "logit", 0.5)[0] == pytest.approx(0.667, abs=1e-3)
    assert F.fuse(0.5, 1.0, 0.8, "gated", 0.5) == (pytest.approx(0.800), 0.0)
    assert F.fuse(0.7, 0.2, 0.3, "gated", 0.5)[0] == pytest.approx(0.8 * 0.7 + 0.2 * 0.3)  # evidence: bandit leads
    assert F.fuse(0.7, 0.2, None, "gated", 0.5) == (0.7, 1.0)  # no AI estimate: the bandit's fit
    assert F.fusion_probe_score(0.5, 1.0) == 1.0 and F.fusion_probe_score(0.9, 1.0) == pytest.approx(0.36)


def test_ai_failure_falls_back_to_the_bandit(monkeypatch):
    monkeypatch.setattr(F.FewShot, "score", lambda self, cands, hist: {})
    bs = [bub("a", 1.0, 3.0), bub("b", -1.0, 3.0)]
    cands = [cand("q1", ["a"]), cand("q2", ["b"])]
    p = Fusion().score(cands, hist(bs))
    assert p["q1"] == pytest.approx(F.fit([1.0])) and p["q2"] == pytest.approx(F.fit([-1.0]))


def test_partial_ai_scores_and_notes(monkeypatch):
    monkeypatch.setattr(F.FewShot, "score", lambda self, cands, hist: {"e0": 0.9})
    bs = [bub("a"), bub("b", 0.5, 4.0)]
    cands = [cand(f"e{i}", ["a"] if i % 2 == 0 else ["b"]) for i in range(5)]
    cands += [cand(f"r{i}", ["b"], "probe") for i in range(5)]
    lr, h = Fusion(), hist(bs)
    scores = lr.score(cands, h)
    assert scores["e0"] == pytest.approx(0.9)  # u = 1 for a fresh interest: the AI decides
    cards = lr.select(cands, scores, h)
    assert len(cards) == 5 and lr.notes["ai_scored"] == 1 and lr.notes["nu"] is not None
    assert {"p_bandit", "p_ai", "w_bandit"} <= set(lr.notes["cards"][0])


def test_update_is_the_bandits_and_skips_situational():
    h = hist([bub("a")])
    Fusion().update(Feedback("q", ["a"], "accept", 1.0), h)
    assert h.bubbles["a"].theta > 0
    h2 = hist([bub("a")])
    Fusion().update(Feedback("q", ["a"], "decline", None), h2)
    assert h2.bubbles["a"].theta == 0.0


@pytest.mark.parametrize("rule", ["gated", "linear", "logit"])
def test_board_in_mock_mode_for_each_rule(monkeypatch, rule):
    monkeypatch.setenv("FUSION_RULE", rule)
    from app import config

    config.get_settings.cache_clear()
    j = TestClient(app).get("/board", params={"learner": "fusion"}).json()
    config.get_settings.cache_clear()
    assert j["meta"]["learner"] == "fusion" and len(j["board"]) == config.BOARD_SIZE_TOTAL
