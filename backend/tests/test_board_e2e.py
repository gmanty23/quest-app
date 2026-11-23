import pytest
from fastapi.testclient import TestClient

from app.board import build_board
from app.main import app
from app.models import Candidate, Card
from app.state import Store, get_store

CITY_PLACES = None


@pytest.fixture
def client():
    return TestClient(app)


def board_of(client, **params):
    r = client.get("/board", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_board_has_six_cards_three_exploit_two_probe_one_wildcard_no_estimates(client):
    j = board_of(client)
    cards = j["board"]
    assert j["generated"] and len(cards) == 6
    assert [c["role"] for c in cards] == ["exploit"] * 3 + ["probe"] * 2 + ["wildcard"]
    assert all(c["p"] is None and c["u"] is None for c in cards)
    assert cards[0]["why"].startswith("Because: ") and cards[3]["why"].startswith("Testing: ")
    assert cards[5]["why"].startswith("Something new: ") and cards[5]["candidate"]["bubble_ids"] == []
    places = [c["candidate"]["place_query"] for c in cards]
    assert len(set(places)) == 6
    for c in cards:
        cand = c["candidate"]
        assert cand["lat"] and cand["lng"] and cand["osm_name"] and cand["distance_km"] is None  # no anchor yet
        assert cand["hook"] and not cand["has_details"] and cand["main_mission"] == ""  # a short card (two-stage, P4)
        assert cand["subquests"] == [] and cand["field_notes"] == []
    meta = j["meta"]
    assert meta["learner"] == "passthrough" and meta["scores"] == {} and meta["board_id"] == 1
    assert len(meta["sent_bubble_ids"]) == 5 and meta["audit"]


def test_board_is_cached_until_refresh(client):
    a = board_of(client)
    b = board_of(client)
    assert not b["generated"] and [c["candidate"]["quest_id"] for c in a["board"]] == [c["candidate"]["quest_id"] for c in b["board"]]
    c = board_of(client, refresh="true")
    assert c["generated"] and c["meta"]["board_id"] == 2


def test_refresh_brings_new_places(client):
    first = {c["candidate"]["place_query"] for c in board_of(client)["board"]}
    second = {c["candidate"]["place_query"] for c in board_of(client, refresh="true")["board"]}
    assert not first & second  # one-round exclusion: the replaced board's places are not repeated


def test_same_seed_same_board(tmp_path, mock_env):
    def run(name):
        s = Store(tmp_path / name, seed=42, city="taipei")
        build_board(s)
        build_board(s)
        return [(c.candidate.quest_id, c.why) for c in s.state.board]
    assert run("a") == run("b")
    other = Store(tmp_path / "c", seed=43, city="taipei")
    build_board(other)
    build_board(other)
    assert [(c.candidate.quest_id, c.why) for c in other.state.board] != run("a")  # a different seed gives a different board


def test_raining_gives_only_indoor_quests(client):
    client.post("/settings", json={"add_constraint": "It is raining"})
    cards = board_of(client)["board"]
    assert len([c for c in cards if c["role"] != "wildcard"]) == 5 and all(c["candidate"]["indoor"] for c in cards)


def test_low_social_battery_is_enforced(client):
    client.post("/settings", json={"battery": 1})
    cards = board_of(client)["board"]
    assert cards and all(c["candidate"]["social_level"] <= 1 for c in cards)


def test_anchor_gives_distances_and_tired_limits_them(client):
    client.post("/settings", json={"anchor": {"lat": 25.0339, "lng": 121.5645, "label": "Taipei 101"}})
    cards = board_of(client)["board"]
    assert all(c["candidate"]["distance_km"] is not None for c in cards)
    client.post("/settings", json={"add_constraint": "I'm tired"})
    tired = board_of(client, refresh="true")["board"]
    assert all(c["candidate"]["distance_km"] <= 1.0 for c in tired)  # may be fewer than 5: the board says so
    meta = client.get("/board").json()["meta"]
    if len([c for c in tired if c["role"] != "wildcard"]) < 5:
        assert "Press Refresh" in meta["note"]


def test_dropped_and_avoided_bubbles_never_in_prompt(client):
    client.post("/bubbles/b_night_markets/drop")
    j = board_of(client)
    sent = j["meta"]["sent_bubble_ids"]
    assert "b_night_markets" not in sent and "b_avoid_tourist_traps" not in sent
    assert all("b_night_markets" not in c["candidate"]["bubble_ids"] for c in j["board"])


def test_a_traveller_without_interests_gets_no_board_and_no_llm_call(client, mock_env):
    import json
    from app import state as state_mod
    (mock_env / "seed_state.json").write_text(json.dumps({"display_name": "T", "trip_name": "Taipei", "bubbles": []}))
    state_mod.reset_store()  # a fresh traveller (the committed seed is blank, DECISIONS #89)
    before = (mock_env / "llm_usage.jsonl").exists()
    j = client.get("/board", params={"refresh": "true"}).json()
    assert j["board"] == [] and "Trip DNA" in j["meta"]["note"] and j["generated"] is False
    assert (mock_env / "llm_usage.jsonl").exists() == before  # nothing was called
    client.post("/dna/text", json={"text": "night markets"})
    assert client.get("/state").json()["board_hint"] is None  # one interest is enough to start
    assert len(client.get("/board", params={"refresh": "true"}).json()["board"]) >= 3


def test_dropping_every_active_bubble_leaves_nothing_to_write_about(client):
    for b in ["night_markets", "temples_shrines", "street_food", "scenic_walks", "museum_days", "hiking_trails", "local_markets", "quiet_cafes"]:
        client.post(f"/bubbles/b_{b}/drop")
    j = client.get("/board", params={"refresh": "true"}).json()
    assert j["board"] == [] and "Trip DNA" in j["meta"]["note"]


def test_pair_quests_show_two_bubble_because(client):
    boards = [board_of(client, refresh="true")["board"] for _ in range(3)]
    assert any(" + " in c["why"] for b in boards for c in b if c["role"] == "exploit")


def test_unknown_learner_is_422_and_real_mode_without_key_is_503(client, monkeypatch):
    assert client.get("/board", params={"learner": "nope"}).status_code == 422
    from app import config
    monkeypatch.setenv("LLM_MOCK", "0")
    config.get_settings.cache_clear()
    r = client.get("/board")
    assert r.status_code == 503 and "OpenRouter key not set" in r.json()["detail"]


# ---- feedback
def test_accept_adds_active_mission_and_keeps_the_card_marked_accepted(client):
    cards = board_of(client)["board"]
    qid = cards[0]["candidate"]["quest_id"]
    j = client.post("/feedback", json={"quest_id": qid, "kind": "accept"}).json()
    assert [c["candidate"]["quest_id"] for c in j["board"]] == [c["candidate"]["quest_id"] for c in cards]  # #98
    assert j["board_accepted"] == [qid]
    assert qid not in [c.candidate.quest_id for c in get_store().state.visible_board()]  # no longer open to feedback
    assert [m["quest_id"] for m in j["active_missions"]] == [qid]
    assert j["trip"]["active_missions"] == [qid] and len(j["trip"]["seen_places"]) == 1
    st = get_store().state
    fb = [e for e in get_store().events if e.type == "FEEDBACK"][-1]
    assert fb.kind == "accept" and fb.y == 1.0 and fb.learner == "passthrough" and len(fb.shown_with) == 6
    assert st.trip.bubbles["b_night_markets"].theta == 0.8  # no learning in the skeleton
    assert not [e for e in get_store().events if e.type == "LEARNER_UPDATE"]


def test_decline_reasons(client):
    ids = [c["candidate"]["quest_id"] for c in board_of(client)["board"]]
    j = client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "not_interested"}).json()
    assert j["trip"]["session_constraints"] == []
    fb = [e for e in get_store().events if e.type == "FEEDBACK"][-1]
    assert fb.y == 0.0
    j = client.post("/feedback", json={"quest_id": ids[1], "kind": "decline", "reason": "too_far"}).json()
    assert j["trip"]["session_constraints"] == [{"text": "Too far", "kind": "too_far"}]
    assert [e for e in get_store().events if e.type == "FEEDBACK"][-1].y is None
    j = client.post("/feedback", json={"quest_id": ids[2], "kind": "decline", "reason": "battery"}).json()
    assert j["trip"]["social_battery"] == 1
    assert len(j["board"]) == 3 and len(j["trip"]["seen_places"]) == 3


