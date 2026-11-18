"""The README's manual walkthrough, run through the API in mock mode (the UI itself needs a browser)."""
from fastapi.testclient import TestClient

from app.main import app
from app.state import get_store, replay


def test_full_walkthrough():
    c = TestClient(app)

    # 1. fresh state, Taipei, seed bubbles, no board yet
    st = c.get("/state").json()
    assert st["trip"]["city"] == "taipei" and st["profile"]["display_name"] == "Alice M." and st["board"] == []
    assert st["llm_mock"] and st["geo_mock"]

    # 2. tell the guide where we are, then get the first board
    c.post("/settings", json={"anchor": {"lat": 25.0339, "lng": 121.5645, "label": "Taipei 101"}})
    board = c.get("/board").json()["board"]
    assert len(board) == 6 and [x["role"] for x in board] == ["exploit"] * 3 + ["probe"] * 2 + ["wildcard"]
    assert all(x["candidate"]["distance_km"] is not None and x["p"] is None for x in board)
    ids = [x["candidate"]["quest_id"] for x in board]

    # 3. decline "too far": a constraint appears; Undo removes it and brings the card back
    st = c.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "too_far"}).json()
    assert [x["text"] for x in st["trip"]["session_constraints"]] == ["Too far"] and len(st["board"]) == 5
    st = c.post("/undo").json()
    assert st["trip"]["session_constraints"] == [] and len(st["board"]) == 6

    # 4. accept one: it becomes an active mission (and stays one after Undo)
    st = c.post("/feedback", json={"quest_id": ids[1], "kind": "accept"}).json()
    assert [m["quest_id"] for m in st["active_missions"]] == [ids[1]]
    assert c.post("/undo").json()["trip"]["active_missions"] == [ids[1]]

    # 5. ask the guide, mark a note helpful
    st = c.post("/field-notes/ask", json={"quest_id": ids[1], "question": "Where should I look first?"}).json()
    assert st["extra_notes"][ids[1]][0]["type"] == "HINT"
    st = c.post("/field-notes/helpful", json={"category": "HINT", "quest_id": ids[1]}).json()
    assert st["profile"]["helpful_counts"]["HINT"] == 1

    # 6. complete with a rating and a note: stamp, suggested bubbles, pinned in the showcase
    st = c.post(f"/missions/{ids[1]}/complete", json={"stars": 5, "note": "hot springs, night views", "save_pref": True, "pin": True}).json()
    assert st["trip"]["active_missions"] == [] and st["profile"]["stamps"][0]["pinned"]
    assert {"Hot Springs", "Night Views"} <= {b["name"] for b in st["trip"]["bubbles"].values() if b["status"] == "suggested"}

    # 7. keep a suggested bubble, restore the avoided one, drop one (and bring it back with Undo)
    st = c.post("/bubbles/b_hot_springs/keep").json()
    assert st["trip"]["bubbles"]["b_hot_springs"]["status"] == "active" and st["trip"]["bubbles"]["b_hot_springs"]["theta"] == 0.4
    assert c.post("/bubbles/b_avoid_tourist_traps/restore").json()["trip"]["bubbles"]["b_avoid_tourist_traps"]["status"] == "active"
    st = c.post("/bubbles/b_museum_days/drop").json()
    assert "b_museum_days" not in st["trip"]["bubbles"] and st["trip"]["dropped"] == ["b_museum_days"]
    assert "b_museum_days" in c.post("/undo").json()["trip"]["bubbles"]
    c.post("/bubbles/b_museum_days/drop")  # dropped for good in this trip

    # 7b. a synonym is merged into the original (its name stays, the other name is remembered); related ideas get a "because"
    j = c.post("/dna/text", json={"text": "evening street markets"}).json()
    assert "Night Markets" in j["merged"] and j["added"] == []
    assert j["state"]["trip"]["bubbles"]["b_night_markets"]["aliases"] == ["Evening Street Markets"]
    themes = {t["id"] for t in j["state"]["themes"]}
    assert all(b["theme"] in themes for b in j["state"]["trip"]["bubbles"].values())

    # 8. type new interests; the archetype only changes on its own request
    st = c.post("/dna/text", json={"text": "board games"}).json()["state"]
    assert st["trip"]["archetype"] is None
    assert c.post("/archetype").json()["trip"]["archetype"]["title"]

    # 9. a new trip starts blank (no board, a hint); a second one loads trip 1's interests; trip 1 keeps its own DNA
    st = c.post("/trips", json={"name": "Florence trip", "city": "florence"}).json()
    assert st["trip"]["city"] == "florence" and st["trip"]["bubbles"] == {} and st["board"] == [] and st["board_hint"]
    assert st["profile"]["stamps"][0]["city"] == "taipei"  # stamps belong to the person
    st = c.post("/trips", json={"name": "Florence again", "city": "florence", "copy_from_trip_id": "trip_1"}).json()
    assert "b_night_markets" in st["trip"]["bubbles"] and "b_museum_days" not in st["trip"]["bubbles"]
    c.post("/bubbles/b_night_markets/drop")  # does not apply in Florence: gone there, not disliked
    back = c.post("/trips", json={"trip_id": "trip_1"}).json()
    assert back["trip"]["city"] == "taipei" and "b_night_markets" in back["trip"]["bubbles"]  # the memory is intact
    assert back["trip"]["archetype"]["title"] and st["trip"]["archetype"] is None  # the finished trip kept its saved summary

    # 10. Developer Mode sees everything; the log replays to exactly the live state
    t = c.get("/dev/telemetry").json()
    types = {e["type"] for e in t["events"]}
    assert {"BOARD_SHOWN", "FEEDBACK", "MISSION_COMPLETED", "UNDO", "ARCHETYPE_UPDATED"} <= types
    store = get_store()
    assert replay(store.initial(), store.events).model_dump() == store.state.model_dump()
    assert t["llm_spend"]["n_calls"] >= 4

    # 11. nothing learned: no LEARNER_UPDATE events, theta of typed bubbles untouched
    assert not [e for e in store.events if e.type == "LEARNER_UPDATE"]
    assert store.state.trip.bubbles["b_night_markets"].theta == 0.8
