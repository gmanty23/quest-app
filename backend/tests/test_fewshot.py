"""Learner `fewshot` (T5): few-shot AI ranker. Settings reviewed by the owner (DECISIONS #90, #91). Mock mode."""
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import llm as llm_mod
from app.llm import LLMResult
from app.llm_schemas import RankerScores
from app.main import app
from app.models import Bubble, Candidate, Trip
from app.state import get_store
from learners import make_learner
from learners.base import Feedback, History
from learners.fewshot import (
    FewShot, build_prompt, confidence_words, interests_block, jaccard, line, outcome_label, outcomes, pick_examples,
)
from learners.llm_ranking import output_schema_text, parse_scores


def bub(i, name, status="active", theta=0.8, v=1.0):
    return Bubble(id=i, name=name, theta=theta, v=v, status=status, origin="user_explicit")


BUBBLES = {b.id: b for b in [
    bub("b_food", "Street Food"), bub("b_tea", "Tea Houses", theta=1.3, v=4.0), bub("b_art", "Street Art"),
    bub("b_spa", "Hot Springs", status="suggested", theta=0.0), bub("b_traps", "Tourist Traps", status="avoided", theta=-1.0),
]}


def cand(qid, bubbles=("b_food",), role="exploit", **kw):
    return Candidate(quest_id=qid, title=kw.pop("title", f"Quest {qid}"), place_query=kw.pop("place", f"Place {qid}"),
                     bubble_ids=list(bubbles), llm_role=role, **kw)


def fb(qid, kind, y, bubbles=("b_food",)):
    return Feedback(qid, list(bubbles), kind, y)


def hist(past=(), favourites=("b_food", "b_tea"), probes=("b_art",), seed=0):
    return History(bubbles={k: v.model_copy() for k, v in BUBBLES.items()}, trip=Trip(trip_id="t", city="taipei"),
                   past=list(past), rng=np.random.default_rng(seed), favourite_ids=set(favourites), probe_ids=set(probes))


# ---- REVIEW 1: examples ----------------------------------------------------------------------------------
@pytest.mark.parametrize("kind,y,label", [
    ("accept", 1.0, "ACCEPTED"), ("rate", 0.75, "ACCEPTED, then rated 4/5"), ("rate", 0.0, "ACCEPTED, then rated 1/5"),
    ("save", 1.0, "ACCEPTED, then saved to preferences"), ("decline", 0.0, "DECLINED (not interested)"),
    ("abandon", 0.0, "ACCEPTED, then ABANDONED (lost interest)"), ("decline", None, None), ("abandon", None, None),
])
def test_outcome_labels(kind, y, label):
    assert outcome_label(fb("q", kind, y)) == label


def test_one_example_per_quest_last_signal_wins_situational_skipped():
    a, b, c = cand("a"), cand("b"), cand("c")
    past = [(a, fb("a", "accept", 1.0)), (b, fb("b", "decline", None)), (a, fb("a", "rate", 0.25)), (c, fb("c", "decline", 0.0)),
            (a, fb("a", "abandon", None))]  # a situational abandon after the rating does not overwrite it
    ex = outcomes(past)
    assert [(e.cand.quest_id, e.label) for e in ex] == [("a", "ACCEPTED, then rated 2/5"), ("c", "DECLINED (not interested)")]
    assert [e.liked for e in ex] == [False, False]  # 2/5 is below the 3/5 "liked" line


def test_rating_three_of_five_counts_as_liked():
    assert outcomes([(cand("a"), fb("a", "rate", 0.5))])[0].liked


def _examples(n_liked, n_disliked):
    past = [(cand(f"L{i}"), fb(f"L{i}", "accept", 1.0)) for i in range(n_liked)]
    past += [(cand(f"D{i}"), fb(f"D{i}", "decline", 0.0)) for i in range(n_disliked)]
    return outcomes(past)


@pytest.mark.parametrize("n_liked,n_disliked,k,want", [
    (10, 10, 5, (3, 2)), (10, 1, 5, (4, 1)), (1, 10, 5, (1, 4)), (2, 1, 5, (2, 1)), (10, 10, 8, (4, 4)), (5, 5, 0, (0, 0)),
])
def test_recent_split_and_fill(n_liked, n_disliked, k, want):
    got = pick_examples(_examples(n_liked, n_disliked), k, "recent", [])
    assert (sum(e.liked for e in got), sum(not e.liked for e in got)) == want
    assert [e.order for e in got] == sorted(e.order for e in got)  # oldest first
    if want[0]:
        assert max(e.order for e in got if e.liked) == n_liked - 1  # the LATEST liked ones were taken


def test_jaccard_spec_example():
    assert jaccard({"a", "b", "c"}, {"b", "c", "d", "e"}) == pytest.approx(0.4)


