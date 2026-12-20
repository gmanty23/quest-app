"""two-stage missions. Short cards on the board; the full mission (quest_details) is written once, on open or
accept, stored as a QUEST_DETAILS_WRITTEN event, cached by quest id and replayed without the AI."""
from __future__ import annotations

import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import config, llm as llm_mod
from app.details import _phrase, ensure_details
from app.llm import LLMResult, load_template, placeholders, read_usage, render
from app.llm_schemas import QuestDetails
from app.main import app
from app.state import get_store, replay


@pytest.fixture
def client():
    return TestClient(app)


def first_quest(client) -> str:
    return client.get("/board").json()["board"][0]["candidate"]["quest_id"]


def detail_calls(mock_env) -> int:
    return sum(1 for r in read_usage(mock_env / "llm_usage.jsonl") if r["call_type"] == "quest_details")


def test_opening_a_card_writes_the_full_mission_once(client, mock_env):
    qid = first_quest(client)
    st = client.post(f"/quests/{qid}/details").json()
    card = next(c for c in st["board"] if c["candidate"]["quest_id"] == qid)["candidate"]
    assert card["has_details"] and card["lore"] and card["main_mission"]
    assert 2 <= len(card["subquests"]) <= 6 and 2 <= len(card["field_notes"]) <= 12
    assert detail_calls(mock_env) == 1
    n_events = len(get_store().events)
    client.post(f"/quests/{qid}/details")  # opened again: read from the event, no AI call, no new event
    assert detail_calls(mock_env) == 1 and len(get_store().events) == n_events
    ev = get_store().events[-1]
    assert ev.type == "QUEST_DETAILS_WRITTEN" and ev.prompt_version == "quest_details.v6" and ev.model == "mock"


def test_accepting_writes_the_mission_in_the_background(client, mock_env):
    qid = first_quest(client)
    st = client.post("/feedback", json={"quest_id": qid, "kind": "accept"}).json()  # background tasks run before return
    st = client.get("/state").json()
    mission = next(m for m in st["active_missions"] if m["quest_id"] == qid)
    assert mission["has_details"] and mission["subquests"]
    client.post(f"/quests/{qid}/details")
    assert detail_calls(mock_env) == 1  # the open after the accept did not call the AI again


def test_replay_rebuilds_the_mission_without_any_ai_call(client, monkeypatch):
    qid = first_quest(client)
    client.post(f"/quests/{qid}/details")
    store = get_store()

    def boom(*a, **k):
        raise AssertionError("replay must not call the LLM")

    monkeypatch.setattr(llm_mod.LLMService, "call", boom)
    rebuilt = replay(store.initial(), store.events)
    assert rebuilt.model_dump() == store.state.model_dump()
    assert rebuilt.candidates[qid].has_details and rebuilt.candidates[qid].lore


