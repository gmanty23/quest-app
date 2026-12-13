import json

import pytest

from app import config
from app.llm import CALLS, LLMService, read_usage
from tests.helpers import qb_ctx, qb_vars


def svc():
    return LLMService()


def quests(**over):
    return svc().call("quest_batch", qb_vars(), qb_ctx(**over)).output.quests


def test_quest_batch_shape():
    qs = quests()
    assert len(qs) == 12
    ex = [q for q in qs if q.role == "exploit"]
    pr = [q for q in qs if q.role == "probe"]
    wi = [q for q in qs if q.role == "wildcard"]
    assert (len(ex), len(pr), len(wi)) == (5, 5, 2)
    allowed_fav = {"b_night_markets", "b_temples_shrines", "b_street_food"}
    for q in ex:
        assert 1 <= len(q.used_bubble_ids) <= 2 and set(q.used_bubble_ids) <= allowed_fav
    for q in pr:  # exactly 1 probe id, plus up to 2 favourites (quest_batch.v8: some probes also fit a favourite)
        probe_ids = [b for b in q.used_bubble_ids if b in ("b_museum_days", "b_hiking_trails")]
        assert len(probe_ids) == 1 and set(q.used_bubble_ids) - set(probe_ids) <= allowed_fav and q.new_tag is None
    assert {q.used_bubble_ids[0] for q in pr} == {"b_museum_days", "b_hiking_trails"}  # both probe interests used
    assert any(len(q.used_bubble_ids) == 1 for q in pr) and any(len(q.used_bubble_ids) == 2 for q in pr)
    assert all(q.used_bubble_ids == [] and q.new_tag for q in wi)
    assert len({q.place_query for q in qs}) == 12  # every quest at a different place
    assert all(q.hook and q.badge_motto for q in qs)  # short cards: the mission comes later (quest_details)


def test_quest_places_are_known_landmarks():
    names = {lm["name"] for lm in config.load_city("taipei")["landmarks"]}
    assert {q.place_query for q in quests()} <= names


def test_deterministic_and_seed_sensitive():
    a, b, c = quests(seed=5), quests(seed=5), quests(seed=6)
    assert [q.title for q in a] == [q.title for q in b]
    assert [q.title for q in a] != [q.title for q in c]


def test_do_not_reuse_and_raining_hints():
    first = quests()
    banned = [q.place_query.lower() for q in first]
    again = quests(do_not_reuse=banned)
    assert not ({q.place_query for q in again} & {q.place_query for q in first})
    rainy = quests(constraints=[{"text": "Raining", "kind": "raining"}])
    assert sum(q.indoor for q in rainy) >= sum(q.indoor for q in first)


def test_wildcards_are_new_and_different():
    qs = quests()
    wild = [q for q in qs if q.role == "wildcard"]
    assert len(wild) == 2 and len({q.new_tag for q in wild}) == 2
    assert not {q.new_tag for q in wild} & set(qb_ctx()["existing_names"])
    known = qb_ctx()["existing_names"] + [q.new_tag for q in wild]  # the traveller now "has" these
    again = quests(existing_names=known)
    assert not {q.new_tag for q in again if q.role == "wildcard"} & set(known)


def test_retry_writes_only_what_is_asked():
    qs = svc().call("quest_retry", {p: "x" for p in __import__("app.llm", fromlist=["x"]).placeholders(
        __import__("app.llm", fromlist=["x"]).load_template("quest_retry"))}, qb_ctx(want={"wildcard": 1})).output.quests
    assert [q.role for q in qs] == ["wildcard"]


def test_unknown_bubble_gets_generic_quest():
    qs = quests(favourites=[{"id": "b_soccer", "name": "Soccer & Local Teams"}])
    ex = [q for q in qs if q.role == "exploit"]
    assert ex and all(q.title.startswith("A Taste of Soccer") for q in ex)


def test_no_favourites_no_exploit():
    assert [q for q in quests(favourites=[]) if q.role == "exploit"] == []


def run(call, ctx, variables=None):
    v = variables or {}
    from app.llm import load_template, placeholders
    full = {p: "x" for p in placeholders(load_template(call))}
    full.update(v)
    return svc().call(call, full, ctx).output


def test_bubble_extract():
    existing = [{"id": "b_night_markets", "name": "Night Markets"}, {"id": "b_street_food", "name": "Street Food"}]
    out = run("bubble_extract", {"existing": existing, "source": "trip_dna",
              "message": "I love night markets, I want hiking trails and avoid tourist traps. Street food!"})
    items = [(b.merge_id, b.new_tag, b.avoid) for b in out.bubbles]
    assert ("b_night_markets", None, False) in items
    assert (None, "Hiking Trails", False) in items
    assert (None, "Avoid Tourist Traps", True) in items
    assert ("b_street_food", None, False) in items


def test_bubble_extract_empty():
    assert run("bubble_extract", {"existing": [], "message": " "}).bubbles == []


