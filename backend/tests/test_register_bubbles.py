import json

import pytest
from fastapi.testclient import TestClient

from app import config
from app.board import to_candidates
from app.bubbles import Proposal, add_suggested, judge, register_bubbles
from app.llm import LLMService
from app.llm_schemas import QuestBatch, RawFieldNote, RawQuest
from app.main import app
from app.state import Store, get_store, replay
from tests.helpers import FakeClient


def make(tmp_path, name="s"):
    return Store(tmp_path / name, seed=42, city="taipei")


def usage_lines(data):
    p = data / "llm_usage.jsonl"
    return len(p.read_text().splitlines()) if p.exists() else 0


def names(store, status=None):
    return [b.name for b in store.state.trip.bubbles.values() if status is None or b.status == status]


# ---- SAME: a synonym is merged into the original, which keeps its name
def test_typed_synonym_re_types_the_original_and_remembers_the_alias(tmp_path):
    s = make(tmp_path)
    s.state.trip.bubbles["b_night_markets"].theta = 0.2  # as if it had drifted down
    r = register_bubbles(s, [Proposal("Evening Street Markets", typed=True)], "trip_dna")
    assert r.created == [] and r.merged == [("Evening Street Markets", "Night Markets")]
    b = s.state.trip.bubbles["b_night_markets"]
    assert b.name == "Night Markets" and b.aliases == ["Evening Street Markets"]  # the initial one is kept
    assert b.theta == config.RETYPED_FLOOR  # typing it again is an explicit statement
    assert "b_evening_street_markets" not in s.state.trip.bubbles


def test_typed_synonym_of_an_avoided_bubble_restores_it(tmp_path):
    s = make(tmp_path)
    register_bubbles(s, [Proposal("Tourist Trap", typed=True)], "trip_dna")  # "Avoid Tourist Traps" is avoided in the seed
    b = s.state.trip.bubbles["b_avoid_tourist_traps"]
    assert (b.status, b.theta, b.d) == ("active", config.RETYPED_FLOOR, 0)  # DECISIONS #9, now also for synonyms


def test_ai_synonym_is_skipped_and_changes_nothing_but_the_alias(tmp_path):
    s = make(tmp_path)
    s.state.trip.bubbles["b_night_markets"].theta = 0.5
    r = register_bubbles(s, [Proposal("Evening Street Markets")], "bubble_suggest")
    assert r.created == [] and r.skipped == ["Evening Street Markets"]
    b = s.state.trip.bubbles["b_night_markets"]
    assert b.theta == 0.5 and b.status == "active" and b.aliases == ["Evening Street Markets"]


def test_an_alias_is_recognised_next_time_without_asking_the_llm(tmp_path, mock_env):
    s = make(tmp_path)
    register_bubbles(s, [Proposal("Evening Street Markets")], "bubble_suggest")
    before = usage_lines(mock_env)
    assert before == 1  # the first time it was judged (one call)
    r = register_bubbles(s, [Proposal("Evening Street Markets")], "bubble_suggest")
    assert r.skipped == ["Evening Street Markets"] and usage_lines(mock_env) == before  # ...and now it is known


# ---- RELATED: a linked suggestion
def test_related_ai_bubble_is_a_linked_suggestion_with_a_reason_and_a_theme(tmp_path):
    s = make(tmp_path)
    r = register_bubbles(s, [Proposal("Night Clubs")], "bubble_suggest")
    b = r.created[0]
    assert (b.status, b.theta, b.origin, b.theme) == ("suggested", 0.0, "ai_inferred", "nightlife")
    assert b.related_to == ["b_night_markets"] and b.because == "Because you like Night Markets"
    assert s.state.trip.bubbles[b.id].because == b.because


def test_different_typed_bubble_is_active_with_a_theme_and_no_link(tmp_path):
    s = make(tmp_path)
    b = register_bubbles(s, [Proposal("Origami Folding", typed=True)], "trip_dna").created[0]
    assert (b.status, b.theta, b.origin, b.theme, b.related_to, b.because) == ("active", 0.8, "user_explicit", "other", [], "")  # nothing fits: Other
    g = register_bubbles(s, [Proposal("Board Games", typed=True)], "trip_dna").created[0]
    assert g.theme == "nightlife"  # but a tag the lookup knows is not left in Other


