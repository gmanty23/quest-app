"""Phase 2 fixes, DECISIONS #82 and #103: "How far will you go?" (neighbourhood / nearby / city / region), enforced in code."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import config, mobility
from app.board import prompt_variables, state_fingerprint
from app.main import app
from app.explain import Names, event_label
from app.models import Anchor, Candidate, Constraint, SettingChangeEvent, Trip
from app.selection import select_prompt_bubbles
from app.state import get_store, replay
from app.verifier import distance_filter

TAIPEI_101 = Anchor(lat=25.0339, lng=121.5645, label="Taipei 101")


@pytest.fixture
def client():
    return TestClient(app)


def at(qid, lat, lng):
    return Candidate(quest_id=qid, title=qid, place_query=qid, bubble_ids=["b_a"], llm_role="exploit", lat=lat, lng=lng)


NEAR = at("near", 25.0350, 121.5650)  # ~0.13 km from Taipei 101
MID = at("mid", 25.0410, 121.5560)  # ~1.2 km
NEARBY = at("nearby", 25.0339, 121.5300)  # ~3.5 km
FAR = at("far", 25.0478, 121.5170)  # Taipei Main Station, ~5 km
TAMSUI = at("tamsui", 25.1677, 121.4456)  # ~19 km


def keep(level, *cands, constraints=()):
    t = Trip(trip_id="t", city="taipei", mobility=level, anchor=TAIPEI_101, session_constraints=list(constraints))
    ok, audit, _ = distance_filter([c.model_copy() for c in cands], t.anchor, t.session_constraints, mobility.radius_km(t))
    return [c.quest_id for c in ok], audit


def test_each_level_keeps_what_is_within_its_radius():
    assert keep("neighbourhood", NEAR, MID, NEARBY, FAR)[0] == ["near", "mid"]
    assert keep("nearby", NEAR, MID, NEARBY, TAMSUI)[0] == ["near", "mid", "nearby"]
    assert keep("city", NEAR, MID, FAR, TAMSUI)[0] == ["near", "mid", "far", "tamsui"]  # today's behaviour: no km limit
    assert keep("region", NEAR, FAR, TAMSUI)[0] == ["near", "far", "tamsui"]
    _, audit = keep("neighbourhood", FAR)
    assert audit[0]["reason"].endswith("km > 2 km (your “My neighbourhood” range)")
    _, audit = keep("nearby", TAMSUI)
    assert audit[0]["reason"].endswith("km > 5 km (your “Nearby areas” range)")


def test_tired_still_caps_at_one_km():
    tired = [Constraint(text="Tired", kind="tired")]
    assert keep("region", NEAR, MID, constraints=tired)[0] == ["near"]
    assert keep("nearby", NEAR, MID, constraints=tired)[0] == ["near"]
    t = Trip(trip_id="t", city="taipei", mobility="nearby", anchor=TAIPEI_101, session_constraints=tired)
    assert "short walk (about 1 km)" in mobility.sentence(t, "Taipei")
    _, audit = keep("city", MID, constraints=tired)
    assert "(tired / too far)" in audit[0]["reason"]


def test_without_an_anchor_nothing_is_dropped_but_the_prompt_is_steered():
    t = Trip(trip_id="t", city="taipei", mobility="neighbourhood")
    ok, audit, needs_anchor = distance_filter([FAR.model_copy()], None, [], mobility.radius_km(t))
    assert [c.quest_id for c in ok] == ["far"] and needs_anchor
    assert "neighbourhood" in mobility.sentence(t, "Taipei")


def test_the_prompt_sentence_follows_the_level():
    t = Trip(trip_id="t", city="taipei", anchor=TAIPEI_101)
    assert mobility.sentence(t, "Taipei") == "Anywhere in Taipei."
    t.mobility = "nearby"
    assert "5 km" in mobility.sentence(t, "Taipei") and "Taipei 101" in mobility.sentence(t, "Taipei")
    t.mobility = "region"
    assert "nearby towns" in mobility.sentence(t, "Taipei") and "40 km" in mobility.sentence(t, "Taipei")
    v = prompt_variables("taipei", select_prompt_bubbles(t, 0), t, {"LORE": 0}, [])
    assert v["mobility"] == mobility.sentence(t, "Taipei")


def test_a_day_trip_searches_a_wider_area():
    city = config.load_city("taipei")
    t = Trip(trip_id="t", city="taipei")
    assert mobility.search_box(t, city) == ("city", city["viewbox"])
    t.mobility = "region"
    name, box = mobility.search_box(t, city)
    assert name.startswith("region:") and box["west"] < city["viewbox"]["west"] and box["north"] > city["viewbox"]["north"]


def test_the_setting_is_an_event_changes_the_fingerprint_and_replays(client):
    store = get_store()
    before = state_fingerprint(store.state, "passthrough")
    st = client.post("/settings", json={"mobility": "neighbourhood"}).json()
    assert st["trip"]["mobility"] == "neighbourhood"
    assert state_fingerprint(store.state, "passthrough") != before  # a pre-generated board for the old range is dropped
    assert store.events[-1].type == "SETTING_CHANGE" and store.events[-1].setting == "mobility"
    assert replay(store.initial(), store.events).model_dump() == store.state.model_dump()
    assert client.post("/settings", json={"mobility": "everywhere"}).status_code == 422
    labels = [e["label"] for e in client.get("/dev/telemetry").json()["events"]]
    assert "How far you'll go: My neighbourhood" in labels


def test_a_new_trip_starts_at_anywhere_in_the_city(client):
    st = client.post("/trips", json={"name": "Second", "city": "taipei"}).json()
    assert st["trip"]["mobility"] == "city"


def test_the_board_respects_the_range(client):
    client.post("/settings", json={"anchor": TAIPEI_101.model_dump(), "mobility": "neighbourhood"})
    board = client.get("/board").json()
    assert all(c["candidate"]["distance_km"] <= 2.0 for c in board["board"])


def test_the_removed_street_level_still_loads_and_replays_as_neighbourhood(client):
    """DECISIONS #103: "Around the corner" (street, 0.5 km) is gone; old caches and old events become "My neighbourhood"."""
    assert Trip(trip_id="t", city="taipei", mobility="street").mobility == "neighbourhood"
    assert mobility.legacy_level("street") == "neighbourhood" and mobility.legacy_level("city") == "city"
    assert client.post("/settings", json={"mobility": "street"}).status_code == 422
    store = get_store()
    ev = SettingChangeEvent(setting="mobility", value="street")
    st = replay(store.initial(), [*store.events, ev])
    assert st.trips[st.current_trip_id].mobility == "neighbourhood"
    assert event_label(ev, Names(store.state, store.events)) == "How far you'll go: My neighbourhood"
