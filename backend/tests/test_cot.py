"""Learner `chain_of_thoughts` (T6): chain-of-thought ranker, one call per board (DECISIONS #92-#94). Mock mode."""
import json
from types import SimpleNamespace

import numpy as np
from fastapi.testclient import TestClient

from app import llm as llm_mod
from app.llm import CALLS, LLMResult
from app.llm_schemas import CandidateScore, CardReason, CoTRank
from app.main import app
from app.models import Bubble, Candidate, Trip
from app.state import get_store, replay
from learners import LEARNERS, make_learner
from learners.base import Feedback, History
from learners.cot import CoT, notes_from, parse_reasons
from learners.llm_ranking import output_schema_text


def bub(i, name, status="active", theta=0.8):
    return Bubble(id=i, name=name, theta=theta, status=status, origin="user_explicit")


def cand(qid, bubbles=("b_food",), role="exploit"):
    return Candidate(quest_id=qid, title=f"Quest {qid}", place_query=f"Spot {qid}", bubble_ids=list(bubbles), llm_role=role)


def hist(past=()):
    bubbles = {b.id: b for b in [bub("b_food", "Street Food"), bub("b_tea", "Tea Houses"), bub("b_art", "Street Art")]}
    return History(bubbles=bubbles, trip=Trip(trip_id="t", city="taipei"), past=list(past), rng=np.random.default_rng(0),
                   favourite_ids={"b_food", "b_tea"}, probe_ids={"b_art"})


def board_cands():
    return [cand("e1", ("b_food",)), cand("e2", ("b_tea",)), cand("e3", ("b_food", "b_tea")), cand("e4", ("b_tea",)),
            cand("p1", ("b_art",), "probe"), cand("p2", ("b_art", "b_food"), "probe"), cand("p3", ("b_art",), "probe")]


def reply(ok=True, scores=(), reasons=(), evidence=("saw x",), model="m"):
    out = CoTRank(evidence=list(evidence), traveller_model=model,
                  scores=[CandidateScore(id=i, score=s) for i, s in scores],
                  card_reasons=[CardReason(id=i, reason=r) for i, r in reasons])
    return LLMResult(out, ok, "cot_rank", "test-model", "v1")


def scripted(monkeypatch, *replies):
    seen, queue = [], list(replies)

    def fake(self, call_type, variables, context=None):
        seen.append(call_type)
        return queue.pop(0)

    monkeypatch.setattr(llm_mod.LLMService, "call", fake)
    return seen


# ---- helpers ------------------------------------------------------------------------------------------
def test_reasons_parsed_and_cut():
    alias = {"q1": "A", "q2": "B"}
    r = parse_reasons([SimpleNamespace(id="Q1", reason="  fits  you " + "x" * 300), SimpleNamespace(id="q9", reason="x"),
                       SimpleNamespace(id="q1", reason="second"), SimpleNamespace(id="q2", reason="nope")], alias)
    assert set(r) == {"A", "B"} and r["A"].startswith("fits you x") and r["A"].endswith("…") and len(r["A"]) == 120


def test_notes_keep_the_model_and_at_most_five_evidence_lines():
    out = CoTRank(evidence=["e1", " ", "e2"] + [f"x{i}" for i in range(5)], traveller_model="  Loves   food. ",
                  scores=[], card_reasons=[])
    assert notes_from(out) == {"traveller_model": "Loves food.", "evidence": ["e1", "e2", "x0", "x1", "x2"]}


# ---- schema / prompt -----------------------------------------------------------------------------------
def test_schema_field_order_is_the_thinking_order_and_reuses_candidate_score():
    shown = json.loads(output_schema_text(CoTRank))
    assert list(shown["properties"]) == ["evidence", "traveller_model", "scores", "card_reasons"]
    assert shown["properties"]["scores"]["items"] == json.loads(output_schema_text())["properties"]["scores"]["items"]
    assert CALLS["cot_rank"].output is CoTRank and CALLS["cot_rank"].temperature == 0.0


