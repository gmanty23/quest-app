"""Phase 2 G2, DECISIONS #87: web facts and today's events (OpenRouter web search). No network."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

from app import config, research
from app.board import build_board
from app.llm import LLMResult, LLMService, citations_of
from app.llm_schemas import EventsToday, QuestBatch, WebFacts
from app.state import get_store
from tests.helpers import FakeClient

TODAY = date(2026, 11, 19)
CITES = [{"url": "https://example.org/monga-locations", "title": "Monga filming locations", "content": "..."},
         {"url": "https://events.example.tw/lantern", "title": "Lantern show", "content": "..."}]


def r_(tmp_path):
    return research.Research(tmp_path / "rc.json", "t", transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))


class WebLLM:
    def __init__(self):
        self.calls = []

    def call(self, call_type, variables, context=None):
        self.calls.append(call_type)
        if call_type == "web_research":
            out = WebFacts.model_validate({"facts": [
                {"text": "Monga (2010) was filmed in Bopiliao.", "url": "https://example.org/monga-locations"},
                {"text": "An invented fact.", "url": "https://made-up.example/page"}]})
            return LLMResult(out, True, call_type, "m", "v1", citations=CITES)
        if call_type == "events_today":
            ev = lambda **k: {"name": "x", "venue": "Bopiliao Historic Block", "start_date": None, "end_date": None,
                              "time_text": "18:00-22:00", "url": "https://events.example.tw/lantern", "category": "festival", **k}
            out = EventsToday.model_validate({"events": [
                ev(name="Lantern show", start_date="2026-11-15", end_date="2026-11-30"),
                ev(name="Yesterday's concert", start_date="2026-11-18"),
                ev(name="No date", start_date=None),
                ev(name="Fake page", start_date="2026-11-19", url="https://made-up.example/x"),
                ev(name="No venue", start_date="2026-11-19", venue="")]})
            return LLMResult(out, True, call_type, "m", "v1", citations=CITES)
        raise AssertionError(call_type)


def test_today_is_decided_by_code():
    assert research.is_today("2026-11-19", None, TODAY) and research.is_today("2026-11-01", "2026-12-01", TODAY)
    assert not research.is_today("2026-11-18", None, TODAY) and not research.is_today(None, None, TODAY)
    assert not research.is_today("19 Nov", None, TODAY) and not research.is_today("2026-11-20", "2026-11-25", TODAY)
    city = {"timezone": "Asia/Taipei"}
    late_utc = datetime(2026, 11, 18, 20, 0, tzinfo=timezone.utc)  # already 19 Nov, 04:00 in Taipei
    assert research.local_today(city, late_utc) == TODAY


def test_web_facts_keep_only_pages_the_search_returned_and_are_cached_per_day(tmp_path):
    r, llm = r_(tmp_path), WebLLM()
    jobs = research.web_sources(r, llm, "taipei", [("b_movies", "Movies Set In Taipei")], TODAY)
    src = jobs[0]()
    assert [(s.title, s.kind, s.about) for s in src] == [("Monga filming locations", "web", "b_movies")]
    jobs[0]()
    assert llm.calls == ["web_research"]  # same day: cached
    research.web_sources(r, llm, "taipei", [("b_movies", "Movies Set In Taipei")], date(2026, 11, 20))[0]()
    assert llm.calls == ["web_research", "web_research"]  # a new day: searched again


def test_only_todays_real_events_with_a_venue_are_kept(tmp_path):
    r, llm = r_(tmp_path), WebLLM()
    evs = research.todays_events(r, llm, {"label": "Taipei", "timezone": "Asia/Taipei"}, ["Lanterns"], TODAY)
    assert [e["name"] for e in evs] == ["Lantern show"]
    src = research.event_sources(evs)
    assert src[0].id == "E1" and src[0].kind == "event" and "18:00-22:00" in src[0].text and "2026-11-15 to 2026-11-30" in src[0].text
    research.todays_events(r, llm, {"label": "Taipei"}, [], TODAY)
    assert llm.calls.count("events_today") == 1  # once per city and day


def test_no_citations_means_nothing_is_trusted(tmp_path):
    r = r_(tmp_path)

    class NoCites(WebLLM):
        def call(self, call_type, variables, context=None):
            res = super().call(call_type, variables, context)
            res.citations = []
            return res
    assert research.web_sources(r, NoCites(), "taipei", [("b", "X")], TODAY)[0]() == []


def test_the_request_uses_the_web_plugin_and_reads_the_citations(mock_env, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "0")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-x")
    config.get_settings.cache_clear()

    class WebClient(FakeClient):
        def _create(self, **kw):
            resp = super()._create(**kw)
            resp.choices[0].message.annotations = [{"type": "url_citation", "url_citation": {"url": CITES[0]["url"], "title": "T", "content": "c"}}]
            return resp
    c = WebClient([json.dumps({"facts": [{"text": "f", "url": CITES[0]["url"]}]})])
    res = LLMService(client=c).call("web_research", {"city": "Taipei", "interest": "Movies"}, {})
    assert c.calls[0]["extra_body"]["plugins"] == [{"id": "web", "engine": "exa", "max_results": 3}]
    assert res.citations == [{"url": CITES[0]["url"], "title": "T", "content": "c"}]
    assert res.cost_usd == pytest.approx((1000 * 0.15 + 500 * 0.60) / 1e6 + 0.007)  # the search is counted against the budget
    assert citations_of(SimpleNamespace(annotations=None, model_extra={})) == []


def test_a_quest_built_on_todays_event_carries_it(tmp_path, monkeypatch, mock_env):
    r = r_(tmp_path)
    monkeypatch.setenv("RESEARCH", "web")
    config.get_settings.cache_clear()
    monkeypatch.setattr(research, "make_research", lambda: r)
    monkeypatch.setattr(research, "interest_queries", lambda r_, llm, city, interests: {})
    monkeypatch.setattr(research, "local_today", lambda city_cfg, now=None: TODAY)

    class BoardLLM(WebLLM):
        def call(self, call_type, variables, context=None):
            if call_type in ("web_research", "events_today"):
                return super().call(call_type, variables, context)
            self.vars = variables
            fav = context["favourites"]
            places = ["Bopiliao Historic Block", "Longshan Temple", "Dihua Street", "Ximending", "Taipei 101"]
            qs = [{"title": f"Q{i}", "place_query": p, "neighborhood": "x", "used_bubble_ids": [fav[i % len(fav)]["id"]],
                   "role": "exploit", "hook": "h", "angle": "a", "source_ids": ["E1"] if i == 0 else [], "indoor": True,
                   "social_level": 1, "cost_tier": "free", "badge_motto": "m", "new_tag": None} for i, p in enumerate(places)]
            return LLMResult(QuestBatch.model_validate({"quests": qs}), True, call_type, "s", "v6")
    llm = BoardLLM()
    ev = build_board(get_store(), llm=llm)
    assert "[E1] Lantern show at Bopiliao Historic Block" in llm.vars["events_today"]
    first = next(c.candidate for c in ev.cards if c.candidate.title == "Q0")
    assert first.sources[0].kind == "event" and "18:00-22:00" in first.sources[0].text
    assert any(x["kind"] == "event" for x in ev.research)
