"""'Speak local' conversation quests with phrase cards (DECISIONS #123, count by battery #125) and the trophies (#124)."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import trophies
from app.details import clean_step_phrases
from app.main import app
from app.models import Candidate, Stamp, SubquestProof, Trip
from app.state import get_store
from app.verifier import cap_talk, hard_filters, talk_allowed


@pytest.fixture
def client():
    return TestClient(app)


# ---- conversation quests
def cand(**kw) -> Candidate:
    return Candidate(quest_id="q", title="t", place_query="p", bubble_ids=["b"], llm_role="exploit", **kw)


def test_a_talk_quest_is_dropped_at_social_battery_1():
    ok, audit = hard_filters([cand(talk=True, social_level=1), cand(social_level=1)], Trip(trip_id="x", city="taipei", social_battery=1))
    assert [c.talk for c in ok] == [False]
    assert audit[0]["reason"] == "Speak local quest at social battery 1"
    ok, _ = hard_filters([cand(talk=True, social_level=2)], Trip(trip_id="x", city="taipei", social_battery=2))
    assert len(ok) == 1


def test_the_number_of_talk_quests_follows_the_social_battery():
    assert [talk_allowed(b) for b in (1, 2, 3)] == [0, 1, 2]
    for battery, kept in ((1, 0), (2, 1), (3, 2)):
        cs = [cand(talk=True), cand(), cand(talk=True), cand(talk=True)]
        off = cap_talk(cs, battery)
        assert [c.talk for c in cs] == [i < kept for i in (0, 9, 1, 2)]  # the first N stay talk quests, in order
        assert off == 3 - kept and len(cs) == 4  # extras become ordinary quests: no card is lost


@pytest.mark.parametrize("battery,most", [(2, 1), (3, 2)])
def test_a_board_never_has_more_talk_quests_than_the_battery_allows(client, battery, most):
    client.post("/settings", json={"battery": battery})
    j = client.get("/board", params={"refresh": True}).json()
    n = sum(1 for c in j["board"] if c["candidate"]["talk"])
    assert n <= most


def test_step_phrases_are_checked_in_code():
    raw = [
        {"step": 0, "local": "你好", "romanised": "nǐ hǎo", "en": "hello", "hear_local": "你好", "hear_romanised": "nǐ hǎo", "hear_en": "hi"},
        {"step": 0, "local": "a", "romanised": "b", "en": "c", "hear_local": "x", "hear_romanised": None, "hear_en": None},
        {"step": 0, "local": "third", "romanised": "on", "en": "step 0"},  # a 3rd phrase on one step: dropped
        {"step": 5, "local": "a", "romanised": "b", "en": "c"},  # no such step
        {"step": 1, "local": "a", "romanised": "", "en": "c"},  # incomplete
    ]
    out = clean_step_phrases(raw, 2, "zh-Hant")
    assert [(p.step, p.local) for p in out] == [(0, "你好"), (0, "a")]
    assert out[0].hear_en == "hi" and out[1].hear_local is None and out[0].lang == "zh-Hant"


def test_the_board_has_a_speak_local_quest_and_its_mission_has_phrase_cards(client):
    board = client.get("/board").json()["board"]
    talk = [c["candidate"] for c in board if c["candidate"]["talk"]]
    assert talk and all(c["social_level"] >= 2 for c in talk)
    qid = talk[0]["quest_id"]
    j = client.post(f"/quests/{qid}/details").json()
    c = next(x["candidate"] for x in j["board"] if x["candidate"]["quest_id"] == qid)
    assert c["step_phrases"] and all(0 <= p["step"] < len(c["subquests"]) for p in c["step_phrases"])
    assert c["step_phrases"][0]["local"] and c["step_phrases"][0]["romanised"] and c["step_phrases"][0]["lang"]
    client.post("/feedback", json={"quest_id": qid, "kind": "accept"})
    j = client.post(f"/missions/{qid}/complete", json={"stars": 5}).json()
    assert next(s for s in j["profile"]["stamps"] if s["quest_id"] == qid)["talk"] is True
    t = {x["id"]: x for x in j["trophies"]}
    assert t["talk"]["value"] == 1 and t["talk"]["level"] == 1 and t["missions"]["level"] == 1
    assert t["stars"]["value"] == 1 and t["speed"]["value"] == 1  # accepted and done within seconds


def test_no_speak_local_quests_on_a_quiet_day(client):
    client.post("/settings", json={"battery": 1})
    assert not [c for c in client.get("/board", params={"refresh": True}).json()["board"] if c["candidate"]["talk"]]


# ---- trophies
T0 = datetime(2026, 11, 20, 1, 0, tzinfo=timezone.utc)  # 09:00 in Taipei


def stamp(i: int, at: datetime, minutes: int = 60, **kw) -> Stamp:
    return Stamp(quest_id=f"q{i}", title=f"Q{i}", city="taipei", completed_at=at.isoformat(),
                 started_at=(at - timedelta(minutes=minutes)).isoformat(), **kw)


def test_tiers_values_and_the_time_each_tier_was_earned():
    stamps = [stamp(i, T0 + timedelta(hours=i), minutes=20 if i < 2 else 45, neighborhood=f"Hood {i % 4}",
                    primary_bubble_id=f"b{i % 3}", stars=5 if i == 3 else 4) for i in range(6)]
    proofs = [SubquestProof(quest_id="q0", step=k, step_text="s", back="b.jpg", taken_at=(T0 + timedelta(minutes=k)).isoformat())
              for k in range(5)]
    t = {x.id: x for x in trophies.compute(stamps, proofs, lambda b: {"b0": "food", "b1": "culture", "b2": "food"}.get(b or "", ""))}
    assert (t["missions"].value, t["missions"].level, t["missions"].next_target) == (6, 2, 15)
    assert t["missions"].earned_at[0] == stamps[0].completed_at and t["missions"].earned_at[1] == stamps[4].completed_at
    assert t["missions"].earned_at[2] is None
    assert (t["speed"].value, t["speed"].level) == (2, 1)  # under 30 minutes: q0, q1
    assert (t["photos"].value, t["photos"].level) == (5, 1) and t["photos"].earned_at[0] == proofs[4].taken_at
    assert (t["explorer"].value, t["explorer"].level) == (4, 1)
    assert (t["variety"].value, t["variety"].level) == (2, 0)
    assert (t["stars"].value, t["stars"].level) == (1, 1)
    assert t["streak"].value == 1 and t["talk"].level == 0


def test_the_streak_counts_days_in_the_city_time_zone():
    # 23:30 UTC on the 20th is already the 21st in Taipei (UTC+8): two local days in a row
    a = stamp(1, datetime(2026, 11, 20, 2, 0, tzinfo=timezone.utc))
    b = stamp(2, datetime(2026, 11, 20, 23, 30, tzinfo=timezone.utc))
    t = {x.id: x for x in trophies.compute([a, b], [], lambda _: "")}
    assert (t["streak"].value, t["streak"].level) == (2, 1)
    assert trophies.longest_run(set()) == 0


def test_state_view_has_every_trophy_locked_at_first(client):
    j = client.get("/state").json()
    assert [x["id"] for x in j["trophies"]] == [d[0] for d in trophies.DEFS]
    assert all(x["level"] == 0 and x["value"] == 0 for x in j["trophies"])
    assert get_store().state.profile.stamps == []