def test_typed_related_bubble_stays_a_typed_active_bubble(tmp_path):
    s = make(tmp_path)
    b = register_bubbles(s, [Proposal("Night Clubs", typed=True)], "trip_dna").created[0]
    assert (b.status, b.theta, b.theme) == ("active", 0.8, "nightlife") and b.related_to == []  # you chose it: no "because"


def test_an_avoid_is_only_compared_with_avoided_bubbles(tmp_path):
    s = make(tmp_path)
    r = register_bubbles(s, [Proposal("Avoid Night Markets", typed=True, avoid=True)], "trip_dna")
    assert r.merged == [] and r.created[0].status == "avoided"  # NOT merged into the active "Night Markets"
    assert s.state.trip.bubbles["b_night_markets"].status == "active"


def test_exact_matches_and_dropped_bubbles(tmp_path):
    s = make(tmp_path)
    assert register_bubbles(s, [Proposal("Night Markets")], "bubble_suggest").skipped == ["Night Markets"]
    r = register_bubbles(s, [Proposal("night markets", typed=True)], "trip_dna")
    assert r.merged == [("night markets", "Night Markets")] and r.created == []
    from app.models import BubbleStatusChangeEvent
    s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="drop"))
    assert register_bubbles(s, [Proposal("Museum Days")], "bubble_suggest").skipped == ["Museum Days"]
    assert register_bubbles(s, [Proposal("Museum Days", typed=True)], "trip_dna").created[0].status == "active"


def test_one_batched_call_for_many_tags_and_dedupe_inside_the_batch(tmp_path, mock_env):
    s = make(tmp_path)
    before = usage_lines(mock_env)
    r = register_bubbles(s, [Proposal("Hot Springs"), Proposal("hot springs"), Proposal("City Views"), Proposal("Zoo & Nature"), Proposal("x")], "bubble_suggest")
    assert [b.name for b in r.created] == ["Hot Springs", "City Views", "Zoo & Nature"]
    assert usage_lines(mock_env) == before + 1  # ONE call for the whole batch
    assert register_bubbles(s, [], "bubble_suggest").created == [] and usage_lines(mock_env) == before + 1  # nothing to judge: no call


def test_no_cap_and_replay_reproduces_everything(tmp_path):
    s = make(tmp_path)
    for i in range(25):
        register_bubbles(s, [Proposal(f"Interest number {i}")], "bubble_suggest")
    assert len(names(s, "suggested")) == 25
    assert replay(s.initial(), s.events).model_dump() == s.state.model_dump()
    b = s.state.trip.bubbles["b_night_markets"]
    register_bubbles(s, [Proposal("Evening Street Markets")], "bubble_suggest")
    assert replay(s.initial(), s.events).trips["trip_1"].bubbles["b_night_markets"].aliases == ["Evening Street Markets"]
    assert b.aliases == ["Evening Street Markets"]


def test_add_suggested_wrapper(tmp_path):
    s = make(tmp_path)
    assert add_suggested(s, "Hot Springs", "test") == "b_hot_springs"
    assert add_suggested(s, "Hot Springs", "test") is None and add_suggested(s, "x", "test") is None


# ---- the real LLM path (fake client): validated, never trusted blindly
@pytest.fixture
def real(monkeypatch, mock_env):
    monkeypatch.setenv("LLM_MOCK", "0")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-SECRET123")
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()


def item(tag, relation="different", same_as=None, related_to=(), theme="other", reason=""):
    return {"tag": tag, "relation": relation, "same_as": same_as, "related_to": list(related_to), "theme": theme, "reason": reason}


def test_llm_verdicts_are_used(tmp_path, real):
    s = make(tmp_path)
    c = FakeClient([json.dumps({"items": [
        item("夜市", "same", "b_night_markets"),
        item("Ramen Crawl", "related", related_to=["b_street_food", "b_local_markets"], theme="food", reason="Because you like Street Food"),
        item("Origami Class", "different", theme="shopping"),
    ]})])
    r = register_bubbles(s, [Proposal("夜市"), Proposal("Ramen Crawl"), Proposal("Origami Class")], "bubble_suggest", llm=LLMService(client=c))
    assert [b.name for b in r.created] == ["Ramen Crawl", "Origami Class"] and r.skipped == ["夜市"]
    assert s.state.trip.bubbles["b_night_markets"].aliases == ["夜市"]  # understood across languages (the fallback could not)
    ramen = s.state.trip.bubbles["b_ramen_crawl"]
    assert (ramen.theme, ramen.related_to, ramen.because) == ("food", ["b_street_food", "b_local_markets"], "Because you like Street Food")
    assert s.state.trip.bubbles["b_origami_class"].theme == "shopping"
    assert len(c.calls) == 1 and c.calls[0]["temperature"] == 0.0  # classification: temperature 0, one batched call
    prompt = c.calls[0]["messages"][0]["content"]
    assert "b_night_markets: Night Markets [nightlife]" in prompt and "夜市" in prompt and "nightlife: Nightlife & Social" in prompt


