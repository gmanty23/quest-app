from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import badges, config
from app.main import app
from app.state import get_store
from app.suggest import maybe_suggest, should_suggest


@pytest.fixture
def client():
    return TestClient(app)


def events(type_):
    return [e for e in get_store().events if e.type == type_]


def board(client, **p):
    return client.get("/board", params=p).json()["board"]


@pytest.fixture
def mission(client):
    """An accepted mission: returns its quest_id."""
    qid = board(client)[0]["candidate"]["quest_id"]
    assert client.post("/feedback", json={"quest_id": qid, "kind": "accept"}).status_code == 200
    return qid


# ---- accept keeps the card on the board (DECISIONS #98)
def test_an_accepted_card_stays_in_place_and_is_marked_accepted(client):
    before = [c["candidate"]["quest_id"] for c in board(client)]
    accepted, declined = before[1], before[2]
    j = client.post("/feedback", json={"quest_id": accepted, "kind": "accept"}).json()
    assert [c["candidate"]["quest_id"] for c in j["board"]] == before  # same cards, same order
    assert j["board_accepted"] == [accepted]
    j = client.post("/feedback", json={"quest_id": declined, "kind": "decline", "reason": "too_far"}).json()
    assert declined not in [c["candidate"]["quest_id"] for c in j["board"]]  # a declined card still leaves
    assert j["board_accepted"] == [accepted]
    b = client.get("/board").json()
    assert accepted in [c["candidate"]["quest_id"] for c in b["board"]] and b["board_accepted"] == [accepted]
    r = client.post("/feedback", json={"quest_id": accepted, "kind": "accept"})
    assert r.status_code == 409  # answered once: it is shown, but not open to feedback again


def test_a_completed_card_stays_accepted_and_an_abandoned_one_leaves(client):
    ids = [c["candidate"]["quest_id"] for c in board(client)]
    for q in ids[:2]:
        client.post("/feedback", json={"quest_id": q, "kind": "accept"})
    j = client.post(f"/missions/{ids[0]}/complete", json={"stars": 4}).json()
    assert j["board_accepted"] == ids[:2]
    j = client.post(f"/missions/{ids[1]}/abandon", json={}).json()
    assert j["board_accepted"] == [ids[0]] and ids[1] not in [c["candidate"]["quest_id"] for c in j["board"]]
    j = client.get("/board", params={"refresh": True}).json()
    assert j["board_accepted"] == []  # a new board starts clean


# ---- Trip DNA text
def test_dna_text_adds_merges_and_avoids(client):
    r = client.post("/dna/text", json={"text": "I want hiking trails, street food and avoid crowded malls"})
    assert r.status_code == 200
    j = r.json()
    assert j["added"] == ["Hiking Trails"] or "Hiking Trails" in j["added"] or "Hiking Trails" in j["merged"]
    assert "Street Food" in j["merged"] and j["avoided"] == ["Crowded Malls"]  # the "Avoid" prefix is stripped (Phase 2 P2)
    bubbles = j["state"]["trip"]["bubbles"]
    assert bubbles["b_crowded_malls"]["status"] == "avoided" and bubbles["b_crowded_malls"]["origin"] == "user_explicit"
    assert [e.source for e in events("BUBBLE_EXTRACTED")]


def test_dna_text_new_bubble_is_active_typed(client):
    j = client.post("/dna/text", json={"text": "board games, ramen"}).json()
    assert set(j["added"]) == {"Board Games", "Ramen"}
    b = j["state"]["trip"]["bubbles"]["b_board_games"]
    assert (b["status"], b["theta"], b["origin"]) == ("active", 0.8, "user_explicit")


def test_dna_text_retyping_an_existing_bubble_is_a_merge_and_does_not_duplicate(client):
    j = client.post("/dna/text", json={"text": "museum days"}).json()
    assert "Museum Days" in j["merged"] and j["added"] == []
    j = client.post("/dna/text", json={"text": "avoid tourist traps"}).json()
    assert j["added"] == [] and j["avoided"] == []  # already avoided: nothing duplicated


def test_typing_a_dropped_bubble_brings_it_back(client):
    client.post("/bubbles/b_museum_days/drop")
    j = client.post("/dna/text", json={"text": "museum days"}).json()
    assert j["added"] == ["Museum Days"]
    b = j["state"]["trip"]["bubbles"]["b_museum_days"]
    assert (b["status"], b["theta"]) == ("active", 0.8) and j["state"]["trip"]["dropped"] == []


def test_dna_text_empty_is_422(client):
    assert client.post("/dna/text", json={"text": "  "}).status_code == 422


