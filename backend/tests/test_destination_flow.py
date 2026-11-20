"""First-run flow (DECISIONS #97): destination -> interests (asked once) -> board."""
import json

import pytest
from fastapi.testclient import TestClient

from app import state as state_mod
from app.main import app
from app.state import get_store, replay


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def fresh(mock_env):
    """A fresh install: the committed blank seed (DECISIONS #89)."""
    (mock_env / "seed_state.json").write_text(json.dumps({"display_name": "Traveller", "trip_name": "Taipei", "bubbles": []}))
    state_mod.reset_store()
    return TestClient(app)


def test_a_fresh_install_asks_for_a_destination_then_interests(fresh):
    j = fresh.get("/state").json()
    assert j["needs_destination"] and j["needs_interests"]
    d = {x["key"]: x for x in j["destinations"]}
    assert set(d) == {"taipei", "tokyo"}  # DECISIONS #99
    assert d["tokyo"] == {"key": "tokyo", "label": "Tokyo", "country": "Japan", "region": "Japan"}
    assert d["taipei"]["region"] == "Taiwan"
    j = fresh.post("/settings", json={"city": "tokyo"}).json()
    assert not j["needs_destination"] and j["needs_interests"] and j["trip"]["city"] == "tokyo"
    assert j["landmarks"][0]["name"] and j["city_center"]["label"] == "Tokyo"
    j = fresh.post("/dna/text", json={"text": "temples, night markets"}).json()["state"]
    assert not j["needs_interests"] and not j["needs_destination"]
    board = fresh.get("/board", params={"refresh": "true"}).json()["board"]
    assert len(board) >= 5  # the first board, in Tokyo


def test_interests_are_not_asked_again_on_a_new_trip(fresh):
    fresh.post("/settings", json={"city": "tokyo"})
    fresh.post("/dna/text", json={"text": "temples"})
    j = fresh.post("/trips", json={"name": "Taipei week", "city": "taipei"}).json()
    assert not j["needs_interests"] and not j["needs_destination"] and "b_temples" in j["trip"]["bubbles"]
    assert j["board_hint"] is None  # ready for a board in Taipei straight away


def test_text_with_no_interest_does_not_count_as_asked(fresh):
    fresh.post("/settings", json={"city": "tokyo"})
    j = fresh.post("/dna/text", json={"text": "a"}).json()["state"]
    assert j["needs_interests"]


def test_changing_city_clears_the_old_board_and_anchor(client):
    client.post("/settings", json={"anchor": {"lat": 25.0339, "lng": 121.5645, "label": "Taipei 101"}})
    assert client.get("/board").json()["board"]
    j = client.post("/settings", json={"city": "tokyo"}).json()
    assert j["trip"]["anchor"] is None and j["board"] == [] and j["trip"]["city"] == "tokyo"
    j = client.post("/settings", json={"city": "tokyo"}).json()  # the same city again: nothing is cleared twice
    assert j["trip"]["city"] == "tokyo"


def test_existing_travellers_are_never_sent_back_to_the_first_screen(client):
    j = client.get("/state").json()  # the test seed has interests: an existing traveller
    assert not j["needs_destination"] and not j["needs_interests"]


def test_an_old_log_with_a_board_skips_the_destination_screen(fresh):
    fresh.post("/dna/text", json={"text": "temples"})  # typed before this feature existed: no city was ever picked
    fresh.get("/board")
    j = fresh.get("/state").json()
    assert not j["needs_destination"] and not j["needs_interests"]


def test_flags_replay(fresh):
    fresh.post("/settings", json={"city": "tokyo"})
    fresh.post("/dna/text", json={"text": "sento"})
    s = get_store()
    again = replay(s.initial(), s.events)
    assert again.profile.destination_chosen and again.profile.interests_asked
    assert again.model_dump() == s.state.model_dump()


def test_a_trip_in_a_city_that_is_no_longer_curated_asks_for_a_destination_again(client):
    """Old local data or CITY=florence in .env (DECISIONS #99): pick a curated city instead of crashing on load_city."""
    from app.models import SettingChangeEvent
    s = get_store()
    with s.lock:
        s.emit(SettingChangeEvent(setting="city", value="florence"))  # a city file removed since
    j = client.get("/state").json()
    assert j["needs_destination"] and j["landmarks"] == [] and j["city_center"] is None
    j = client.post("/settings", json={"city": "tokyo"}).json()
    assert not j["needs_destination"] and j["trip"]["city"] == "tokyo"
    assert client.get("/board").json()["board"]  # the repaired trip gets a board