def test_decline_custom_text_is_classified(client):
    ids = [c["candidate"]["quest_id"] for c in board_of(client)["board"]]
    j = client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "custom_text": "I don't like crowded places, also it's raining"}).json()
    texts = [c["text"] for c in j["trip"]["session_constraints"]]
    assert "Avoid Crowded Places" in texts and any("raining" in t for t in texts)
    fb = [e for e in get_store().events if e.type == "FEEDBACK"][-1]
    assert fb.y == 0.0 and fb.reason == "custom"
    assert len(j["profile"]["constraint_library"]) == 2


def test_undo_decline_restores_card_and_constraint(client):
    before = board_of(client)["board"]
    ids = [c["candidate"]["quest_id"] for c in before]
    client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "too_far"})
    j = client.post("/undo").json()
    assert [c["candidate"]["quest_id"] for c in j["board"]] == ids
    assert j["trip"]["session_constraints"] == [] and j["trip"]["seen_places"] == []


def test_undo_accept_keeps_mission(client):
    qid = board_of(client)["board"][0]["candidate"]["quest_id"]
    client.post("/feedback", json={"quest_id": qid, "kind": "accept"})
    j = client.post("/undo").json()
    assert j["trip"]["active_missions"] == [qid]


def test_feedback_errors(client):
    board_of(client)
    assert client.post("/feedback", json={"quest_id": "nope", "kind": "accept"}).status_code == 404
    qid = client.get("/board").json()["board"][0]["candidate"]["quest_id"]
    assert client.post("/feedback", json={"quest_id": qid, "kind": "decline"}).status_code == 422
    client.post("/feedback", json={"quest_id": qid, "kind": "accept"})
    assert client.post("/feedback", json={"quest_id": qid, "kind": "accept"}).status_code == 409  # already answered


def test_board_event_logged_with_audit_and_usage(client, mock_env):
    board_of(client)
    ev = [e for e in get_store().events if e.type == "BOARD_SHOWN"][0]
    assert ev.prompt_version == "quest_batch.v10" and ev.latency_s >= 0 and ev.audit
    usage = (mock_env / "llm_usage.jsonl").read_text().splitlines()
    assert len(usage) >= 1 and '"quest_batch"' in usage[0]


def test_a_tokyo_trip_gets_tokyo_places_in_mock_mode(client):
    from app import config
    from app.verifier import match_landmark
    client.post("/trips", json={"name": "Weekend", "city": "tokyo"})
    j = client.get("/board").json()
    assert len(j["board"]) == 6
    tokyo = config.load_city("tokyo")
    assert all(match_landmark(tokyo, c["candidate"]["place_query"]) for c in j["board"])
    assert j["board"][0]["candidate"]["osm_name"] in {lm["name"] for lm in tokyo["landmarks"]}
