"""Phase 2 P3: the wildcard card (6 cards = 3 exploit + 2 probe + 1 wildcard) and its feedback rules (DECISIONS #74-#76)."""
from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

import learners
from app import wildcard as wc
from app.board import build_board
from app.main import app
from app.models import BoardShownEvent, Candidate, Card
from app.selection import select_exploit_probe, select_prompt_bubbles
from app.state import Store, get_store, replay
from learners.base import Feedback


class Spy:
    """A learner that records what it was given (and nudges theta so LEARNER_UPDATE events exist)."""

    name = "spy"
    seen: list[list[Candidate]] = []
    updates: list[Feedback] = []

    def score(self, cands, hist):
        Spy.seen.append(list(cands))
        return {}

    def select(self, cands, scores, hist):
        return select_exploit_probe(cands, None, None, hist.rng, hist.board_context())

    def update(self, fb, hist):
        Spy.updates.append(fb)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def spy(monkeypatch, client):
    Spy.seen, Spy.updates = [], []
    monkeypatch.setitem(learners.LEARNERS, "spy", Spy)
    client.post("/settings", json={"learner": "spy"})
    return Spy


def wild_card(client) -> dict:
    board = client.get("/board").json()["board"]
    assert board[-1]["role"] == "wildcard"
    return board[-1]


def bubbles(client) -> dict:
    return client.get("/state").json()["trip"]["bubbles"]


# ---- the board ---------------------------------------------------------------------------------------------------
def test_the_wildcard_is_added_after_select_and_learners_never_see_wildcards(client, spy):
    board = client.get("/board").json()["board"]
    assert [c["role"] for c in board] == ["exploit"] * 3 + ["probe"] * 2 + ["wildcard"]
    assert spy.seen and all(c.llm_role != "wildcard" for c in spy.seen[-1])
    w = board[-1]
    assert w["candidate"]["bubble_ids"] == [] and w["candidate"]["new_tag"] and w["p"] is None
    assert w["why"] == f"Something new: {w['candidate']['new_tag']}"


def test_probes_use_only_existing_bubbles_and_nothing_is_created_at_board_time(client):
    before = set(bubbles(client))
    board = client.get("/board").json()["board"]
    for c in board:
        if c["role"] == "probe":
            assert c["candidate"]["bubble_ids"][0] in before
    assert set(bubbles(client)) == before  # the wildcard's interest exists only once the traveller answers


def test_the_wildcard_tag_is_new_for_the_trip():
    from app.models import Bubble, Trip

    t = Trip(trip_id="t", city="taipei", dropped=["b_tea_houses"], bubbles={
        "b_night_markets": Bubble(id="b_night_markets", name="Night Markets", status="active", origin="user_explicit",
                                  aliases=["Evening Street Markets"]),
        "b_malls": Bubble(id="b_malls", name="Malls", status="avoided", origin="user_explicit"),
    })
    assert wc.tag_conflict("Night Markets", t) == "new_tag is not new"
    assert wc.tag_conflict("Malls", t) == "new_tag is not new"  # avoided counts
    assert wc.tag_conflict("Tea Houses", t) == "new_tag is not new"  # dropped counts
    assert wc.tag_conflict("Night Market", t).startswith("new_tag is a synonym")  # plural / rewording
    assert wc.tag_conflict("Evening Street Markets", t).startswith("new_tag is a synonym")  # an alias
    assert wc.tag_conflict("", t) == "wildcard needs a new_tag"
    assert wc.tag_conflict("Puppet Theatre", t) is None
    assert "Evening Street Markets" in wc.known_names(t) and "Tea Houses" in wc.known_names(t)


def test_the_wildcard_pick_is_reproducible_with_the_seed(tmp_path, mock_env):
    def run(name, seed):
        s = Store(tmp_path / name, seed=seed, city="taipei")
        build_board(s)
        build_board(s)
        return [c.candidate.new_tag for c in s.state.board if c.role == "wildcard"]
    assert run("a", 42) == run("b", 42)
    assert all(run("c", 7))  # every board has one


def test_target_themes_rotate_and_avoid_recent_wildcards():
    from app.models import Trip

    t = Trip(trip_id="t", city="taipei")
    a = wc.target_themes(t, [], 0)
    b = wc.target_themes(t, [], 1)
    assert len(a) == 2 and a != b  # consecutive boards aim elsewhere
    assert "wellness" not in wc.target_themes(t, ["Hot Springs"], 0)  # the last wildcard was wellness
    assert wc.wildcard_ideas(t, "taipei", np.random.default_rng(0)) == []  # the extension point is empty today


def test_board_without_a_surviving_wildcard_has_five_cards_and_a_note(client, monkeypatch):
    monkeypatch.setattr(wc, "pick", lambda survivors, rng: None)  # no wildcard survived the checks
    j = client.get("/board").json()
    assert len(j["board"]) == 5 and all(c["role"] != "wildcard" for c in j["board"])
    assert "no 'something new' card" in get_store().events[-1].wildcard_note


