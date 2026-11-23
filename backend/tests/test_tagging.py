"""Phase 2 fixes, DECISIONS #81: every exploit / probe quest carries interests (1-3), "better too many than too few"."""
from __future__ import annotations

import numpy as np

from app.board import build_board
from app.llm import LLMResult, load_template
from app.llm_schemas import QuestBatch
from app.models import Bubble, Candidate
from app.selection import select_exploit_probe
from app.state import get_store
from app.tagging import fill_bubbles
from learners.base import BoardContext


def bub(i, name, aliases=()):
    return Bubble(id=i, name=name, status="active", origin="user_explicit", aliases=list(aliases))


BUBBLES = {b.id: b for b in [bub("b_night_markets", "Night Markets"), bub("b_street_food", "Street Food"),
                            bub("b_temples", "Temples & Shrines"), bub("b_museum_days", "Museum Days"),
                            bub("b_hiking", "Hiking Trails")]}
FAV = {"b_night_markets", "b_street_food", "b_temples"}
PROBE = {"b_museum_days", "b_hiking"}


def cand(title, role="exploit", ids=(), hook="", place="Somewhere"):
    return Candidate(quest_id="q", title=title, place_query=place, bubble_ids=list(ids), llm_role=role, hook=hook)


def test_an_exploit_with_no_ids_gets_the_favourites_its_text_is_about():
    c = cand("Explore Raohe Street Night Market", hook="Sample local snacks under the lanterns.")
    ids, added = fill_bubbles(c, FAV, PROBE, BUBBLES)
    assert ids == added and set(ids) == {"b_night_markets", "b_street_food"}


def test_the_models_ids_come_first_and_more_are_added_up_to_three():
    c = cand("Night market snacks after the temple", ids=["b_temples"], hook="Street food and incense at Longshan Temple.")
    ids, added = fill_bubbles(c, FAV, PROBE, BUBBLES)
    assert ids[0] == "b_temples" and set(ids) == FAV and len(ids) == 3 and set(added) == FAV - {"b_temples"}


def test_exploit_never_gets_a_probe_interest():
    c = cand("A morning at the Fine Arts Museum")
    assert fill_bubbles(c, FAV, PROBE, BUBBLES) == ([], [])  # nothing favourite to match: the verifier drops it


def test_matching_is_generous_on_purpose():  # "better too many than too few": half of an interest's words is enough
    ids, _ = fill_bubbles(cand("Museum night at the Fine Arts Museum"), FAV, PROBE, BUBBLES)
    assert ids == ["b_night_markets"]  # "night" is 1 of the 2 words of Night Markets (a known false positive)


def test_a_probe_keeps_exactly_one_probe_interest_and_may_add_favourites():
    c = cand("Hike to a hilltop temple", role="probe", hook="A short trail ends at a quiet shrine.")
    ids, added = fill_bubbles(c, FAV, PROBE, BUBBLES)
    assert ids[0] == "b_hiking" and sum(i in PROBE for i in ids) == 1 and "b_temples" in ids
    c = cand("Museum hike", role="probe", ids=["b_museum_days"])  # the model's probe is kept, the other is not added
    ids, _ = fill_bubbles(c, FAV, PROBE, BUBBLES)
    assert ids == ["b_museum_days"]


def test_invented_ids_are_not_kept_and_wildcards_carry_none():
    ids, _ = fill_bubbles(cand("Temple visit", ids=["b_made_up"]), FAV, PROBE, BUBBLES)
    assert ids == ["b_temples"]
    w = Candidate(quest_id="w", title="Night market", place_query="x", bubble_ids=["b_night_markets"], llm_role="wildcard",
                  new_tag="Puppet Theatre")
    assert fill_bubbles(w, FAV, PROBE, BUBBLES) == ([], [])


def test_aliases_count():
    b = dict(BUBBLES, b_night_markets=bub("b_night_markets", "Night Markets", aliases=["Evening Bazaars"]))
    ids, _ = fill_bubbles(cand("Evening bazaar crawl"), FAV, PROBE, b)
    assert ids == ["b_night_markets"]


