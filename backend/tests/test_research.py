"""Phase 2, DECISIONS #85-#86: grounded missions (live Wikipedia sources, a stronger mission writer). No network."""
from __future__ import annotations

import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, research
from app import llm as llm_mod
from app.board import build_board
from app.llm import LLMResult, LLMService, read_usage
from app.llm_schemas import QuestBatch
from app.main import app
from app.state import get_store
from tests.helpers import FakeClient

ARTICLES = {
    "Taipei Story": "Taipei Story is a 1985 Taiwanese drama film directed by Edward Yang.\n== Production ==\nShot in Dadaocheng.",
    "Bopiliao Historic Block": "Bopiliao is a historic street in Wanhua.\n== In popular culture ==\nThe 2010 film Monga was filmed here.",
}
SEARCH = {"films set in Taipei": ["Taipei Story"], "Bopiliao Old Street Taipei": ["Bopiliao Historic Block"]}


def wiki_handler(calls, delay=0.0):
    def h(request):
        p = dict(request.url.params)
        calls.append(p)
        time.sleep(delay)
        if p.get("list") == "search":
            return httpx.Response(200, json={"query": {"search": [{"title": t} for t in SEARCH.get(p["srsearch"], [])]}})
        t = p["titles"]
        if t not in ARTICLES:
            return httpx.Response(200, json={"query": {"pages": [{"title": t, "missing": True}]}})
        return httpx.Response(200, json={"query": {"pages": [{"title": t, "extract": ARTICLES[t],
                                                               "fullurl": f"https://en.wikipedia.org/wiki/{t.replace(' ', '_')}"}]}})
    return h


def make(tmp_path, calls, clock=time.time, delay=0.0, budget=6.0):
    return research.Research(tmp_path / "rc.json", "test-agent/1.0", transport=httpx.MockTransport(wiki_handler(calls, delay)),
                             clock=clock, budget_s=budget)


def test_sections_and_relevant_text():
    lead, sections = research.split_sections(ARTICLES["Bopiliao Historic Block"])
    assert lead.startswith("Bopiliao is") and sections == {"In popular culture": "The 2010 film Monga was filmed here."}
    a = research.Article("Bopiliao Historic Block", "u", lead, sections)
    assert "Monga" in research.pick_text(a, {"movies"})


def test_search_and_articles_are_cached_with_a_ttl(tmp_path):
    calls, now = [], {"t": 1000.0}
    r = make(tmp_path, calls, clock=lambda: now["t"])
    assert r.search("films set in Taipei") == ["Taipei Story"] and r.article("Taipei Story").title == "Taipei Story"
    n = len(calls)
    r2 = make(tmp_path, calls, clock=lambda: now["t"])  # a new client reads the same file
    r2.search("films set in Taipei")
    r2.article("Taipei Story")
    assert len(calls) == n  # cached
    now["t"] += research.WIKI_TTL_S + 1
    r2.search("films set in Taipei")
    assert len(calls) == n + 1  # expired: looked up again, live
    assert calls[0].get("srnamespace") == "0" and r.http_calls >= 2


def test_a_slow_source_never_blocks_the_board(tmp_path):
    r = make(tmp_path, [], delay=0.5, budget=0.1)
    t0 = time.perf_counter()
    assert r.sources_for_queries(["films set in Taipei"], set(), "b_x") == []
    assert time.perf_counter() - t0 < 0.4


def test_queries_are_written_once_per_interest_and_fall_back_to_plain_words(tmp_path, mock_env):
    r = make(tmp_path, [])
    seen = []

    class Q:
        def call(self, call_type, variables, context=None):
            seen.append(context["interests"])
            from app.llm_schemas import ResearchQueries
            return LLMResult(ResearchQueries.model_validate({"items": [{"interest": "Movies Set In Taipei",
                                                                         "queries": ["films set in Taipei"]}]}), True, call_type, "m", "v1")
    q = research.interest_queries(r, Q(), "taipei", [("b_m", "Movies Set In Taipei"), ("b_x", "Zzz Things")])
    assert q == {"b_m": ["films set in Taipei"], "b_x": ["Zzz Things Taipei"]}
    q2 = research.interest_queries(r, Q(), "taipei", [("b_m", "Movies Set In Taipei")])
    assert q2 == {"b_m": ["films set in Taipei"]} and len(seen) == 1  # cached: no second call


def test_sources_are_numbered_and_rendered_by_interest(tmp_path):
    r = make(tmp_path, [])
    r._put("queries|taipei|movies set in taipei", ["films set in Taipei"])
    src = research.interest_sources(r, None, "taipei", [("b_m", "Movies Set In Taipei")])
    assert [(s.id, s.title, s.about) for s in src] == [("S1", "Taipei Story", "b_m")]
    text = research.render(src, {"b_m": "Movies Set In Taipei"})
    assert "For Movies Set In Taipei:" in text and "[S1] Taipei Story (https://en.wikipedia.org/wiki/Taipei_Story)" in text
    assert "no sources found" in research.render([])


