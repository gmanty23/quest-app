"""Live checks (REAL OpenRouter calls, about $0.005 per run): one board, one decline classification, one Field Notes answer,
one bubble extraction (+ the bubble_relate judge). Run: `cd backend && pytest -m live -s`.

The assertions check what the mock cannot: the provider accepts our strict schemas and the replies validate. They are
deliberately loose on content (a real model varies); the printed report shows what came back.
"""
from __future__ import annotations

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