# ---- answering the wildcard ------------------------------------------------------------------------------------------
def test_accept_creates_a_suggested_bubble_and_the_learner_gets_its_id(client, spy):
    w = wild_card(client)
    tag = w["candidate"]["new_tag"]
    client.post("/feedback", json={"quest_id": w["candidate"]["quest_id"], "kind": "accept"})
    b = next(b for b in bubbles(client).values() if b["name"] == tag)
    assert (b["status"], b["origin"], b["theta"], b["probe_hold"]) == ("suggested", "wildcard_probe", 0.0, False)
    fb = get_store().events_of("FEEDBACK")[-1]
    assert fb.bubble_ids == [b["id"]] and fb.y == 1.0
    assert spy.updates[-1].bubble_ids == [b["id"]] and spy.updates[-1].y == 1.0
    ext = [e for e in get_store().events if e.type == "BUBBLE_EXTRACTED"][-1]
    assert ext.caused_by == fb.id and ext.source == "wildcard"


def test_not_interested_creates_a_held_bubble_with_y0_that_is_not_probed(client, spy):
    w = wild_card(client)
    tag = w["candidate"]["new_tag"]
    client.post("/feedback", json={"quest_id": w["candidate"]["quest_id"], "kind": "decline", "reason": "not_interested"})
    b = next(b for b in bubbles(client).values() if b["name"] == tag)
    assert (b["status"], b["origin"], b["probe_hold"]) == ("suggested", "wildcard_probe", True)
    assert spy.updates[-1].bubble_ids == [b["id"]] and spy.updates[-1].y == 0.0
    sent = client.get("/board", params={"refresh": "true"}).json()["meta"]["sent_bubble_ids"]
    assert b["id"] not in sent  # kept as evidence, never tested again as a probe for now
    new_wild = client.get("/board").json()["board"][-1]["candidate"]["new_tag"]
    assert new_wild != tag  # and never proposed again as a wildcard


def test_a_taste_dislike_in_free_text_counts_as_not_interested(client):
    w = wild_card(client)
    client.post("/feedback", json={"quest_id": w["candidate"]["quest_id"], "kind": "decline", "custom_text": "boring, not my thing"})
    assert any(b["name"] == w["candidate"]["new_tag"] and b["probe_hold"] for b in bubbles(client).values())


def test_a_situational_decline_creates_no_bubble(client, spy):
    before = set(bubbles(client))
    w = wild_card(client)
    client.post("/feedback", json={"quest_id": w["candidate"]["quest_id"], "kind": "decline", "reason": "too_far"})
    assert set(bubbles(client)) == set(before)
    fb = get_store().events_of("FEEDBACK")[-1]
    assert fb.bubble_ids == [] and fb.y is None and spy.updates[-1].y is None


def test_undo_removes_the_created_bubble_and_replay_matches(client):
    before = set(bubbles(client))
    w = wild_card(client)
    client.post("/feedback", json={"quest_id": w["candidate"]["quest_id"], "kind": "decline", "reason": "not_interested"})
    assert set(bubbles(client)) != before
    client.post("/undo")
    assert set(bubbles(client)) == before
    store = get_store()
    assert replay(store.initial(), store.events).model_dump() == store.state.model_dump()


def test_keep_clears_the_hold(client):
    w = wild_card(client)
    client.post("/feedback", json={"quest_id": w["candidate"]["quest_id"], "kind": "decline", "reason": "not_interested"})
    bid = next(b["id"] for b in bubbles(client).values() if b["probe_hold"])
    client.post(f"/bubbles/{bid}/keep")
    assert bubbles(client)[bid]["probe_hold"] is False and bubbles(client)[bid]["status"] == "active"


def test_a_tag_that_became_a_synonym_uses_the_existing_bubble(client):
    store = get_store()
    client.get("/board")
    cand = Candidate(quest_id="q_wild_syn", title="Lantern alley", place_query="Raohe Street Night Market", bubble_ids=[],
                     llm_role="wildcard", new_tag="Evening Street Markets", main_mission="m")
    store.emit(BoardShownEvent(cards=[Card(candidate=cand, role="wildcard", why="Something new: Evening Street Markets")],
                               candidates=[cand]))
    before = set(bubbles(client))
    client.post("/feedback", json={"quest_id": "q_wild_syn", "kind": "accept"})
    assert set(bubbles(client)) == before  # nothing new: it means Night Markets
    assert store.events_of("FEEDBACK")[-1].bubble_ids == ["b_night_markets"]


def test_abandoning_an_accepted_wildcard_reuses_its_bubble(client):
    w = wild_card(client)
    qid = w["candidate"]["quest_id"]
    client.post("/feedback", json={"quest_id": qid, "kind": "accept"})
    n = len(bubbles(client))
    client.post(f"/missions/{qid}/abandon", json={"reason": "not_interested"})
    assert len(bubbles(client)) == n
    fb = get_store().events_of("FEEDBACK")[-1]
    assert fb.kind == "abandon" and fb.y == 0.0 and len(fb.bubble_ids) == 1


def test_developer_mode_explains_the_new_interest(client):
    w = wild_card(client)
    client.post("/feedback", json={"quest_id": w["candidate"]["quest_id"], "kind": "decline", "reason": "not_interested"})
    labels = [e["label"] for e in client.get("/dev/telemetry").json()["events"]]
    assert any("from the “something new” card you declined" in l for l in labels)


def test_prompt_bubbles_never_hold_a_wildcard_bubble_as_probe(client):
    w = wild_card(client)
    client.post("/feedback", json={"quest_id": w["candidate"]["quest_id"], "kind": "decline", "reason": "not_interested"})
    trip = get_store().state.trip
    held = [b.id for b in trip.bubbles.values() if b.probe_hold]
    for counter in range(5):
        assert not set(held) & {b.id for b in select_prompt_bubbles(trip, counter).probes}