def test_a_double_tap_makes_one_call(mock_env):
    from app.board import build_board

    store = get_store()
    build_board(store)
    qid = store.state.board[0].candidate.quest_id
    calls = []

    class SlowLLM:
        def call(self, call_type, variables, context=None):
            calls.append(call_type)
            time.sleep(0.2)
            return llm_mod.LLMService().call(call_type, variables, context)

    threads = [threading.Thread(target=ensure_details, args=(store, qid, SlowLLM())) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls == ["quest_details"]
    assert sum(1 for e in store.events if e.type == "QUEST_DETAILS_WRITTEN") == 1


def test_a_failed_call_stores_nothing_and_says_so(client, monkeypatch):
    qid = first_quest(client)
    original = llm_mod.LLMService.call

    def failing(self, call_type, variables, context=None):
        if call_type == "quest_details":
            return LLMResult(QuestDetails.model_construct(), False, call_type, "x", "v1")
        return original(self, call_type, variables, context)

    monkeypatch.setattr(llm_mod.LLMService, "call", failing)
    r = client.post(f"/quests/{qid}/details")
    assert r.status_code == 503 and "couldn't write this mission" in r.json()["detail"]
    assert not get_store().state.candidates[qid].has_details
    assert client.post("/quests/q_nope/details").status_code == 404


def test_over_budget_answers_402(client, mock_env, monkeypatch):
    qid = first_quest(client)
    monkeypatch.setenv("LLM_MOCK", "0")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-x")
    config.get_settings.cache_clear()
    (mock_env / "llm_usage.jsonl").write_text(json.dumps({"call_type": "x", "cost_usd": 5.0}) + "\n")
    r = client.post(f"/quests/{qid}/details")
    assert r.status_code == 402 and "LLM_BUDGET_USD" in r.json()["detail"]


def test_the_prompt_forbids_invented_specifics_and_names_the_interests(client, monkeypatch):
    body = load_template("quest_details")
    for words in ("NEVER invent specifics", "opening hours", "prices", "phone numbers", "dates of events", "check locally",
                  "{language}", "{romanisation}", "phrase_local", "phrase_romanised", "{city_guide}", "at least 2 and at most 12"):
        assert words in body
    qid = first_quest(client)
    seen = {}
    original = llm_mod.LLMService.call

    def spy(self, call_type, variables, context=None):
        if call_type == "quest_details":
            seen.update(variables)
        return original(self, call_type, variables, context)

    monkeypatch.setattr(llm_mod.LLMService, "call", spy)
    client.post(f"/quests/{qid}/details")
    text = render(body, seen)
    card = get_store().state.candidates[qid]
    assert get_store().state.trip.bubbles[card.bubble_ids[0]].name in seen["interests"] and card.hook in text
    assert "Traditional Chinese" in text and "pinyin with tone marks" in text  # Taipei's language


def test_phrases_are_kept_only_on_complete_survival_notes():
    from types import SimpleNamespace as N

    full = dict(phrase_local="ありがとう", phrase_romanised="arigatō", phrase_en="Thank you")
    stored = dict(phrase_zh="ありがとう", phrase_pinyin="arigatō", phrase_en="Thank you", phrase_lang="ja")
    assert _phrase(N(type="SURVIVAL", **full), "ja") == stored  # neutral model fields -> historical names + the tag
    assert _phrase(N(type="LORE", **full), "ja") == {}
    assert _phrase(N(type="SURVIVAL", phrase_local="謝謝", phrase_romanised=None, phrase_en="Thank you")) == {}


def test_the_guide_answers_with_the_full_mission_as_context(client, monkeypatch):
    qid = first_quest(client)
    client.post(f"/quests/{qid}/details")
    seen = {}
    original = llm_mod.LLMService.call

    def spy(self, call_type, variables, context=None):
        if call_type == "field_note_answer":
            seen.update(variables)
        return original(self, call_type, variables, context)

    monkeypatch.setattr(llm_mod.LLMService, "call", spy)
    client.post("/field-notes/ask", json={"quest_id": qid, "question": "What should I say to the staff?"})
    card = get_store().state.candidates[qid]
    assert seen["quest_lore"] == card.lore and seen["quest_mission"] == card.main_mission
    assert card.field_notes[0].title in seen["quest_notes"]
    assert "quest_lore" in placeholders(load_template("field_note_answer"))


def test_developer_mode_lists_the_written_mission(client):
    qid = first_quest(client)
    client.post(f"/quests/{qid}/details")
    labels = [e["label"] for e in client.get("/dev/telemetry").json()["events"]]
    assert any(l.startswith("The guide wrote the full mission for") for l in labels)


def test_the_phrase_lives_only_in_its_own_fields():  # v1 sometimes repeated it in the note text
    body = load_template("quest_details")
    assert "must NOT repeat the phrase" in body and "only says when and why to use it" in body


def test_source_marks_are_removed_from_the_text_the_traveller_reads():
    from app.details import _plain

    assert _plain("Founded in 1742 [S1]. Rebuilt in 1804 [S1, S2].") == "Founded in 1742. Rebuilt in 1804."
    assert _plain("Line [1] stays") == "Line [1] stays"