# ---- complete
def test_complete_with_stars_creates_stamp_and_rating_signal(client, mission):
    j = client.post(f"/missions/{mission}/complete", json={"stars": 5, "note": "", "pin": True}).json()
    assert j["trip"]["active_missions"] == [] and j["active_missions"] == []
    s = j["profile"]["stamps"][0]
    assert (s["quest_id"], s["stars"], s["pinned"], s["city"]) == (mission, 5, True, "taipei")
    assert s["badge_motto"] and s["primary_bubble_id"]
    fb = events("FEEDBACK")[-1]
    assert fb.kind == "rate" and fb.y == 1.0 and fb.stars == 5


@pytest.mark.parametrize("stars,save,kind,y", [(3, False, "rate", 0.5), (1, False, "rate", 0.0), (2, True, "save", 1.0), (None, True, "save", 1.0)])
def test_rating_signals(client, mission, stars, save, kind, y):
    client.post(f"/missions/{mission}/complete", json={"stars": stars, "save_pref": save})
    fb = events("FEEDBACK")[-1]
    assert (fb.kind, fb.y) == (kind, y)
    assert len(events("FEEDBACK")) == 2  # the accept + exactly one rating event (rating and save are the same event)


def test_complete_without_rating_makes_stamp_but_no_feedback(client, mission):
    j = client.post(f"/missions/{mission}/complete", json={}).json()
    assert len(j["profile"]["stamps"]) == 1 and len(events("FEEDBACK")) == 1  # only the accept


def test_complete_note_is_mined_for_suggested_bubbles(client, mission):
    j = client.post(f"/missions/{mission}/complete", json={"stars": 4, "note": "hot springs, night views"}).json()
    bubbles = j["trip"]["bubbles"]
    for name in ("Hot Springs", "Night Views"):
        b = next(b for b in bubbles.values() if b["name"] == name)
        assert (b["status"], b["theta"]) == ("suggested", 0.0) and b["origin"] == "ai_inferred"
    assert j["profile"]["stamps"][0]["note"] == "hot springs, night views"


def test_complete_errors(client, mission):
    assert client.post("/missions/q_nope/complete", json={}).status_code == 409
    assert client.post(f"/missions/{mission}/complete", json={"stars": 6}).status_code == 422
    assert client.post(f"/missions/{mission}/complete", json={"stars": 0}).status_code == 422


def test_undo_after_rating_keeps_the_stamp(client, mission):
    client.post(f"/missions/{mission}/complete", json={"stars": 5})
    j = client.post("/undo").json()
    assert len(j["profile"]["stamps"]) == 1 and j["trip"]["active_missions"] == []


# ---- abandon
@pytest.mark.parametrize("body,y,constraint", [
    ({}, None, None), ({"reason": "not_interested"}, 0.0, None), ({"reason": "too_far"}, None, "Too far"),
    ({"custom_text": "I don't like queues"}, 0.0, "Avoid Queues"),
])
def test_abandon_can_teach(client, mission, body, y, constraint):
    j = client.post(f"/missions/{mission}/abandon", json=body).json()
    assert j["trip"]["active_missions"] == [] and j["profile"]["stamps"] == []
    fb = events("FEEDBACK")[-1]
    assert fb.kind == "abandon" and fb.y == y
    texts = [c["text"] for c in j["trip"]["session_constraints"]]
    assert (constraint in texts) if constraint else (texts == [])
    assert len(events("MISSION_ABANDONED")) == 1


def test_abandon_requires_active_mission(client):
    assert client.post("/missions/q_nope/abandon", json={}).status_code == 409


def test_undo_abandon_removes_the_signal_not_the_abandon(client, mission):
    client.post(f"/missions/{mission}/abandon", json={"reason": "too_far"})
    j = client.post("/undo").json()
    assert j["trip"]["session_constraints"] == [] and j["trip"]["active_missions"] == []


# ---- stamps
def test_pin_unpin(client, mission):
    client.post(f"/missions/{mission}/complete", json={"stars": 4})
    j = client.post(f"/stamps/{mission}/pin").json()
    assert j["profile"]["stamps"][0]["pinned"] is True
    j = client.post(f"/stamps/{mission}/unpin").json()
    assert j["profile"]["stamps"][0]["pinned"] is False
    assert client.post("/stamps/q_nope/pin").status_code == 404
    assert client.post(f"/stamps/{mission}/dance").status_code == 422


# ---- field notes
def test_ask_adds_a_note_and_a_suggested_bubble(client, mission):
    j = client.post("/field-notes/ask", json={"quest_id": mission, "question": "Who built this and why? Any good tea nearby?"}).json()
    notes = j["extra_notes"][mission]
    assert len(notes) == 1 and notes[0]["type"] == "LORE" and notes[0]["title"] and notes[0]["text"]
    assert any(b["name"] == "Quiet Cafés" for b in j["trip"]["bubbles"].values())  # extracted bubble -> suggested path
    assert events("FIELD_NOTE_ANSWERED")[0].question.startswith("Who built")


