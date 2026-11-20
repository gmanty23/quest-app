"""Richer missions in Taipei and Tokyo (DECISIONS #100): city language + guide, hand-written mock banks."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import config
from app import llm as llm_mod
from app.main import app
from app.mock_llm import FIXTURES, _bank
from app.models import FieldNote, QuestDetailsWrittenEvent
from app.state import get_store, replay
from app.util import normalise_place
from app.verifier import match_landmark

CITIES = ["taipei", "tokyo"]
KANA = re.compile(r"[぀-ヿ]")  # hiragana + katakana: only Japanese has them
HAN = re.compile(r"[一-鿿]")


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.parametrize("key", CITIES)
def test_every_curated_city_has_a_language_and_a_guide(key):
    c = config.load_city(key)
    lang = config.city_language(c)
    assert lang["tag"] == {"taipei": "zh-Hant", "tokyo": "ja"}[key]
    assert lang["name"] and lang["script_label"] and lang["romanisation"] and lang["romanisation_hint"]
    assert 5 <= len(c["guide"]) <= 12 and all(isinstance(x, str) and len(x) > 40 for x in c["guide"])
    guide = config.city_guide(c)
    assert guide.startswith("- ") and guide.count("\n- ") == len(c["guide"]) - 1


def test_defaults_for_a_city_without_language_or_guide():
    assert config.city_language({})["tag"] == "zh-Hant"  # older notes and files: Mandarin, as before #100
    assert config.city_guide({}) == "(no local notes for this city)"


def test_the_manifest_is_the_source_of_tokyos_language_and_guide():
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_city", config.BACKEND_DIR / "scripts" / "build_city.py")
    bc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bc)
    entry = json.loads(bc.MANIFEST.read_text())["cities"][0]
    tokyo = config.load_city("tokyo")
    assert (entry["language"], entry["guide"]) == (tokyo["language"], tokyo["guide"])
    built = bc.city_json(entry, tokyo["center"], tokyo["viewbox"], [], "2026-11-20")
    assert built["language"] == tokyo["language"] and built["guide"] == tokyo["guide"]  # a rebuild keeps them


# ---- the hand-written mock banks ------------------------------------------------------------------
@pytest.mark.parametrize("key", CITIES)
def test_every_bank_mission_is_complete_and_at_a_landmark_of_its_city(key):
    bank = json.loads((FIXTURES / f"mock_quests_{key}.json").read_text(encoding="utf-8"))
    city = config.load_city(key)
    assert bank["language"] == config.city_language(city)["tag"]
    places = [normalise_place(t["place_query"]) for t in bank["templates"]]
    assert len(places) == len(set(places)) and len(places) >= 50
    for t in bank["templates"]:
        assert match_landmark(city, t["place_query"]), t["place_query"]  # the mock geocoder finds it
        assert t["theme"] in bank["themes"]
        assert t["hook"] and len(t["hook"].split()) <= 40 and t["angle"] and t["lore"], t["title"]
        assert 3 <= len(t["subquests"]) <= 5 and 3 <= len(t["field_notes"]) <= 5, t["title"]
        assert len(t["badge_motto"].split()) <= 6
    themes = {t["theme"] for t in bank["templates"]}
    assert set(bank["wildcards"]) <= themes  # every wildcard theme has a mission to offer
    for theme in ("temples", "street_food", "quiet_cafes", "museums", "city_views", "hot_springs", "youth_culture", "zoo_nature"):
        assert sum(t["theme"] == theme for t in bank["templates"]) >= 3, (key, theme)


@pytest.mark.parametrize("key", CITIES)
def test_bank_phrases_are_in_the_citys_language(key):
    bank = _bank(key)
    phrases = bank["phrases"] + [n for t in bank["templates"] for n in t["field_notes"] if n.get("phrase_local")]
    assert len(bank["phrases"]) >= 5
    for n in phrases:
        assert n["type"] == "SURVIVAL" and n["phrase_romanised"] and n["phrase_en"]
        assert n["phrase_local"] not in n["text"]  # the box shows the phrase; the text only says when to use it
        if key == "tokyo":
            assert KANA.search(n["phrase_local"]), n
        else:
            assert HAN.search(n["phrase_local"]) and not KANA.search(n["phrase_local"]), n


# ---- through the app (mock mode) ------------------------------------------------------------------
def test_a_tokyo_board_uses_the_hand_written_missions(client):
    client.post("/trips", json={"name": "Tokyo", "city": "tokyo"})
    board = client.get("/board").json()["board"]
    bank = {normalise_place(t["place_query"]): t for t in _bank("tokyo")["templates"]}
    assert len(board) == 6
    for card in board:
        c = card["candidate"]
        t = bank[normalise_place(c["place_query"])]
        if c["title"] == t["title"]:  # the template's theme matched the interest (not a generic 'A Taste of...')
            assert c["hook"] == t["hook"] and c["angle"] == t["angle"]
    assert sum(card["candidate"]["hook"] == bank[normalise_place(card["candidate"]["place_query"])]["hook"] for card in board) >= 3


def test_a_tokyo_mission_has_its_story_and_japanese_phrases(client):
    client.post("/trips", json={"name": "Tokyo", "city": "tokyo"})
    board = client.get("/board").json()["board"]
    bank = {normalise_place(t["place_query"]): t for t in _bank("tokyo")["templates"]}
    notes = []
    for card in board:
        qid = card["candidate"]["quest_id"]
        c = next(x for x in client.post(f"/quests/{qid}/details").json()["board"] if x["candidate"]["quest_id"] == qid)["candidate"]
        t = bank[normalise_place(c["place_query"])]
        if c["title"] == t["title"]:
            assert c["lore"] == t["lore"] and "Simulated story" not in c["lore"]
        notes += c["field_notes"]
    with_phrase = [n for n in notes if n["phrase_zh"]]
    assert with_phrase and all(n["phrase_lang"] == "ja" and KANA.search(n["phrase_zh"]) for n in with_phrase)
    assert not any(n["phrase_zh"] == "謝謝" for n in notes)  # no Mandarin in Tokyo


def test_a_taipei_mission_keeps_mandarin_phrases(client):
    notes = []
    for card in client.get("/board").json()["board"]:
        qid = card["candidate"]["quest_id"]
        c = next(x for x in client.post(f"/quests/{qid}/details").json()["board"] if x["candidate"]["quest_id"] == qid)["candidate"]
        notes += [n for n in c["field_notes"] if n["phrase_zh"]]
    assert notes and all(n["phrase_lang"] == "zh-Hant" and not KANA.search(n["phrase_zh"]) for n in notes)


def test_the_board_prompt_carries_the_citys_guide(client, monkeypatch):
    seen = {}
    original = llm_mod.LLMService.call

    def spy(self, call_type, variables, context=None):
        if call_type in ("quest_batch", "quest_details"):
            seen[call_type] = dict(variables)
        return original(self, call_type, variables, context)

    monkeypatch.setattr(llm_mod.LLMService, "call", spy)
    client.post("/trips", json={"name": "Tokyo", "city": "tokyo"})
    qid = client.get("/board").json()["board"][0]["candidate"]["quest_id"]
    client.post(f"/quests/{qid}/details")
    guide = config.city_guide(config.load_city("tokyo"))
    assert seen["quest_batch"]["city_guide"] == guide and "Yokocho" in guide
    assert seen["quest_details"]["city_guide"] == guide
    assert (seen["quest_details"]["language"], seen["quest_details"]["romanisation"]) == ("Japanese", "Hepburn romaji")


def test_notes_written_before_the_language_tag_still_replay():
    old = {"type": "SURVIVAL", "title": "Say thank you", "text": "t", "phrase_zh": "謝謝", "phrase_pinyin": "xièxie",
           "phrase_en": "Thank you", "source_ids": []}
    assert FieldNote(**old).phrase_lang is None  # shown as 中文 / pinyin in the app
    s = get_store()
    with s.lock:
        board = s.state.visible_board() or []
    if not board:
        TestClient(app).get("/board")
    qid = get_store().state.visible_board()[0].candidate.quest_id
    ev = QuestDetailsWrittenEvent.model_validate({
        "quest_id": qid, "prompt_version": "quest_details.v3", "model": "mock", "cost_usd": 0.0, "latency_s": 0.0,
        "details": {"lore": "l", "main_mission": "m", "subquests": ["a", "b"], "field_notes": [old], "sources": []}})
    with s.lock:
        s.emit(ev)
    again = replay(s.initial(), s.events)
    assert again.candidates[qid].field_notes[0].phrase_zh == "謝謝" and again.candidates[qid].field_notes[0].phrase_lang is None
