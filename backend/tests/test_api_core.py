import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import BoardShownEvent, Candidate, Card, FeedbackEvent
from app.state import get_store



@pytest.fixture
def client():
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
    j = client.post("/bubbles/b_avoid_tourist_traps/restore").json()
    b = j["trip"]["bubbles"]["b_avoid_tourist_traps"]
    assert b["status"] == "active" and b["theta"] == 0.2
    assert client.post("/bubbles/b_nope/keep").status_code == 404
    assert client.post("/bubbles/b_museum_days/explode").status_code == 422
    assert client.post("/bubbles/b_museum_days/mute").status_code == 422  # mute is gone: drop replaces it


def test_drop_a_bubble_then_undo(client):
    j = client.post("/bubbles/b_museum_days/drop").json()
    assert "b_museum_days" not in j["trip"]["bubbles"] and j["trip"]["dropped"] == ["b_museum_days"]
    assert "b_museum_days" not in j["bubble_styles"]
    assert j["can_undo"] and j["last_feedback_id"]
    assert client.post("/bubbles/b_museum_days/drop").status_code == 404  # already gone
    j = client.post("/undo").json()
    assert "b_museum_days" in j["trip"]["bubbles"] and j["trip"]["dropped"] == []
    assert j["trip"]["bubbles"]["b_museum_days"]["theta"] == 0.8


def test_dropping_says_nothing_about_taste(client):
    before = client.get("/state").json()["trip"]["bubbles"]
    after = client.post("/bubbles/b_museum_days/drop").json()["trip"]["bubbles"]
    assert {k: v for k, v in before.items() if k != "b_museum_days"} == after  # nothing else changed, nothing avoided
    assert not [e for e in get_store().events if e.type in ("FEEDBACK", "LEARNER_UPDATE")]


def test_a_new_trip_starts_blank_and_the_old_one_keeps_its_dna(client):
    j = client.post("/trips", json={"name": "Weekend", "city": "florence"}).json()
    assert j["trip"]["bubbles"] == {} and j["bubble_styles"] == {} and j["board"] == []
    assert "Trip DNA" in j["board_hint"]  # the Quests tab tells you to add interests first
    old = next(t for t in j["trips"] if t["trip_id"] == "trip_1")
    assert old["n_bubbles"] == 9 and "Night Markets" in old["bubble_names"] and "Avoid Tourist Traps" not in old["bubble_names"]
    assert client.get("/board").json()["board"] == [] and not [e for e in get_store().events if e.type == "BOARD_SHOWN"]  # no LLM call
    back = client.post("/trips", json={"trip_id": "trip_1"}).json()
    assert len(back["trip"]["bubbles"]) == 9 and back["board_hint"] is None


def test_load_interests_from_another_trip(client):
    client.post("/bubbles/b_museum_days/drop")
    client.post("/settings", json={"battery": 1})
    j = client.post("/trips", json={"name": "Again", "city": "taipei", "copy_from_trip_id": "trip_1"}).json()
    b = j["trip"]["bubbles"]
    assert set(b) == {k for k in client.post("/trips", json={"trip_id": "trip_1"}).json()["trip"]["bubbles"]}  # same set as the source
    assert "b_museum_days" not in b  # what was dropped there is not copied
    j = client.post("/trips", json={"name": "Copy 2", "city": "taipei", "copy_from_trip_id": "trip_1"}).json()
    nm = j["trip"]["bubbles"]["b_night_markets"]
    assert (nm["status"], nm["theta"], nm["v"], nm["d"]) == ("active", 0.8, 1.0, 0)  # taste kept, confidence reset
    assert j["trip"]["bubbles"]["b_avoid_tourist_traps"]["status"] == "avoided"
    assert j["trip"]["social_battery"] == 2 and j["trip"]["dropped"] == []  # a fresh trip: settings and tombstones are not copied
    assert client.post("/trips", json={"name": "x", "copy_from_trip_id": "trip_99"}).status_code == 404


def test_deleting_in_the_copy_leaves_the_source_alone(client):
    client.post("/trips", json={"name": "Copy", "city": "taipei", "copy_from_trip_id": "trip_1"})
    client.post("/bubbles/b_night_markets/drop")
    j = client.post("/trips", json={"trip_id": "trip_1"}).json()
    assert "b_night_markets" in j["trip"]["bubbles"] and j["trip"]["dropped"] == []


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


def test_state_never_contains_an_empty_theme(client):
    from app.models import Bubble, BubbleExtractedEvent
    get_store().emit(BubbleExtractedEvent(source="bubble_suggest", bubble=Bubble(id="b_photo", name="Photography", status="suggested", origin="ai_inferred")))
    st = client.get("/state").json()
    themes = {t["id"] for t in st["themes"]}
    assert all(b["theme"] in themes for b in st["trip"]["bubbles"].values())
    assert st["trip"]["bubbles"]["b_photo"]["theme"] == "culture" and st["bubble_styles"]["b_photo"]["theme"] == "culture"