def test_relevant_first_then_recent_and_never_unrelated():
    past = [(cand("x", ("b_art",)), fb("x", "accept", 1.0)),  # shares nothing with the board: never sent
            (cand("y", ("b_food", "b_tea")), fb("y", "decline", 0.0)),  # J 0.5
            (cand("z", ("b_food",)), fb("z", "accept", 1.0)), (cand("w", ("b_food",)), fb("w", "accept", 1.0)),  # J 1
            (cand("v", ("b_tea", "b_spa")), fb("v", "rate", 1.0))]  # J 0 with b_food: newest, but unrelated
    board = [cand("new", ("b_food",))]
    assert [e.cand.quest_id for e in pick_examples(outcomes(past), 2, "relevant", board)] == ["z", "w"]  # J 1 beats J 0.5
    assert [e.cand.quest_id for e in pick_examples(outcomes(past), 5, "relevant", board)] == ["y", "z", "w"]  # no x, v
    assert pick_examples(outcomes(past), 5, "relevant", [cand("n", ("b_traps",))]) == []  # nothing related: zero-shot


def test_relevance_beats_recency_but_recency_breaks_ties():
    old_match = (cand("old", ("b_food", "b_tea")), fb("old", "accept", 1.0))
    past = [old_match] + [(cand(f"n{i}", ("b_food", "b_art")), fb(f"n{i}", "accept", 1.0)) for i in range(6)]
    got = pick_examples(outcomes(past), 3, "relevant", [cand("c", ("b_food", "b_tea"))])
    assert [e.cand.quest_id for e in got] == ["old", "n4", "n5"]  # the oldest is the most relevant (J 1); then newest J 1/3


# ---- REVIEW 2: prompt ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("v,words", [(1.0, "no evidence yet"), (0.0, "no evidence yet"), (1.5, "low"), (4.0, "medium"),
                                     (9.0, "medium"), (25.0, "high")])
def test_confidence_words_match_developer_mode(v, words):
    assert confidence_words(v) == words  # dots = round(5(1 - 1/sqrt(v))): 1.5 -> 1, 4 -> 2.5 -> 3 (rounds up like JS), 9 -> 3, 25 -> 4


def test_interests_block_every_bubble_with_status_strength_confidence():
    assert interests_block(BUBBLES).split("\n") == [
        "Tea Houses | likes | strength +1.30 | confidence: medium",
        "Street Art | likes | strength +0.80 | confidence: no evidence yet",
        "Street Food | likes | strength +0.80 | confidence: no evidence yet",
        "Hot Springs | maybe (suggested, not confirmed) | strength +0.00 | confidence: no evidence yet",
        "Tourist Traps | avoids | strength -1.00 | confidence: no evidence yet",
    ]
    assert interests_block({}) == "(none yet)"


def test_line_format():
    c = cand("q", ("b_food", "b_gone_bubble"), title='The "Best" Dumplings', place="Din Tai Fung", indoor=True,
             social_level=2, cost_tier="mid", hook="Watch   the 18-fold pleat " + "x" * 300)
    s = line(c, {"b_food": "Street Food"})
    assert s.startswith("\"The 'Best' Dumplings\" at Din Tai Fung | interests: Street Food, Gone Bubble | "
                        "indoor, social 2/3, cost mid | Watch the 18-fold pleat x")
    assert s.endswith("…") and len(s.split(" | ")[-1]) == 160


def test_prompt_shuffles_with_seeded_rng_and_hides_quest_ids():
    cands = [cand(f"quest_{i}", ("b_food",) if i % 2 else ("b_art",), title=f"Walk {i}", place=f"Spot {i}") for i in range(6)]
    past = [(cand("old_1", title="Old Tea", place="Tea House"), fb("old_1", "rate", 1.0)),
            (cand("old_2", title="Snacks", place="Night Market"), fb("old_2", "decline", 0.0))]
    v1, ctx1, alias1 = build_prompt(cands, hist(past, seed=3), 5, "recent")
    v2, _, alias2 = build_prompt(cands, hist(past, seed=3), 5, "recent")
    assert (v1, alias1) == (v2, alias2)  # reproducible
    assert sorted(alias1.values()) == sorted(c.quest_id for c in cands) and list(alias1) == [f"q{i}" for i in range(1, 7)]
    assert list(alias1.values()) != [c.quest_id for c in cands]  # shuffled (seed 3)
    text = "\n".join(v1.values())
    assert "quest_" not in text and "old_" not in text  # no quest ids anywhere
    assert v1["examples"].split("\n") == [
        'mission1 | "Old Tea" at Tea House | interests: Street Food | outdoor, social 2/3, cost budget -> ACCEPTED, then rated 5/5',
        'mission2 | "Snacks" at Night Market | interests: Street Food | outdoor, social 2/3, cost budget -> DECLINED (not interested)']
    assert v1["candidates"].startswith("q1 | ") and v1["city"] == "Taipei"
    assert ctx1["examples"] == [{"bubble_ids": ["b_food"], "liked": True}, {"bubble_ids": ["b_food"], "liked": False}]


