"""docs/HOW_TO_ADD_A_LEARNER.md in test form: a new learner = one class + one registry line, nothing else changes."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

import learners
from app.main import app
from app.models import BubbleDelta, Candidate, Card
from app.selection import select_exploit_probe
from app.state import get_store, replay
from learners.base import Feedback, History


class Demo:
    """A toy learner: prefers quests whose title is alphabetically late, nudges theta by +0.1 on accept."""

    name = "demo"
    updates: list[Feedback] = []

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        order = sorted(c.title for c in cands)
        return {c.quest_id: (order.index(c.title) + 1) / (len(cands) + 1) for c in cands}

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        return select_exploit_probe(cands, scores, None, hist.rng, hist.board_context())

    def update(self, fb: Feedback, hist: History) -> None:
        Demo.updates.append(fb)
        if fb.y is not None:
            hist.apply_bubble_deltas(self.name, [BubbleDelta(bubble_id=b, dtheta=0.1 * (2 * fb.y - 1), dv=1.0) for b in fb.bubble_ids])


@pytest.fixture
def client(monkeypatch):
    Demo.updates = []
    monkeypatch.setitem(learners.LEARNERS, "demo", Demo)  # <- the one registry line
    return TestClient(app)


def test_the_new_learner_is_selectable_and_listed(client):
    assert "demo" in client.get("/state").json()["learners"]
    assert client.post("/settings", json={"learner": "demo"}).json()["trip"]["learner"] == "demo"
    assert "demo" in client.get("/dev/telemetry").json()["learners"]


def test_its_scores_reach_the_cards_and_the_event_log(client):
    client.post("/settings", json={"learner": "demo"})
    j = client.get("/board").json()
    assert j["meta"]["learner"] == "demo" and len(j["board"]) == 6  # the learner's 5 + the skeleton's wildcard
    learner_cards = [c for c in j["board"] if c["role"] != "wildcard"]
    assert len(learner_cards) == 5 and all(0 < c["p"] < 1 for c in learner_cards)  # "Fit estimate NN%"
    assert j["board"][-1]["role"] == "wildcard" and j["board"][-1]["p"] is None  # the wildcard is never scored
    exploit = [c["p"] for c in j["board"] if c["role"] == "exploit"]
    assert exploit == sorted(exploit, reverse=True)  # the helper ranked exploit cards by the learner's scores
    assert set(j["meta"]["scores"]) >= {c["candidate"]["quest_id"] for c in learner_cards}


def test_update_gets_the_feedback_and_its_bubble_changes_are_logged_and_undoable(client):
    client.post("/settings", json={"learner": "demo"})
    card = client.get("/board").json()["board"][0]
    qid, bid = card["candidate"]["quest_id"], card["candidate"]["bubble_ids"][0]
    before = get_store().state.trip.bubbles[bid].theta
    client.post("/feedback", json={"quest_id": qid, "kind": "accept"})
    fb = Demo.updates[-1]
    assert (fb.quest_id, fb.kind, fb.y) == (qid, "accept", 1.0) and len(fb.shown_with) == 6
    b = get_store().state.trip.bubbles[bid]
    assert b.theta == pytest.approx(before + 0.1) and b.v == pytest.approx(2.0)
    lu = [e for e in get_store().events if e.type == "LEARNER_UPDATE"]
    assert len(lu) == 1 and lu[0].caused_by == [e for e in get_store().events if e.type == "FEEDBACK"][-1].id
    store = get_store()
    assert replay(store.initial(), store.events).model_dump() == store.state.model_dump()  # replay reproduces the learning
    client.post("/undo")
    assert get_store().state.trip.bubbles[bid].theta == pytest.approx(before)  # Undo reverts the learner's update too
    tel = client.get("/dev/telemetry").json()
    assert any(e["type"] == "LEARNER_UPDATE" and e["undone"] and e["deltas"] for e in tel["events"])


def test_an_unregistered_learner_is_rejected(client):
    assert client.post("/settings", json={"learner": "not_registered"}).status_code == 422