# ---- through the board and the mission ------------------------------------------------------------------------------
@pytest.fixture
def research_on(tmp_path, monkeypatch, mock_env):
    calls = []
    r = make(tmp_path, calls)
    r._put("queries|taipei|night markets", ["films set in Taipei"])  # route every interest to the fake articles
    monkeypatch.setattr(research, "make_research", lambda: r)
    monkeypatch.setattr(research, "interest_queries",
                        lambda r_, llm, city, interests: {b: ["films set in Taipei"] for b, _ in interests})
    return r


class AngleLLM:
    def __init__(self):
        self.variables = {}

    def call(self, call_type, variables, context=None):
        self.variables[call_type] = variables
        fav = context["favourites"]
        places = ["Taipei 101", "Longshan Temple", "Dihua Street", "Ximending", "Shilin Night Market", "Yongkang Street",
                  "Huashan 1914 Creative Park", "Dadaocheng Wharf", "Bopiliao Old Street", "National Palace Museum"]
        qs = [{"title": f"Q{i}", "place_query": p, "neighborhood": "x", "used_bubble_ids": [fav[i % len(fav)]["id"]],
               "role": "exploit", "hook": "h", "angle": "Taipei Story was shot near here", "source_ids": ["S1", "S9"],
               "indoor": True, "social_level": 1, "cost_tier": "free", "badge_motto": "m", "new_tag": None}
              for i, p in enumerate(places[:5])]
        return LLMResult(QuestBatch.model_validate({"quests": qs}), True, call_type, "scripted", "v5")


def test_the_board_sends_sources_and_keeps_only_real_citations(research_on):
    llm = AngleLLM()
    ev = build_board(get_store(), llm=llm)
    assert "[S1] Taipei Story" in llm.variables["quest_batch"]["research"]
    c = ev.cards[0].candidate
    assert c.angle == "Taipei Story was shot near here"
    assert [s.id for s in c.sources] == ["S1"]  # the invented [S9] is dropped
    assert ev.research and ev.research[0]["title"] == "Taipei Story"


def test_the_mission_is_written_from_sources_and_stores_them(research_on, monkeypatch):
    client = TestClient(app)
    build_board(get_store(), llm=AngleLLM())
    store = get_store()
    qid = store.state.board[0].candidate.quest_id
    store.state.candidates[qid] = store.state.candidates[qid].model_copy(update={"place_query": "Bopiliao Old Street", "osm_name": None})
    seen = {}
    original = llm_mod.LLMService.call

    def spy(self, call_type, variables, context=None):
        if call_type == "quest_details":
            seen.update(variables)
        return original(self, call_type, variables, context)

    monkeypatch.setattr(llm_mod.LLMService, "call", spy)
    client.post(f"/quests/{qid}/details")
    assert "[S1] Taipei Story" in seen["sources"] and "[S2] Bopiliao Historic Block" in seen["sources"]
    assert "Monga" in seen["sources"] and seen["angle"] == "Taipei Story was shot near here"
    d = store.events[-1].details
    assert [s.title for s in d.sources] == ["Taipei Story", "Bopiliao Historic Block"]
    assert all(set(n.source_ids) <= {"S1", "S2"} for n in d.field_notes)


def test_the_mission_uses_the_stronger_model_and_is_budget_guarded(mock_env, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "0")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-x")
    config.get_settings.cache_clear()
    note = {"type": "LORE", "title": "t", "text": "x", "phrase_local": None, "phrase_romanised": None, "phrase_en": None, "source_ids": []}
    good = json.dumps({"lore": "l", "main_mission": "m", "subquests": ["a", "b"], "field_notes": [note, {**note, "type": "HINT"}]})
    c = FakeClient([good])
    variables = {p: "x" for p in llm_mod.placeholders(llm_mod.load_template("quest_details"))}
    res = LLMService(client=c).call("quest_details", variables, {})
    assert res.ok and c.calls[0]["model"] == "openai/gpt-4.1"
    assert read_usage(mock_env / "llm_usage.jsonl")[-1]["cost_usd"] == pytest.approx((1000 * 2.0 + 500 * 8.0) / 1e6)
    other = FakeClient([json.dumps({"title": "T", "bio": "B"})])
    LLMService(client=other).call("archetype", {"top_bubbles": "x", "stamps": "y"})
    assert other.calls[0]["model"] == "openai/gpt-4o-mini"  # every other call keeps the small model


def test_the_prompts_demand_specific_sourced_facts():
    from app.llm import load_template

    batch, details = load_template("quest_batch"), load_template("quest_details")
    assert "{research}" in batch and "not for being famous" in batch and "Never invent names, titles, dates" in batch
    assert "{sources}" in details and "{angle}" in details and "ONLY if a source above says them" in details


def test_research_is_never_used_in_mock_mode(mock_env, monkeypatch):
    monkeypatch.setenv("RESEARCH", "wikipedia")
    config.get_settings.cache_clear()
    assert research.make_research() is None  # LLM_MOCK=1: offline, no lookups


def test_the_card_shows_the_missions_sources_after_it_is_written(research_on):
    client = TestClient(app)
    build_board(get_store(), llm=AngleLLM())
    qid = get_store().state.board[0].candidate.quest_id
    st = client.post(f"/quests/{qid}/details").json()
    card = next(c for c in st["board"] if c["candidate"]["quest_id"] == qid)["candidate"]
    assert card["sources"][0]["title"] == "Taipei Story" and card["sources"][0]["url"].startswith("https://en.wikipedia.org/")