def test_ask_prefers_the_helpful_style(client, mission):
    for _ in range(3):
        client.post("/field-notes/helpful", json={"category": "SURVIVAL", "quest_id": mission})
    j = client.post("/field-notes/ask", json={"quest_id": mission, "question": "tell me something"}).json()
    assert j["extra_notes"][mission][0]["type"] == "SURVIVAL" and j["profile"]["helpful_counts"]["SURVIVAL"] == 3


def test_ask_errors_and_helpful(client, mission):
    assert client.post("/field-notes/ask", json={"quest_id": mission, "question": " "}).status_code == 422
    assert client.post("/field-notes/ask", json={"quest_id": "nope", "question": "x"}).status_code == 404
    assert client.post("/field-notes/helpful", json={"category": "NOPE"}).status_code == 422
    j = client.post("/field-notes/helpful", json={"category": "LORE"}).json()
    assert j["profile"]["helpful_counts"] == {"LORE": 1, "HINT": 0, "SURVIVAL": 0}


# ---- archetype
def test_archetype_only_on_request_and_clears_drift_flag(client):
    st = client.get("/state").json()
    assert st["trip"]["archetype"] is None
    j = client.post("/archetype").json()
    a = j["trip"]["archetype"]
    assert a["title"] and len(a["title"].split()) <= 4 and a["bio"]
    assert j["trip"]["archetype_needs_refresh"] is False
    client.post("/dna/text", json={"text": "board games"})
    # a new typed bubble does not change the top-3 set when ties favour the existing ones, but it may; the
    # archetype itself is never regenerated automatically:
    assert client.get("/state").json()["trip"]["archetype"] == a
    assert len(events("ARCHETYPE_UPDATED")) == 1


def test_archetype_drift_flag_is_set_when_top3_changes(client):
    client.post("/archetype")
    store = get_store()
    from app.models import Bubble, BubbleExtractedEvent
    store.emit(BubbleExtractedEvent(source="trip_dna", bubble=Bubble(id="b_top", name="Top", theta=2.0, status="active", origin="user_explicit")))
    assert client.get("/state").json()["trip"]["archetype_needs_refresh"] is True


# ---- background bubble suggester
def test_should_suggest_cadence(monkeypatch, client):
    monkeypatch.setenv("BUBBLE_SUGGEST_EVERY", "3")
    monkeypatch.setenv("BUBBLE_SUGGEST_MIN_MINUTES", "10")
    config.get_settings.cache_clear()
    store = get_store()
    now = datetime.now(timezone.utc)
    store.state.feedback_count = 2
    assert not should_suggest(store, now)
    store.state.feedback_count = 3
    assert should_suggest(store, now)
    store.state.last_suggest_t = (now - timedelta(minutes=5)).isoformat()
    assert not should_suggest(store, now)  # too soon after the last one
    assert should_suggest(store, now + timedelta(minutes=6))
    store.state.feedback_count = 0
    assert not should_suggest(store, now)


def test_suggester_runs_in_the_background_after_feedback(monkeypatch, client):
    monkeypatch.setenv("BUBBLE_SUGGEST_EVERY", "2")
    monkeypatch.setenv("BUBBLE_SUGGEST_MIN_MINUTES", "0")
    config.get_settings.cache_clear()
    cards = board(client)
    for c in cards[:2]:
        client.post("/feedback", json={"quest_id": c["candidate"]["quest_id"], "kind": "decline", "reason": "not_interested"})
    sug = [e for e in events("BUBBLE_EXTRACTED") if e.source == "bubble_suggest"]
    assert 1 <= len(sug) <= 2
    for e in sug:
        assert e.bubble.status == "suggested" and e.bubble.theta == 0.0
    # it also appears in the next /state: the Trip DNA tab shows it when the user comes back
    names = [b["name"] for b in client.get("/state").json()["trip"]["bubbles"].values() if b["status"] == "suggested"]
    assert all(e.bubble.name in names for e in sug)


def test_suggester_does_nothing_when_not_due_and_survives_errors(monkeypatch, client):
    monkeypatch.setenv("BUBBLE_SUGGEST_EVERY", "5")
    config.get_settings.cache_clear()
    store = get_store()
    assert maybe_suggest(store) == []

    class Boom:
        def call(self, *a, **k):
            raise RuntimeError("down")
    store.state.feedback_count = 5
    assert maybe_suggest(store, llm=Boom()) == []  # a background task never raises