def test_llm_hallucinated_ids_are_ignored(tmp_path, real):
    s = make(tmp_path)
    c = FakeClient([json.dumps({"items": [item("Ramen Crawl", "same", "b_does_not_exist", theme="food"),
                                           item("Origami Class", "related", related_to=["b_nope", "b_street_food", "b_nope2"], theme="shopping", reason="Because you like Street Food")]})])
    r = register_bubbles(s, [Proposal("Ramen Crawl"), Proposal("Origami Class")], "bubble_suggest", llm=LLMService(client=c))
    assert [b.name for b in r.created] == ["Ramen Crawl", "Origami Class"]  # an unknown same_as is NOT a merge
    assert s.state.trip.bubbles["b_origami_class"].related_to == ["b_street_food"]


def test_llm_that_skips_a_tag_falls_back_for_that_tag(tmp_path, real):
    s = make(tmp_path)
    c = FakeClient([json.dumps({"items": [item("Origami Class", "different", theme="shopping")]})])
    r = register_bubbles(s, [Proposal("Origami Class"), Proposal("Night Clubs")], "bubble_suggest", llm=LLMService(client=c))
    club = next(b for b in r.created if b.name == "Night Clubs")
    assert club.theme == "nightlife" and club.related_to == ["b_night_markets"]  # deterministic fallback


def test_llm_failure_falls_back_to_the_lexical_judge(tmp_path, real):
    s = make(tmp_path)
    c = FakeClient(["not json", RuntimeError("down")])
    r = register_bubbles(s, [Proposal("Evening Street Markets"), Proposal("Hot Springs")], "bubble_suggest", llm=LLMService(client=c))
    assert r.skipped == ["Evening Street Markets"] and [b.name for b in r.created] == ["Hot Springs"]


def test_missing_key_never_blocks_creating_bubbles(tmp_path, monkeypatch, mock_env):
    monkeypatch.setenv("LLM_MOCK", "0")
    config.get_settings.cache_clear()
    s = make(tmp_path)
    r = register_bubbles(s, [Proposal("Hot Springs", typed=True)], "trip_dna")
    assert r.created[0].theme == "wellness"


def test_judge_batches_and_keys_by_tag(tmp_path):
    s = make(tmp_path)
    v = judge(s.state.trip, ["Night Clubs", "Zzz"])
    assert set(v) == {"Night Clubs", "Zzz"} and v["Night Clubs"].relation == "related" and v["Zzz"].relation == "different"
    assert judge(s.state.trip, []) == {}


# ---- wildcards
def raw(tag, title="T"):
    return RawQuest(title=title, place_query="Taipei 101", neighborhood="Xinyi", used_bubble_ids=[], role="probe", why_this_fits="w",
                    indoor=True, social_level=1, cost_tier="free", badge_motto="m", main_mission="m", subquests=["a", "b", "c"],
                    field_notes=[RawFieldNote(type="LORE", title="t", text="x"), RawFieldNote(type="HINT", title="h", text="y")], wildcard_tag=tag)


def test_wildcard_that_is_a_synonym_is_skipped(tmp_path):
    s = make(tmp_path)
    w = []
    out = to_candidates(QuestBatch(quests=[raw("Evening Street Markets")]), s.state.trip, True, w)
    assert out == [] and w == []


def test_wildcard_dropped_from_this_trip_is_skipped(tmp_path):
    from app.models import BubbleStatusChangeEvent
    s = make(tmp_path)
    s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="drop"))
    assert to_candidates(QuestBatch(quests=[raw("Museum Days")]), s.state.trip, True, []) == []


