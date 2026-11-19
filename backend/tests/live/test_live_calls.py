"""Live checks (REAL OpenRouter calls, about $0.005 per run): one board, one decline classification, one Field Notes answer,
one bubble extraction (+ the bubble_relate judge). Run: `cd backend && pytest -m live -s`.

The assertions check what the mock cannot: the provider accepts our strict schemas and the replies validate. They are
deliberately loose on content (a real model varies); the printed report shows what came back.
"""
from __future__ import annotations

import re

import pytest

from app.board import build_board
from app.bubbles import judge
from app.llm import LLMService, read_usage
from app.state import get_store

pytestmark = pytest.mark.live


def show(title: str, rows) -> None:
    print(f"\n--- {title}")
    for r in rows:
        print("   ", r)


def last_rows(n: int) -> list[dict]:
    from app import config

    return read_usage(config.get_settings().usage_path)[-n:]


def test_live_board(mock_env):
    store = get_store()
    ev = build_board(store)
    rows = [r for r in last_rows(6) if r["call_type"] in ("quest_batch", "quest_retry")]
    show("board usage", [(r["call_type"], r["model"], r["ok"], r.get("retry_reason"), r["latency_s"], r["cost_usd"],
                          r.get("error", "")[:120]) for r in rows])
    show("board audit", [(a.get("attempt"), a.get("role"), a["status"], a["stage"], a["reason"], a["place_query"]) for a in ev.audit])
    show("cards", [(c.role, c.candidate.title, c.candidate.place_query) for c in ev.cards])
    print("    retry:", ev.retry, "| note:", ev.note, "| latency:", ev.latency_s, "s | cost: $", ev.cost_usd)
    assert any(r["call_type"] == "quest_batch" and r["ok"] for r in rows), "quest_batch never returned a valid reply"
    assert len(ev.audit) >= 5  # the model wrote quests that reached the funnel
    assert ev.cards, "no quest survived verification"


def test_live_decline_reason(mock_env):
    res = LLMService().call("decline_reason", {
        "quest_title": "Lanterns of Shilin", "quest_place": "Shilin Night Market", "quest_bubbles": "b_night_markets",
        "text": "it's pouring outside and I'm exhausted",
    }, {"text": "it's pouring outside and I'm exhausted"})
    show("decline_reason", [p.model_dump() for p in res.output.parts] + [("model", res.model, "attempts", res.attempts, "$", res.cost_usd)])
    assert res.ok
    assert all(p.kind == "SITUATIONAL" for p in res.output.parts)


def test_live_field_note_answer(mock_env):
    res = LLMService().call("field_note_answer", {
        "quest_title": "Incense and Lanterns", "quest_place": "Longshan Temple", "quest_city": "Taipei",
        "quest_mission": "Watch a prayer ritual and find the dragon pillars.",
        "quest_lore": "Founded in 1738 by settlers from Fujian, the temple has been rebuilt many times and is still a busy place of worship.",
        "quest_notes": "Dragon pillars; Incense etiquette",
        "helpful_counts": "LORE 1, HINT 0, SURVIVAL 2", "question": "How should I behave inside? Any phrase I should know?",
    }, {"question": "How should I behave inside?", "quest": {}, "helpful_counts": {}})
    out = res.output
    show("field_note_answer", [(out.category, out.title), out.answer, ("extracted", out.extracted_bubble), (res.model, res.attempts, res.cost_usd)])
    assert res.ok and out.answer.strip()