def test_zero_shot_when_no_past_or_k0():
    v, _, _ = build_prompt([cand("a")], hist(), 5, "recent")
    assert v["examples"] == "(none yet)"
    v, _, _ = build_prompt([cand("a")], hist([(cand("p"), fb("p", "accept", 1.0))]), 0, "recent")
    assert v["examples"] == "(none yet)"


def test_prompt_file_renders_with_these_variables():
    from app.llm import PROMPTS_DIR, load_template, placeholders, render
    t = load_template("fewshot_rank")
    v, _, _ = build_prompt([cand("a")], hist(), 5, "relevant")
    assert placeholders(t) == set(v) == {"city", "interests", "examples", "candidates", "output_schema"}
    assert (PROMPTS_DIR / "fewshot_rank.v2.txt").read_text().startswith("# STATUS: DRAFT")
    text = render(t, v)
    assert "Tea Houses | likes | strength +1.30" in text and v["output_schema"] in text


# ---- REVIEW 3: output ------------------------------------------------------------------------------------
def items(*pairs):
    return [SimpleNamespace(id=i, score=s) for i, s in pairs]


ALIAS = {"q1": "A", "q2": "B", "q3": "C", "q4": "D"}


def test_parse_clamps_ignores_unknown_keeps_first_duplicate_and_fills_missing():
    got = parse_scores(items(("q1", 140), ("Q2", -5), ("q2", 99), ("q9", 70), ("q3", 63)), ALIAS)
    assert got == {"A": 1.0, "B": 0.0, "C": 0.63, "D": 0.5}


def test_parse_more_than_half_missing_means_no_estimates():
    assert parse_scores(items(("q1", 80)), ALIAS) == {}
    assert parse_scores(items(("q1", 80), ("q2", 20)), ALIAS) != {}  # exactly half missing is still trusted
    assert parse_scores([], {}) == {}


# ---- the learner -----------------------------------------------------------------------------------------
def board_cands():
    return [cand("e1", ("b_food",)), cand("e2", ("b_tea",)), cand("e3", ("b_food", "b_tea")), cand("e4", ("b_tea",)),
            cand("p1", ("b_art",), "probe"), cand("p2", ("b_art", "b_food"), "probe"), cand("p3", ("b_art",), "probe")]


def test_defaults_at_most_five_relevant_missions():
    past = [(cand(f"m{i}"), fb(f"m{i}", "accept" if i % 2 else "decline", 1.0 if i % 2 else 0.0)) for i in range(9)]
    past.append((cand("off", ("b_art",)), fb("off", "accept", 1.0)))  # newest, but unrelated to the board
    assert (FewShot().k, FewShot().mode) == (5, "relevant")
    v, _, _ = build_prompt([cand("a")], hist(past), FewShot().k, FewShot().mode)
    rows = v["examples"].split("\n")
    assert len(rows) == 5 and rows[0].startswith("mission1 | ") and rows[4].startswith("mission5 | ")
    assert all("Place m" in r for r in rows) and "Place m8" in rows[-1]  # the 5 latest related ones, oldest first


def test_recent_mode_balances_liked_and_disliked():
    past = [(cand(f"m{i}"), fb(f"m{i}", "accept" if i % 2 else "decline", 1.0 if i % 2 else 0.0)) for i in range(9)]
    v, _, _ = build_prompt([cand("a")], hist(past), 5, "recent")
    rows = v["examples"].split("\n")
    assert sum("-> ACCEPTED" in r for r in rows) == 3 and sum("-> DECLINED" in r for r in rows) == 2


# ---- the shared output schema (DECISIONS #91) --------------------------------------------------------------
def test_schema_in_prompt_is_exactly_what_the_api_enforces():
    import json
    from app.llm import CALLS, strict_schema
    shown = json.loads(output_schema_text())
    sent = strict_schema(CALLS["fewshot_rank"].output)
    assert CALLS["fewshot_rank"].output is RankerScores
    assert "$defs" not in shown and "$ref" not in json.dumps(shown)  # self-contained for the model
    item = shown["properties"]["scores"]["items"]
    assert item == sent["$defs"]["CandidateScore"] and item["required"] == ["id", "score"]
    assert item["additionalProperties"] is False and "0 to 100" in item["properties"]["score"]["description"]


