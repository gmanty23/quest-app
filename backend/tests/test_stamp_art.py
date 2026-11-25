"""Trip stamps (DECISIONS #126, #131): a code-chosen style per trip, a Full AI picture per stamp, events, replay."""
from __future__ import annotations

import base64
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import config, stamp_art
from app.llm import LLMBudgetError, LLMService, image_from_reply, load_template, render
from app.main import app
from app.state import get_store, replay

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
def client():
    c = TestClient(app)
    assert c.get("/state").json()["profile"]["ai_stamps"] is True  # the switch (#128) is on by default (#131)
    return c


def complete_one(client) -> str:
    view = client.get("/board").json()
    qid = next(c["candidate"]["quest_id"] for c in view["board"] if c["candidate"]["quest_id"] not in view["board_accepted"])
    assert client.post("/feedback", json={"quest_id": qid, "kind": "accept"}).status_code == 200
    r = client.post(f"/missions/{qid}/complete", json={"stars": 5, "note": "my secret diary line"})
    assert r.status_code == 200
    return qid


def stamp_of(qid: str):
    return next(s for s in get_store().state.profile.stamps if s.quest_id == qid)


# ---- the trip style (pure)
def test_trip_style_is_deterministic_and_trips_differ():
    a, b = stamp_art.trip_style("trip_a", "taipei"), stamp_art.trip_style("trip_a", "taipei")
    assert a == b
    styles = {stamp_art.trip_style(f"trip_{i}", "taipei").model_dump_json(exclude={"trip_id"}) for i in range(12)}
    assert len(styles) > 6  # 12 trips: varied looks
    assert a.shape in stamp_art.SHAPES and a.border in stamp_art.BORDERS and a.art_style in stamp_art.ART_STYLES


def test_enabled_modes():
    assert stamp_art.ART_MODES == ("full",)  # Seal + AI (hybrid) removed in #131
    assert stamp_art.enabled_modes("full") == ["full"] == stamp_art.enabled_modes()  # the default
    assert stamp_art.enabled_modes("hybrid") == [] and stamp_art.enabled_modes("both") == []
    assert stamp_art.enabled_modes("off") == []


def test_placeholder_png_is_a_png_and_differs_per_mission():
    st = stamp_art.trip_style("trip_a", "taipei")
    one, two = stamp_art.placeholder_png(st, "full", "q1|A"), stamp_art.placeholder_png(st, "full", "q2|Bb")
    assert one.startswith(b"\x89PNG") and one == stamp_art.placeholder_png(st, "full", "q1|A")
    assert two.startswith(b"\x89PNG") and two != one


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_prompts_render_with_the_stamp_variables(version):
    st = stamp_art.trip_style("trip_a", "taipei", "Taipei")
    store = get_store()
    from app.models import Stamp
    s = Stamp(quest_id="q", title="Steam buns at dawn", city="taipei", osm_name="Yongkang Street", badge_motto="Warm hands")
    out = render(load_template("stamp_art_full", version), stamp_art.prompt_variables(store.state, s, st))
    assert "Yongkang Street" in out and st.art_style in out and "{" not in out
    if version == "v2":  # the current one (#131): the theme is never written
        assert "never write it" in out


# ---- Complete draws the Full AI picture (mock), file + event, never the note
def test_complete_draws_the_full_ai_stamp_in_mock_mode(client):
    qid = complete_one(client)
    s = stamp_of(qid)
    assert s.trip_id == get_store().state.trip.trip_id
    assert set(s.art) == {"full"}
    for name in s.art.values():
        r = client.get(f"/photos/{s.trip_id}/{name}")
        assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
    view = client.get("/state").json()
    assert view["stamp_art_modes"] == ["full"]
    assert view["stamp_styles"][qid]["trip_id"] == s.trip_id
    usage = [json.loads(x) for x in open(config.get_settings().usage_path)]
    assert {u["call_type"] for u in usage if u["call_type"].startswith("stamp_art")} == {"stamp_art_full"}
    assert {u["prompt_version"] for u in usage if u["call_type"] == "stamp_art_full"} == {"v2"}
    events = [e for e in get_store().events if e.type == "STAMP_ART_ADDED"]
    assert len(events) == 1 and all("secret diary" not in e.model_dump_json() for e in events)


def test_two_stamps_of_one_trip_share_the_style(client):
    q1 = complete_one(client)
    q2 = complete_one(client)
    styles = client.get("/state").json()["stamp_styles"]
    assert styles[q1] == styles[q2]


