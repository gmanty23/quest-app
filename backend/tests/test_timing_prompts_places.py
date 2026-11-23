"""Six-fixes batch: time estimates and the mission timer (#106), BeReal photo prompts (#107), the landmark photo on the
board (#108), and the "I'm near…" place search (#105)."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app import photo_prompts, timing
from app.main import app
from app.models import MissionDetails, QuestDetailsWrittenEvent
from app.state import get_store, replay


@pytest.fixture
def client():
    return TestClient(app)


# ---- timing
def test_estimate_minutes():
    assert timing.estimate_minutes(3, None) == (50, 65)  # 15 + 3 x 12, no travel without "I'm near…"
    assert timing.estimate_minutes(0, None) == timing.estimate_minutes(4, None)  # not written yet: 4 steps assumed
    lo_walk, _ = timing.estimate_minutes(3, 1.5)  # 20 min on foot
    lo_ride, _ = timing.estimate_minutes(3, 10.0)  # 30 min ride + 10
    assert lo_walk == 70 and lo_ride == 90
    for n, d in [(2, None), (5, 0.3), (6, 40.0)]:
        lo, hi = timing.estimate_minutes(n, d)
        assert lo % 5 == 0 and hi % 5 == 0 and hi > lo


def test_board_cards_carry_an_estimate_and_written_missions_update_it(client):
    card = client.get("/board").json()["board"][0]["candidate"]
    assert (card["est_min"], card["est_max"]) == timing.estimate_minutes(0, card["distance_km"])
    j = client.post(f"/quests/{card['quest_id']}/details").json()
    c = next(x["candidate"] for x in j["board"] if x["candidate"]["quest_id"] == card["quest_id"])
    assert c["est_min"] == timing.estimate_minutes(len(c["subquests"]), c["distance_km"])[0]


def test_accept_starts_the_timer_and_the_stamp_keeps_the_start(client):
    qid = client.get("/board").json()["board"][0]["candidate"]["quest_id"]
    j = client.post("/feedback", json={"quest_id": qid, "kind": "accept"}).json()
    started = j["trip"]["mission_started"][qid]
    assert datetime.fromisoformat(started)
    store = get_store()
    assert replay(store.initial(), store.events).trip.mission_started == {qid: started}
    j = client.post(f"/missions/{qid}/complete", json={}).json()
    assert qid not in j["trip"]["mission_started"]
    stamp = next(s for s in j["profile"]["stamps"] if s["quest_id"] == qid)
    assert stamp["started_at"] == started and stamp["completed_at"] >= started


def test_abandon_stops_the_timer(client):
    qid = client.get("/board").json()["board"][0]["candidate"]["quest_id"]
    client.post("/feedback", json={"quest_id": qid, "kind": "accept"})
    assert qid not in client.post(f"/missions/{qid}/abandon", json={}).json()["trip"]["mission_started"]


# ---- photo prompts
def test_fallback_prompts_follow_the_steps_wording():
    assert "smoke" in photo_prompts.fallback_prompt("Light a stick of incense")
    assert "bite" in photo_prompts.fallback_prompt("Try the pepper bun")
    assert "view from the top" in photo_prompts.fallback_prompt("Climb to the summit")
    assert photo_prompts.fallback_prompt("Zzz") == photo_prompts.DEFAULT
    steps = ["Eat a bun", "Climb the hill"]
    assert photo_prompts.prompts_for(steps, ["A", "B"]) == ["A", "B"]
    assert photo_prompts.prompts_for(steps, ["only one"]) == [photo_prompts.fallback_prompt(s) for s in steps]


def test_written_missions_get_one_prompt_per_step(client):
    qid = client.get("/board").json()["board"][0]["candidate"]["quest_id"]
    j = client.post(f"/quests/{qid}/details").json()
    c = next(x["candidate"] for x in j["board"] if x["candidate"]["quest_id"] == qid)
    assert len(c["photo_prompts"]) == len(c["subquests"]) > 0


def test_a_length_mismatch_falls_back_to_the_rules():
    store = get_store()
    TestClient(app).get("/board")
    qid = store.state.board[0].candidate.quest_id
    store.emit(QuestDetailsWrittenEvent(quest_id=qid, details=MissionDetails(
        lore="l", main_mission="m", subquests=["Eat a bun", "Climb the hill"], photo_prompts=["just one"])))
    assert store.state.candidates[qid].photo_prompts == [photo_prompts.fallback_prompt(s) for s in ["Eat a bun", "Climb the hill"]]


# ---- the landmark photo on the board
def test_landmark_cards_have_their_photo_before_the_mission_is_written(client):
    cards = [c["candidate"] for c in client.get("/board").json()["board"]]
    assert any(c["photo"] and not c["has_details"] for c in cards)


# ---- "I'm near…" search
def test_place_search_matches_landmarks_and_ignores_short_queries(client):
    assert client.get("/places/search", params={"q": "a"}).json() == []
    rows = client.get("/places/search", params={"q": "longshan"}).json()
    assert rows and rows[0]["name"] == "Longshan Temple" and rows[0]["lat"]
    assert len(client.get("/places/search", params={"q": "temple"}).json()) >= 2
    assert client.get("/places/search", params={"q": "zzzqqq"}).json() == []