def test_there_is_no_cap_suggestions_never_disappear_on_their_own(client):
    from app.bubbles import add_suggested
    store = get_store()
    for i in range(30):
        assert add_suggested(store, f"Interest number {i}", "test")
    names = [b.name for b in store.state.trip.bubbles.values() if b.status == "suggested"]
    assert len(names) == 30 and names[0] == "Interest number 0"  # the oldest is still there
    assert add_suggested(store, "Interest number 3", "test") is None  # no duplicates
    assert add_suggested(store, "x", "test") is None
    assert not [e for e in events("BUBBLE_STATUS_CHANGE") if e.action == "drop"]  # nothing was deleted behind your back


def test_suggestions_skip_what_was_dropped_on_any_trip(client):
    from app.bubbles import add_suggested
    store = get_store()
    assert add_suggested(store, "Hot Springs", "test")
    client.post("/bubbles/b_hot_springs/drop")
    assert add_suggested(store, "Hot Springs", "test") is None  # dropped: not suggested again
    client.post("/trips", json={"name": "Other", "city": "taipei"})
    assert add_suggested(store, "Hot Springs", "test") is None  # one interest set per person (#95): still dropped


# ---- badge styles
def test_style_lookup():
    assert badges.style_for("Night Markets")["icon"] == "moon"
    assert badges.style_for("b_street_food")["icon"] == "utensils"
    assert badges.style_for("Temples & Shrines")["icon"] == "landmark"
    assert badges.style_for("Quiet Cafés")["icon"] == "coffee"
    assert badges.style_for("Hot Springs")["icon"] == "bath"
    assert badges.style_for("Soccer & Local Teams")["icon"] == "compass"  # whole words only: "teams" is not "tea"
    assert badges.style_for("Avoid Tourist Traps")["icon"] == "compass"  # "traps" is not "trails", "tourist" is not "art"
    assert badges.style_for("Smart Parties")["icon"] == "compass"  # "smart" does not contain the word "art"
    assert badges.style_for("Hiking Trails")["icon"] == "mountain" and badges.style_for("Scenic Walks")["icon"] == "footprints"
    assert badges.style_for("Museum Days")["icon"] == "palette" and badges.style_for("Local Markets")["icon"] == "store"
    assert badges.style_for("Night Markets")["icon"] == "moon"  # first rule wins over "markets"
    assert badges.style_for("anything unknown at all") == badges.DEFAULT
    assert {r[0] for r in badges.RULES} <= set(badges.ICONS) and {r[0] for r in badges.RULES} | {'compass'} == set(badges.ICONS) and badges.DEFAULT["icon"] in badges.ICONS


def test_state_carries_bubble_styles(client):
    st = client.get("/state").json()
    assert set(st["bubble_styles"]) == set(st["trip"]["bubbles"])
    assert st["bubble_styles"]["b_night_markets"]["icon"] == "moon"
    assert all(v["icon"] in badges.ICONS for v in st["bubble_styles"].values())


def test_typed_dislike_of_an_existing_interest_avoids_it_and_undo_restores_it(client):
    """DECISIONS #147 (scenario test S1, F15): the AI answers merge_id + avoid; the interest becomes avoided."""
    assert client.get("/state").json()["trip"]["bubbles"]["b_street_food"]["status"] == "active"
    j = client.post("/dna/text", json={"text": "I don't like street food"}).json()
    b = j["state"]["trip"]["bubbles"]["b_street_food"]
    assert j["avoided"] == ["Street Food"] and j["added"] == [] and (b["status"], b["theta"]) == ("avoided", -1.0)
    assert not any(k.startswith("b_avoid_street") or "like" in k for k in j["state"]["trip"]["bubbles"])
    assert [e.action for e in events("BUBBLE_STATUS_CHANGE")] == ["avoid"]
    assert client.get("/dev/telemetry").status_code == 200  # Developer Mode labels the new action
    assert client.post("/undo").json()["trip"]["bubbles"]["b_street_food"]["status"] == "active"


def test_avoid_prefix_for_an_active_interest_avoids_that_interest(client):
    j = client.post("/dna/text", json={"text": "avoid night markets"}).json()
    assert j["avoided"] == ["Night Markets"] and j["state"]["trip"]["bubbles"]["b_night_markets"]["status"] == "avoided"
    st = client.post("/bubbles/b_night_markets/restore").json()
    assert st["trip"]["bubbles"]["b_night_markets"]["status"] == "active"


def test_register_bubbles_avoids_an_existing_interest(client):
    from app.bubbles import Proposal, register_bubbles
    from app.state import get_store

    r = register_bubbles(get_store(), [Proposal("Avoid Museum Days", typed=True, avoid=True)], "trip_dna")
    assert r.avoided == ["Museum Days"] and r.created == []
    assert get_store().state.trip.bubbles["b_museum_days"].status == "avoided"