def test_stamp_art_off_draws_nothing(client, monkeypatch):
    monkeypatch.setenv("STAMP_ART", "off")
    config.get_settings.cache_clear()
    qid = complete_one(client)
    assert stamp_of(qid).art == {}
    assert client.get("/state").json()["stamp_art_modes"] == []


def test_replay_rebuilds_the_art_without_drawing(client):
    qid = complete_one(client)
    store = get_store()
    again = replay(store.initial(), store.events)
    s = next(x for x in again.profile.stamps if x.quest_id == qid)
    assert s.art == stamp_of(qid).art


def test_redraw_route_replaces_one_variant(client):
    qid = complete_one(client)
    store = get_store()
    st = stamp_of(qid)
    old_full = st.art["full"]
    n = sum(e.type == "STAMP_ART_ADDED" for e in store.events)
    r = client.post(f"/stamps/{qid}/art/full")
    assert r.status_code == 200
    assert sum(e.type == "STAMP_ART_ADDED" for e in store.events) == n + 1
    assert stamp_of(qid).art["full"] == old_full  # mock pictures are deterministic: same bytes, same file name
    assert client.post(f"/stamps/{qid}/art/watercolour").status_code == 422
    assert client.post(f"/stamps/{qid}/art/hybrid").status_code == 422  # retired (#131)
    assert client.post("/stamps/nope/art/full").status_code == 404


def test_old_stamps_without_trip_id_get_a_style(client):
    qid = complete_one(client)
    store = get_store()
    with store.lock:
        stamp_of(qid).trip_id = ""
    assert stamp_art.stamp_trip_id(store.state, stamp_of(qid)) == store.state.trip.trip_id


def test_drawing_adds_no_feedback_or_learner_event(client):
    complete_one(client)
    events = get_store().events
    i = max(i for i, e in enumerate(events) if e.type == "MISSION_COMPLETED")
    after = [e.type for e in events[i + 1:]]
    assert after.count("STAMP_ART_ADDED") == 1
    assert all(t not in ("FEEDBACK", "LEARNER_UPDATE") for t in after if t != "BOARD_SHOWN")


# ---- the real path with a fake client (no network)
def _reply(images, cost=0.039):
    msg = SimpleNamespace(content="", images=images)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                           usage=SimpleNamespace(prompt_tokens=200, completion_tokens=1300, cost=cost))


class FakeImageClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def data_url(b: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(b).decode()


@pytest.fixture
def real(monkeypatch, mock_env):
    monkeypatch.setenv("LLM_MOCK", "0")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-SECRET123")
    config.get_settings.cache_clear()
    yield mock_env
    config.get_settings.cache_clear()


def test_image_from_reply_reads_dicts_and_objects():
    msg = SimpleNamespace(images=[{"type": "image_url", "image_url": {"url": data_url(PNG)}}])
    assert image_from_reply(msg) == (PNG, "png")
    obj = SimpleNamespace(images=[SimpleNamespace(image_url=SimpleNamespace(url=data_url(PNG)))])
    assert image_from_reply(obj) == (PNG, "png")
    assert image_from_reply(SimpleNamespace(images=[{"image_url": {"url": "data:image/png;base64,aGVsbG8="}}])) is None
    assert image_from_reply(SimpleNamespace(images=None)) is None


def test_real_image_call_retries_once_then_succeeds_and_logs(real):
    fake = FakeImageClient([_reply([]), _reply([{"image_url": {"url": data_url(PNG)}}])])
    svc = LLMService(client=fake)
    st = stamp_art.trip_style("t", "taipei")
    from app.models import Stamp
    vars_ = stamp_art.prompt_variables(get_store().state, Stamp(quest_id="q", title="T", city="taipei"), st)
    res = svc.image("stamp_art_full", vars_)
    assert res is not None and res.data == PNG and res.attempts == 2 and res.cost_usd == pytest.approx(0.039)
    assert fake.calls[0]["model"] == "google/gemini-3.1-flash-lite-image"
    assert fake.calls[0]["extra_body"]["modalities"] == ["image", "text"]
    assert "response_format" not in fake.calls[0]
    rows = [json.loads(x) for x in open(config.get_settings().usage_path)]
    assert [r["ok"] for r in rows] == [False, True] and rows[0]["error"] == "no image in the reply"


def test_real_image_call_gives_up_after_the_retry(real):
    fake = FakeImageClient([RuntimeError("boom"), _reply([])])
    st = stamp_art.trip_style("t", "taipei")
    from app.models import Stamp
    vars_ = stamp_art.prompt_variables(get_store().state, Stamp(quest_id="q", title="T", city="taipei"), st)
    assert LLMService(client=fake).image("stamp_art_full", vars_) is None
    assert len(fake.calls) == 2


def test_real_image_call_respects_the_budget(real, monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "0.01")
    config.get_settings.cache_clear()
    with open(config.get_settings().usage_path, "a") as f:
        f.write(json.dumps({"cost_usd": 0.02}) + "\n")
    fake = FakeImageClient([])
    with pytest.raises(LLMBudgetError):
        LLMService(client=fake).image("stamp_art_full", {k: "x" for k in
                                                         ("city", "place", "neighborhood", "title", "interest", "motto",
                                                          "art_style", "inks", "shape", "border")})
    assert fake.calls == []


def test_a_budget_stop_in_the_background_keeps_the_code_stamp(client, monkeypatch):
    def refuse(self, *a, **k):
        raise LLMBudgetError("spent")
    monkeypatch.setattr(LLMService, "image", refuse)
    qid = complete_one(client)
    assert stamp_of(qid).art == {}
    assert client.post(f"/stamps/{qid}/art/full").status_code == 402


# ---- the Developer Mode switch (#128): on by default (#131); off = nothing drawn, no redraw; replay restores it
def test_ai_stamps_switch_off_draws_nothing_and_refuses_redraw():
    c = TestClient(app)
    assert c.post("/settings", json={"ai_stamps": False}).json()["profile"]["ai_stamps"] is False
    qid = complete_one(c)
    assert stamp_of(qid).art == {}
    assert c.get("/state").json()["stamp_art_modes"] == []
    assert c.post(f"/stamps/{qid}/art/full").status_code == 409
    usage_path = config.get_settings().usage_path
    calls = [json.loads(x)["call_type"] for x in open(usage_path)] if usage_path.exists() else []
    assert not any(t.startswith("stamp_art") for t in calls)


def test_ai_stamps_switch_is_replayed_and_explained():
    c = TestClient(app)
    c.post("/settings", json={"ai_stamps": True})  # already on (the default): no event
    store = get_store()
    assert not [e for e in store.events if e.type == "SETTING_CHANGE" and e.setting == "ai_stamps"]
    c.post("/settings", json={"ai_stamps": False})
    c.post("/settings", json={"ai_stamps": False})  # no change: no second event
    assert len([e for e in store.events if e.type == "SETTING_CHANGE" and e.setting == "ai_stamps"]) == 1
    assert replay(store.initial(), store.events).profile.ai_stamps is False
    c.post("/settings", json={"ai_stamps": True})
    assert replay(store.initial(), store.events).profile.ai_stamps is True
    from app.explain import Names, event_label
    labels = [event_label(e, Names(store.state, store.events)) for e in store.events if e.type == "SETTING_CHANGE"]
    assert labels[-2:] == ["AI stamp pictures turned off", "AI stamp pictures turned on"]


def test_an_old_hybrid_picture_event_still_replays():
    """Logs written before #131 hold Seal + AI pictures: they replay (append-only log) and the UI ignores them."""
    from app.models import StampArtAddedEvent
    c = TestClient(app)
    qid = complete_one(c)
    store = get_store()
    with store.lock:
        store.emit(StampArtAddedEvent(trip_id=store.state.trip.trip_id, quest_id=qid, mode="hybrid", file="old.png"))
    again = replay(store.initial(), store.events)
    assert next(x for x in again.profile.stamps if x.quest_id == qid).art["hybrid"] == "old.png"
    assert c.get("/state").json()["stamp_art_modes"] == ["full"]


def test_the_cards_use_llm_card_model_and_fall_back_to_llm_model(monkeypatch):
    """#131: quest_batch / quest_retry on LLM_CARD_MODEL, quest_details on LLM_MISSION_MODEL, the rest on LLM_MODEL."""
    from app.llm import CALLS
    assert CALLS["quest_batch"].model_setting == CALLS["quest_retry"].model_setting == "llm_card_model"
    assert CALLS["quest_details"].model_setting == "llm_mission_model"
    assert all(CALLS[k].model_setting is None for k in ("fewshot_rank", "cot_rank", "bubble_relate", "decline_reason"))
    monkeypatch.delenv("LLM_CARD_MODEL")
    monkeypatch.delenv("LLM_MISSION_MODEL")
    monkeypatch.delenv("LLM_MODEL")
    monkeypatch.delenv("LLM_MOCK")
    monkeypatch.delenv("GEO_MOCK")
    s = config.Settings(_env_file=None)
    assert (s.llm_card_model, s.llm_mission_model, s.llm_model) == (
        "openai/gpt-5.6-terra", "openai/gpt-5.6-terra", "google/gemini-3.8-flash")
    assert s.llm_mock is False and s.geo_mock is False and s.stamp_art == "full"  # real by default (#131)