# ---- through the board: the smoke run's failure (every id empty) no longer empties the board ----------------------------
class EmptyIdsLLM:
    def __init__(self):
        self.calls = []

    def call(self, call_type, variables, context=None):
        self.calls.append(call_type)
        fav = context["favourites"]
        probe = context["probes"]
        places = ["Taipei 101", "Longshan Temple", "National Palace Museum", "Shilin Night Market", "Dihua Street",
                  "Ximending", "Yongkang Street", "Huashan 1914 Creative Park", "Dadaocheng Wharf", "Bopiliao Old Street"]
        qs = []
        for i, b in enumerate(fav + fav[:2]):  # exploit quests whose TITLE names a favourite, but no ids
            qs.append(_q(f"{b['name']} at {places[i]}", places[i], "exploit"))
        for j, b in enumerate(probe + probe[:1]):
            qs.append(_q(f"Try {b['name']} near {places[5 + j]}", places[5 + j], "probe"))
        qs.append(_q("Puppets", places[8], "wildcard", "Puppet Theatre"))
        qs.append(_q("Calligraphy", places[9], "wildcard", "Calligraphy"))
        return LLMResult(QuestBatch.model_validate({"quests": qs}), True, call_type, "scripted", "v4")


def _q(title, place, role, new_tag=None):
    return {"title": title, "place_query": place, "neighborhood": "x", "used_bubble_ids": [], "role": role, "hook": "h", "angle": "", "source_ids": [],
            "indoor": True, "social_level": 1, "cost_tier": "free", "badge_motto": "m", "new_tag": new_tag}


def test_a_batch_with_every_id_empty_still_fills_the_board_without_a_retry(mock_env):
    llm = EmptyIdsLLM()
    ev = build_board(get_store(), llm=llm)
    assert llm.calls == ["quest_batch"]  # no retry needed
    assert len(ev.cards) == 6 and [c.role for c in ev.cards] == ["exploit"] * 3 + ["probe"] * 2 + ["wildcard"]
    assert all(c.candidate.bubble_ids and c.candidate.inferred_bubble_ids for c in ev.cards[:5])
    assert not [a for a in ev.audit if a["reason"] == "no interest matches this quest"]


def test_the_helper_accepts_probes_with_favourites_and_says_so():
    ctx = BoardContext({"b_a", "b_b"}, {"b_p", "b_q"}, {"b_a": "A", "b_b": "B", "b_p": "P", "b_q": "Q"})
    cs = [Candidate(quest_id=f"e{i}", title="t", place_query=f"p{i}", bubble_ids=["b_a"], llm_role="exploit") for i in range(3)]
    cs += [Candidate(quest_id="p1", title="t", place_query="x1", bubble_ids=["b_p", "b_a"], llm_role="probe"),
           Candidate(quest_id="p2", title="t", place_query="x2", bubble_ids=["b_p"], llm_role="probe"),
           Candidate(quest_id="p3", title="t", place_query="x3", bubble_ids=["b_q", "b_b"], llm_role="probe")]
    cards = select_exploit_probe(cs, None, None, np.random.default_rng(0), ctx)
    probes = [c for c in cards if c.role == "probe"]
    assert [c.candidate.quest_id for c in probes] == ["p1", "p3"]  # two DIFFERENT tested interests preferred
    assert probes[0].why == "Testing: P (with A)" and probes[1].why == "Testing: Q (with B)"


def test_the_prompt_states_the_rule_next_to_each_role():
    body = load_template("quest_batch")
    assert "MUST list 1 to 3 favourite ids" in body and "MUST contain exactly 1 probe id" in body
    # v9 (DECISIONS #110, amends #81 for the prompt): honest tags; code still adds the interests the text is about
    assert "ONLY these use used_bubble_ids = []" in body and "never tag a place with an interest just to fill a role" in body
    assert "{mobility}" in body and "Not a district" in body


def test_mood_words_do_not_tag_a_place_with_an_interest():
    """DECISIONS #108: "quiet" / "tranquil" in a hook made temples and museums "Quiet Cafés" in the live run."""
    bubbles = {**BUBBLES, "b_quiet_cafes": bub("b_quiet_cafes", "Quiet Cafés"), "b_scenic": bub("b_scenic", "Scenic Walks")}
    fav = FAV | {"b_quiet_cafes", "b_scenic"}
    c = cand("Quiet Reflection at the Confucius Temple", hook="A tranquil, scenic courtyard.", ids=["b_temples"])
    ids, added = fill_bubbles(c, fav, PROBE, bubbles)
    assert ids == ["b_temples"] and added == []
    ids, _ = fill_bubbles(cand("A slow coffee at a quiet café", place="Fong Da Coffee"), fav, PROBE, bubbles)
    assert ids == ["b_quiet_cafes"]  # the head word still matches