def test_decline_reason_parts():
    out = run("decline_reason", {"text": "I don't like crowded places but also it's raining"})
    kinds = [(p.kind, p.constraint) for p in out.parts]
    assert ("TASTE_DISLIKE", None) in kinds and ("SITUATIONAL", "raining") in kinds
    assert out.parts[0].avoid_theme == "Crowded Places"
    only = run("decline_reason", {"text": "my feet hurt"})
    assert [(p.kind, p.constraint) for p in only.parts] == [("SITUATIONAL", "soft")]


def test_field_note_answer_category_and_bubble():
    quest = {"title": "T", "place_query": "Longshan Temple", "bubble_ids": [],
             "field_notes": [{"type": "LORE", "title": "Founded in 1738", "text": "Old."},
                             {"type": "HINT", "title": "Roof", "text": "Look up."},
                             {"type": "SURVIVAL", "title": "Etiquette", "text": "Be quiet."}]}
    base = {"quest": quest, "helpful_counts": {"LORE": 0, "HINT": 0, "SURVIVAL": 0}, "existing_names": ["Temples & Shrines"]}
    assert run("field_note_answer", {**base, "question": "Who built this and why?"}).category == "LORE"
    assert run("field_note_answer", {**base, "question": "Where should I look?"}).category == "HINT"
    out = run("field_note_answer", {**base, "question": "What should I say to the staff? Any good coffee nearby?"})
    assert out.category == "SURVIVAL" and out.extracted_bubble == "Quiet Cafés"
    pref = run("field_note_answer", {**base, "question": "tell me more", "helpful_counts": {"LORE": 0, "HINT": 3, "SURVIVAL": 1}})
    assert pref.category == "HINT"  # preferred note style


def test_archetype_and_suggest():
    a = run("archetype", {"top_bubbles": ["Night Markets", "Street Food"], "stamps": ["A", "B"]})
    assert a.title == "Night Market Nomad" and len(a.title.split()) <= 4 and "2 stamps" in a.bio
    assert run("archetype", {"top_bubbles": [], "stamps": []}).title == "Curious City Explorer"
    s = run("bubble_suggest", {"existing_names": ["Taiwanese History"], "recent_titles": ["Lanterns of Shilin"], "seed": 3})
    assert 1 <= len(s.bubbles) <= 2 and all(b.tag != "Taiwanese History" for b in s.bubbles)


@pytest.mark.parametrize("call", sorted(CALLS))
def test_every_call_validates_and_logs_usage(call, mock_env):
    ctx = {"quest_batch": qb_ctx(), "quest_retry": qb_ctx(want={"exploit": 1, "probe": 1}),
           "research_queries": {"city": "taipei", "interests": ["Night Markets"]},
           "web_research": {"city": "taipei", "interest": "Night Markets"},
           "events_today": {"city": "Taipei", "today": "2026-11-19", "interests": []},
           "quest_details": {"quest": {"quest_id": "q1", "place_query": "Longshan Temple", "hook": "h"}, "city": "taipei",
                             "interests": ["Temples & Shrines"]}, "bubble_extract": {"existing": [], "message": "cafes"},
           "decline_reason": {"text": "too far"}, "field_note_answer": {"question": "why?", "quest": {}, "helpful_counts": {}},
           "archetype": {"top_bubbles": ["x"], "stamps": []}, "bubble_suggest": {"existing_names": []},
           "bubble_relate": {"tags": ["Hot Springs"], "existing": []},
           "fewshot_rank": {"candidates": [{"id": "q1", "bubble_ids": ["b_x"]}], "examples": [], "liked_ids": ["b_x"],
                            "avoided_ids": []},
           "direct_rank": {"candidates": [{"id": "q1", "bubble_ids": ["b_x"]}], "examples": [], "liked_ids": ["b_x"],
                           "avoided_ids": []},
           "cot_rank": {"candidates": [{"id": "q1", "bubble_ids": ["b_x"]}], "examples": [], "liked_ids": ["b_x"],
                        "avoided_ids": []},
           "method_actor": {"cards": [{"id": "c1", "bubble_ids": ["th_x"]}], "mock_taste": {"th_x": 1.0}},
           "direct_quests": {"city": "taipei", "favourites": ["Temples & Shrines"], "probes": []},
           "harness_judge": {"interests": ["Temples & Shrines"],
                             "cards": [{"id": "c1", "title": "Old temple", "place": "Longshan Temple", "description": "d"}]},
           "harness_grounding": {"research": "Longshan Temple was built in 1738.",
                                 "cards": [{"id": "c1", "title": "Old temple", "place": "Longshan Temple", "description": "d"}]}}[call]
    from app.llm import load_template, placeholders
    variables = {p: "x" for p in placeholders(load_template(call))}
    res = svc().call(call, variables, ctx)
    assert res.ok and res.model == "mock" and res.cost_usd == 0.0
    rows = read_usage(mock_env / "llm_usage.jsonl")
    assert rows[-1]["call_type"] == call and rows[-1]["prompt_version"] == CALLS[call].version and rows[-1]["model"] == "mock"
    assert {"prompt_tokens", "completion_tokens", "cost_usd", "latency_s"} <= set(rows[-1])