def test_live_bubble_extract_and_relate(mock_env):
    store = get_store()
    trip = store.state.trip
    existing = [{"id": b.id, "name": b.name} for b in trip.bubbles.values()]
    text = "I love hot springs and quiet tea houses, and street food at night. Please avoid crowded shopping malls."
    res = LLMService().call("bubble_extract", {
        "source": "trip_dna", "existing": "\n".join(f"    {b['id']}: {b['name']}" for b in existing), "message": text,
    }, {"existing": existing, "message": text, "source": "trip_dna"})
    show("bubble_extract", [b.model_dump() for b in res.output.bubbles] + [(res.model, res.attempts, res.cost_usd)])
    assert res.ok and res.output.bubbles
    assert any(b.avoid for b in res.output.bubbles), "the 'avoid crowded shopping malls' part was not flagged"
    tags = [b.new_tag for b in res.output.bubbles if b.new_tag and not b.avoid]
    verdicts = judge(trip, tags + ["Evening Street Markets"])
    show("bubble_relate", [(t, v.relation, v.same_as, v.related_to, v.theme, v.reason) for t, v in verdicts.items()])
    rows = [r for r in last_rows(3) if r["call_type"] == "bubble_relate"]
    assert rows and rows[-1]["ok"], "bubble_relate fell back to the lexical judge"


SPECIFICS = re.compile(r"\b\d{1,2}(:\d{2})?\s?(am|pm)\b|NT\$\s?\d|\$\s?\d|\b\d{2,4}-\d{3,4}-\d{3,4}\b", re.I)


def test_live_quest_details(mock_env):
    """Stage 2 for real: a board of short cards, then the full mission of the first card (2 real calls)."""
    from app.details import ensure_details

    store = get_store()
    ev = build_board(store)
    card = ev.cards[0].candidate
    show("short card", [(card.title, card.place_query), ("hook", card.hook)])
    out = ensure_details(store, card.quest_id)
    assert out is not None, "the details were not written"
    d = out.details
    show("details", [("model", out.model, "$", out.cost_usd, "latency", out.latency_s), ("lore", d.lore),
                     ("mission", d.main_mission), *[("step", s) for s in d.subquests],
                     *[(n.type, n.title, n.text, n.phrase_zh, n.phrase_pinyin, n.phrase_en) for n in d.field_notes]])
    assert d.lore and d.main_mission and 2 <= len(d.subquests) <= 6 and 2 <= len(d.field_notes) <= 12
    assert {n.type for n in d.field_notes} >= {"LORE", "SURVIVAL"} or len(d.field_notes) >= 3
    flagged = [n.text for n in d.field_notes if SPECIFICS.search(n.text)] + ([d.lore] if SPECIFICS.search(d.lore) else [])
    print("    possible invented specifics (hours / prices / phone):", flagged or "none")
    assert ensure_details(store, card.quest_id) is None  # cached: a second open makes no call


def test_live_grounded_board_and_mission(mock_env, monkeypatch):
    """G1 + G2 for real: Wikipedia + web sources and today's events → a board with angles → a gpt-4.1 mission with sources."""
    from app import config as cfg
    from app.details import ensure_details

    monkeypatch.setenv("RESEARCH", "web")
    cfg.get_settings.cache_clear()
    store = get_store()
    from app.bubbles import Proposal, register_bubbles
    register_bubbles(store, [Proposal("Movies Set In Taipei", typed=True)], "trip_dna")  # the interest from manual testing
    ev = build_board(store)
    show("research sent", [(r["id"], r["kind"], r["title"], r["url"]) for r in ev.research])
    show("cards", [(c.role, c.candidate.title, c.candidate.place_query, c.candidate.angle, [s.id for s in c.candidate.sources])
                   for c in ev.cards])
    assert ev.research, "no sources were found"
    film = next((c for c in ev.cards if "b_movies_set_in_taipei" in c.candidate.bubble_ids), ev.cards[0])
    out = ensure_details(store, film.candidate.quest_id)
    d = out.details
    show("mission", [("model", out.model, "$", out.cost_usd), ("lore", d.lore), ("mission", d.main_mission),
                     *[("step", s) for s in d.subquests], *[(n.type, n.title, n.text, n.source_ids) for n in d.field_notes],
                     *[("source", s.id, s.kind, s.title, s.url) for s in d.sources]])
    assert out.model == cfg.get_settings().llm_mission_model
    assert d.sources, "the mission was written without sources"