def test_wildcard_gets_theme_and_because(tmp_path):
    s = make(tmp_path)
    w = []
    out = to_candidates(QuestBatch(quests=[raw("Night Clubs")]), s.state.trip, True, w)
    assert len(out) == 1 and out[0].bubble_ids == ["b_night_clubs"] and out[0].llm_role == "probe"
    b = w[0]
    assert (b.theme, b.related_to, b.because, b.origin) == ("nightlife", ["b_night_markets"], "Because you like Night Markets", "wildcard_probe")


# ---- through the API
@pytest.fixture
def client():
    return TestClient(app)


def test_typing_a_synonym_in_trip_dna_merges_it(client):
    j = client.post("/dna/text", json={"text": "evening street markets, board games"}).json()
    assert "Night Markets" in j["merged"] and j["added"] == ["Board Games"]
    nm = j["state"]["trip"]["bubbles"]["b_night_markets"]
    assert nm["aliases"] == ["Evening Street Markets"] and nm["name"] == "Night Markets"
    assert "b_evening_street_markets" not in j["state"]["trip"]["bubbles"]


def test_state_carries_themes_and_per_bubble_theme_colours(client):
    st = client.get("/state").json()
    assert [t["id"] for t in st["themes"]][-1] == "other" and len(st["themes"]) == 8
    s = st["bubble_styles"]
    assert s["b_night_markets"]["theme"] == "nightlife" and s["b_night_markets"]["theme_color"] == "#4c3a8a"
    assert s["b_street_food"]["theme"] == "food" and s["b_avoid_tourist_traps"]["theme"] == "other"
    assert st["trip"]["bubbles"]["b_temples_shrines"]["theme"] == "culture"


def test_suggestions_arrive_with_theme_and_because_in_state(client):
    for i in range(3):
        qid = client.get("/board", params={"refresh": "true"}).json()["board"][0]["candidate"]["quest_id"]
    wild = [b for b in client.get("/state").json()["trip"]["bubbles"].values() if b["origin"] == "wildcard_probe"]
    assert wild and all(b["theme"] in {t["id"] for t in client.get("/state").json()["themes"]} for b in wild)
    assert any(b["because"].startswith("Because you like ") for b in wild)


def test_telemetry_shows_theme_links_and_aliases(client):
    client.post("/dna/text", json={"text": "evening street markets"})
    rows = {b["id"]: b for b in client.get("/dev/telemetry").json()["bubbles"]}
    assert rows["b_night_markets"]["theme"] == "nightlife" and rows["b_night_markets"]["aliases"] == ["Evening Street Markets"]


def test_non_latin_tags_get_their_own_ids_and_two_character_tags_are_allowed(tmp_path, client):
    s = make(tmp_path)
    r = register_bubbles(s, [Proposal("夜市", typed=True), Proposal("寺廟", typed=True), Proposal("ab", typed=True)], "trip_dna")
    assert [b.name for b in r.created] == ["夜市", "寺廟"]  # a 2-letter Latin tag is still too short, a 2-character Chinese one is not
    assert [b.id for b in r.created] == ["b_夜市", "b_寺廟"]  # they used to collapse into one id
    c = client.post("/dna/text", json={"text": "咖啡廳"}).json()
    assert c["added"] == ["咖啡廳"]
    j = client.post("/bubbles/b_%E5%92%96%E5%95%A1%E5%BB%B3/drop").json()  # url-encoded id
    assert "b_咖啡廳" not in j["trip"]["bubbles"] and j["trip"]["dropped"] == ["b_咖啡廳"]


def test_an_avoided_tag_loses_its_avoid_prefix(tmp_path):  # found in the first live run (Phase 2 P2)
    from app.bubbles import strip_avoid

    s = make(tmp_path)
    r = register_bubbles(s, [Proposal("Avoid Crowded Malls", typed=True, avoid=True)], "trip_dna")
    assert [b.name for b in r.created] == ["Crowded Malls"] and r.created[0].status == "avoided"
    assert strip_avoid("No Tourist Traps") == "Tourist Traps" and strip_avoid("Nothing Fancy") == "Nothing Fancy"
    assert strip_avoid("Avoid") == "Avoid"  # nothing left: keep as is
    r = register_bubbles(s, [Proposal("Avoid Hiking", typed=True, avoid=False)], "trip_dna")  # not an avoid: untouched
    assert [b.name for b in r.created] == ["Avoid Hiking"]
