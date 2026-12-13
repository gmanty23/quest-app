import json
import math

import pytest

from app.llm import CALLS
from fastapi.testclient import TestClient

from app.main import app
from app.routes_dev import sigma
from app.state import get_store


@pytest.fixture
def client():
    return TestClient(app)


def tele(client, **p):
    r = client.get("/dev/telemetry", params=p)
    assert r.status_code == 200, r.text
    return r.json()


def test_telemetry_shape_on_a_fresh_state(client):
    j = tele(client)
    assert j["learner"] == "passthrough" and j["learners"] == ["al_entropy", "al_none", "al_random", "al_thompson", "bandit", "bandit_pairs", "chain_of_thoughts", "fewshot", "fusion", "llm_direct", "llm_direct_flash", "passthrough", "random", "static"] and j["adaptability"] == "balanced"
    assert j["llm_mock"] and j["geo_mock"] and j["model"] == "mock"
    assert j["last_board"] == {} and j["audit"] == [] and j["events"] == [] and j["n_events"] == 0
    assert j["llm_spend"]["n_calls"] == 0 and j["llm_spend"]["total_cost_usd"] == 0
    assert {p["call"] for p in j["prompts"]} == {"quest_batch", "bubble_extract", "decline_reason", "field_note_answer", "archetype", "bubble_suggest", "bubble_relate", "quest_retry", "quest_details", "research_queries", "web_research", "events_today", "fewshot_rank", "cot_rank", "direct_rank", "method_actor", "direct_quests", "harness_judge", "harness_grounding"}
    assert all(p["status"] == "draft" and p["version"] == CALLS[p["call"]].version for p in j["prompts"])


def test_bubble_table_math(client):
    rows = {b["id"]: b for b in tele(client)["bubbles"]}
    nm = rows["b_night_markets"]
    assert (nm["theta"], nm["v"], nm["d"], nm["status"], nm["origin"]) == (0.8, 1.0, 0, "active", "user_explicit")
    assert nm["sigma_theta"] == pytest.approx(0.69, abs=1e-3)  # σ(0.8) from SKELETON_SPEC §6
    assert nm["inv_sqrt_v"] == 1.0 and not nm["sent"]
    assert rows["b_avoid_tourist_traps"]["status"] == "avoided" and rows["b_avoid_tourist_traps"]["theta"] == -1.0
    for x, want in [(0.0, 0.5), (0.6, 0.6457), (1.0, 0.7311), (1.1, 0.7503)]:
        assert sigma(x) == pytest.approx(want, abs=1e-3)
    assert math.isclose(sigma(-5) + sigma(5), 1.0)


def test_telemetry_after_a_board(client):
    board = client.get("/board").json()
    j = tele(client)
    sent = [b["id"] for b in j["bubbles"] if b["sent"]]
    assert sorted(sent) == sorted(board["meta"]["sent_bubble_ids"]) and len(sent) == 5  # "which 5 were sent"
    assert j["last_board"]["board_id"] == 1 and j["last_board"]["learner"] == "passthrough"
    kept = [a for a in j["audit"] if a["status"] == "kept"]
    assert len(kept) >= 5 and {"place_query", "osm_name", "distance_km", "source", "reason"} <= set(kept[0])
    assert any(e["type"] == "BOARD_SHOWN" and "6 cards" in e["summary"] for e in j["events"])
    spend = j["llm_spend"]
    assert spend["n_calls"] >= 1 and "quest_batch" in spend["by_call"] and "quest_batch.v10" in spend["prompt_versions"]


def test_event_stream_marks_undone_events_and_shows_deltas(client):
    qid = client.get("/board").json()["board"][0]["candidate"]["quest_id"]
    client.post("/feedback", json={"quest_id": qid, "kind": "decline", "reason": "too_far"})
    from app.models import BubbleDelta, LearnerUpdateEvent
    store = get_store()
    fb = [e for e in store.events if e.type == "FEEDBACK"][0]
    store.emit(LearnerUpdateEvent(learner="demo", deltas=[BubbleDelta(bubble_id="b_night_markets", dtheta=0.175, dv=1)]), caused_by=fb.id)
    ev = tele(client)["events"]
    lu = next(e for e in ev if e["type"] == "LEARNER_UPDATE")
    assert lu["deltas"][0]["dtheta"] == 0.175 and "Δθ=+0.175" in lu["summary"] and lu["caused_by"] == fb.id
    assert not any(e["undone"] for e in ev)
    client.post("/undo")
    ev = {e["type"]: e for e in tele(client)["events"] if e["type"] in ("FEEDBACK", "CONSTRAINT_ADDED", "LEARNER_UPDATE", "UNDO")}
    assert ev["FEEDBACK"]["undone"] and ev["CONSTRAINT_ADDED"]["undone"] and ev["LEARNER_UPDATE"]["undone"] and not ev["UNDO"]["undone"]
    assert "undid" in ev["UNDO"]["summary"]


def test_event_limit_and_order(client):
    for _ in range(5):
        client.post("/field-notes/helpful", json={"category": "LORE"})
    ev = tele(client, limit=3)["events"]
    assert len(ev) == 3 and ev[0]["id"] > ev[1]["id"]  # newest first


def test_learner_switch_and_adaptability(client):
    j = client.post("/settings", json={"learner": "passthrough", "adaptability": "flexible"}).json()
    assert j["trip"]["learner"] == "passthrough"
    t = tele(client)
    assert t["adaptability"] == "flexible"
    assert any(e["type"] == "SETTING_CHANGE" and "adaptability = flexible" in e["summary"] for e in t["events"])
    assert client.post("/settings", json={"learner": "not_a_learner"}).status_code == 422  # unknown learners are refused
    assert client.post("/settings", json={"adaptability": "wild"}).status_code == 422


def test_reset_archives_and_restores_the_seed(client, mock_env):
    client.get("/board")
    client.post("/bubbles/b_night_markets/drop")
    j = client.post("/dev/reset").json()
    assert j["board"] == [] and j["event_count"] == 0 and "b_night_markets" in j["trip"]["bubbles"]  # the seed is back
    archived = list((mock_env / "archive").glob("events-*.jsonl"))
    assert len(archived) == 1 and len(archived[0].read_text().splitlines()) >= 2
    assert tele(client)["n_events"] == 0
    assert client.get("/board").json()["generated"] is True  # a fresh board is generated after the reset


def test_telemetry_is_json_serialisable_with_a_learner_state(client):
    json.dumps(tele(client))
