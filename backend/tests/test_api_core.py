import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import BoardShownEvent, Candidate, Card, FeedbackEvent
from app.state import get_store

import learners


@pytest.fixture
def client(monkeypatch):
    class _L:  # S4 registers the real passthrough learner; here a stand-in keeps /settings validation honest
        name = "passthrough"
    monkeypatch.setitem(learners.LEARNERS, "passthrough", _L)
    return TestClient(app)


def test_get_state(client):
    r = client.get("/state")
    assert r.status_code == 200
    j = r.json()
    assert j["profile"]["display_name"] == "Alice M." and j["trip"]["city"] == "taipei"
    assert j["llm_mock"] and j["geo_mock"] and j["can_undo"] is False
    assert "taipei" in j["cities"] and len(j["landmarks"]) >= 40
    assert j["board"] == [] and j["trips"][0]["trip_id"] == "trip_1"


def test_settings_battery_anchor_constraints(client):
    j = client.post("/settings", json={"battery": 1, "adaptability": "flexible"}).json()
    assert j["trip"]["social_battery"] == 1 and j["trip"]["adaptability"] == "flexible"
    j = client.post("/settings", json={"anchor": {"lat": 25.03, "lng": 121.56, "label": "Taipei 101"}}).json()
    assert j["trip"]["anchor"]["label"] == "Taipei 101"
    j = client.post("/settings", json={"anchor": None}).json()
    assert j["trip"]["anchor"] is None  # explicit null clears
    j = client.post("/settings", json={"add_constraint": "it is raining"}).json()
    assert j["trip"]["session_constraints"] == [{"text": "it is raining", "kind": "raining"}]
    assert j["profile"]["constraint_library"][0]["uses"] == 1
    j = client.post("/settings", json={"remove_constraint": "it is raining"}).json()
    assert j["trip"]["session_constraints"] == [] and len(j["profile"]["constraint_library"]) == 1


def test_settings_validation(client):
    assert client.post("/settings", json={"battery": 5}).status_code == 422
    assert client.post("/settings", json={"learner": "nope"}).status_code == 422
    assert client.post("/settings", json={"city": "atlantis"}).status_code == 422
    assert client.post("/settings", json={"learner": "passthrough"}).status_code == 200


def test_bubble_actions(client):
    j = client.post("/bubbles/b_museum_days/mute").json()
    assert "b_museum_days" not in j["trip"]["enabled_bubble_ids"]
    j = client.post("/bubbles/b_museum_days/unmute").json()
    assert "b_museum_days" in j["trip"]["enabled_bubble_ids"]
    j = client.post("/bubbles/b_avoid_tourist_traps/restore").json()
    b = j["profile"]["bubbles"]["b_avoid_tourist_traps"]
    assert b["status"] == "active" and b["theta"] == 0.2
    assert client.post("/bubbles/b_nope/keep").status_code == 404
    assert client.post("/bubbles/b_museum_days/explode").status_code == 422


def test_trips_create_and_switch(client):
    j = client.post("/trips", json={"name": "Weekend", "city": "florence"}).json()
    assert j["trip"]["city"] == "florence" and j["trip"]["name"] == "Weekend" and len(j["trips"]) == 2
    assert j["landmarks"][0]["name"] == "Duomo di Firenze"
    j = client.post("/trips", json={"trip_id": "trip_1"}).json()
    assert j["trip"]["trip_id"] == "trip_1"
    assert client.post("/trips", json={"trip_id": "trip_9"}).status_code == 404
    assert client.post("/trips", json={"name": "x", "city": "atlantis"}).status_code == 422


def test_undo_endpoint(client):
    assert client.post("/undo").status_code == 409
    store = get_store()
    c = Candidate(quest_id="q1", title="T", place_query="Longshan Temple", bubble_ids=["b_street_food"],
                  llm_role="exploit", main_mission="m")
    store.emit(BoardShownEvent(cards=[Card(candidate=c, role="exploit", why="x")], candidates=[c]))
    store.emit(FeedbackEvent(quest_id="q1", kind="decline"))
    j = client.get("/state").json()
    assert j["board"] == [] and j["can_undo"] and j["last_feedback_id"]
    j = client.post("/undo").json()
    assert len(j["board"]) == 1 and not j["can_undo"]