def test_schema_text_is_reusable_by_other_learners():
    from app.llm_schemas import CandidateScore
    from pydantic import Field
    import json

    class WithReasons(RankerScores):  # how a chain-of-thought ranker would extend it
        evidence: list[str] = Field(description="up to 5 short observations")

    shown = json.loads(output_schema_text(WithReasons))
    assert set(shown["properties"]) == {"scores", "evidence"} and shown["required"] == ["scores", "evidence"]
    assert parse_scores([CandidateScore(id="q1", score=80)], {"q1": "A"}) == {"A": 0.8}


def test_mock_scores_follow_the_examples():
    past = [(cand(f"old{i}", ("b_tea",)), fb(f"old{i}", "accept", 1.0, ("b_tea",))) for i in range(3)]
    past += [(cand(f"bad{i}", ("b_food",)), fb(f"bad{i}", "decline", 0.0)) for i in range(3)]
    s = make_learner("fewshot").score(board_cands(), hist(past))
    assert set(s) == {c.quest_id for c in board_cands()} and all(0 <= p <= 1 for p in s.values())
    assert s["e2"] > s["e1"]  # tea was accepted three times, food declined three times


def test_select_exploit_by_score_probes_closest_to_half():
    L, h = FewShot(), hist()
    scores = {"e1": 0.9, "e2": 0.2, "e3": 0.7, "e4": 0.95, "p1": 0.9, "p2": 0.55, "p3": 0.4}
    cards = L.select(board_cands(), scores, h)
    assert [c.candidate.quest_id for c in cards] == ["e4", "e1", "e3", "p2", "p3"]
    assert [c.role for c in cards] == ["exploit"] * 3 + ["probe"] * 2 and [c.p for c in cards][:2] == [0.95, 0.9]


def test_select_without_scores_is_llm_order_and_no_estimates():
    cards = FewShot().select(board_cands(), {}, hist())
    assert len(cards) == 5 and all(c.p is None for c in cards)


def test_update_changes_nothing():
    h = hist()
    h.sink = lambda *a: (_ for _ in ()).throw(AssertionError("fewshot must not write events"))
    before = {k: b.model_dump() for k, b in h.bubbles.items()}
    assert FewShot().update(fb("e1", "accept", 1.0), h) is None
    assert {k: b.model_dump() for k, b in h.bubbles.items()} == before


def test_settings_and_constructor_override(monkeypatch):
    from app import config
    monkeypatch.setenv("FEWSHOT_K", "4")
    monkeypatch.setenv("FEWSHOT_EXAMPLES", "recent")
    config.get_settings.cache_clear()
    assert (FewShot().k, FewShot().mode) == (4, "recent")
    assert (FewShot(k=16, mode="recent").k, FewShot(k=0).k) == (16, 0)


def test_failed_call_or_no_key_gives_no_estimates(monkeypatch):
    bad = LLMResult(RankerScores(scores=[]), False, "fewshot_rank", "m", "v2")
    monkeypatch.setattr(llm_mod.LLMService, "call", lambda self, *a, **k: bad)
    assert FewShot().score(board_cands(), hist()) == {}

    def no_key(self, *a, **k):
        raise llm_mod.LLMConfigError("no key")

    monkeypatch.setattr(llm_mod.LLMService, "call", no_key)
    assert FewShot().score(board_cands(), hist()) == {}
    assert FewShot().score([], hist()) == {}


# ---- in the app --------------------------------------------------------------------------------------------
def test_board_with_fewshot_shows_fit_estimates_and_logs_the_call():
    c = TestClient(app)
    j = c.get("/board", params={"refresh": "true", "learner": "fewshot"}).json()
    learner_cards = [x for x in j["board"] if x["role"] != "wildcard"]
    assert len(learner_cards) == 5 and all(0 <= x["p"] <= 1 for x in learner_cards)
    assert any(r.call_type == "fewshot_rank" for r in _usage())
    ids = [x["candidate"]["quest_id"] for x in learner_cards]
    c.post("/feedback", json={"quest_id": ids[0], "kind": "accept"})
    c.post("/feedback", json={"quest_id": ids[1], "kind": "decline", "reason": "not_interested"})
    c.post("/feedback", json={"quest_id": ids[2], "kind": "decline", "reason": "too_far"})  # situational: not an example
    j2 = c.get("/board", params={"refresh": "true", "learner": "fewshot"}).json()
    assert all(x["p"] is not None for x in j2["board"] if x["role"] != "wildcard")


def _usage():
    import json
    p = get_store().data_dir / "llm_usage.jsonl"
    return [SimpleNamespace(**json.loads(x)) for x in p.read_text().splitlines()] if p.exists() else []