def test_prompt_renders_with_the_cot_schema():
    from app.llm import PROMPTS_DIR, load_template, placeholders, render
    from learners.fewshot import build_prompt
    t = load_template("cot_rank")
    v, _, _ = build_prompt([cand("a")], hist(), 5, "relevant")
    v["output_schema"] = output_schema_text(CoTRank)
    assert placeholders(t) == set(v)
    assert (PROMPTS_DIR / "cot_rank.v1.txt").read_text().startswith("# STATUS: DRAFT")
    text = render(t, v)
    assert '"traveller_model"' in text and "Think before you score" in text


# ---- score ----------------------------------------------------------------------------------------------
def test_one_call_per_board_scores_reasons_and_notes(monkeypatch):
    seen = scripted(monkeypatch, reply(scores=[("q1", 80), ("q2", 40)], reasons=[("q1", "r1"), ("q2", "r2")],
                                       model="Likes food."))
    L = CoT()
    p = L.score([cand("A"), cand("B")], hist())
    assert seen == ["cot_rank"] and sorted(p.values()) == [0.4, 0.8]
    assert sorted(L.reasons.values()) == ["r1", "r2"]
    assert L.notes == {"traveller_model": "Likes food.", "evidence": ["saw x"]}


def test_failed_unusable_or_no_key_gives_no_estimates(monkeypatch):
    L = CoT()
    scripted(monkeypatch, reply(ok=False))
    assert L.score([cand("A"), cand("B")], hist()) == {} and L.notes == {}
    scripted(monkeypatch, reply(scores=[("q9", 50)]))  # no known id: not usable
    assert L.score([cand("A"), cand("B")], hist()) == {}

    def no_key(self, *a, **k):
        raise llm_mod.LLMConfigError("no key")

    monkeypatch.setattr(llm_mod.LLMService, "call", no_key)
    assert L.score(board_cands(), hist()) == {} and L.score([], hist()) == {}


# ---- select ---------------------------------------------------------------------------------------------
SCORES = {"e1": 0.9, "e2": 0.2, "e3": 0.7, "e4": 0.95, "p1": 0.9, "p2": 0.55, "p3": 0.4}


def test_probes_closest_to_half_and_reasons_appended():
    L = CoT()
    L.reasons = {"e4": "You loved the tea walk."}
    cards = L.select(board_cands(), SCORES, hist())
    assert [c.candidate.quest_id for c in cards] == ["e4", "e1", "e3", "p2", "p3"]
    assert cards[0].why == "Because: Tea Houses — You loved the tea walk." and cards[1].why == "Because: Street Food"
    assert all(c.u is None for c in cards)


def test_select_without_scores_has_no_estimates():
    cards = CoT().select(board_cands(), {}, hist())
    assert len(cards) == 5 and all(c.p is None for c in cards)


# ---- in the app -------------------------------------------------------------------------------------------
def test_board_shows_estimates_reasons_and_reasoning():
    c = TestClient(app)
    j = c.get("/board", params={"refresh": "true", "learner": "chain_of_thoughts"}).json()
    cards = [x for x in j["board"] if x["role"] != "wildcard"]
    assert len(cards) == 5 and all(x["p"] is not None and x["u"] is None for x in cards)
    assert all(" — " in x["why"] for x in cards)  # the model's reason after the code-built line
    notes = j["meta"]["learner_notes"]
    assert notes["traveller_model"] and notes["evidence"]
    s = get_store()
    assert replay(s.initial(), s.events).model_dump() == s.state.model_dump()


def test_registry_has_no_self_consistency_and_update_is_a_no_op():
    assert make_learner("chain_of_thoughts").name == "chain_of_thoughts"
    assert "cot" not in LEARNERS and "cot_sc" not in LEARNERS
    h = hist()
    h.sink = lambda *a: (_ for _ in ()).throw(AssertionError("must not write events"))
    assert CoT().update(Feedback("e1", ["b_food"], "accept", 1.0), h) is None


def test_other_learners_have_no_notes():
    c = TestClient(app)
    j = c.get("/board", params={"refresh": "true", "learner": "fewshot"}).json()
    assert j["meta"]["learner_notes"] == {}
