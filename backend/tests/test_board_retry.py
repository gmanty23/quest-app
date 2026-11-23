"""Phase 2 P2: the board's targeted retry WITH FEEDBACK (quest_retry.v2)."""
from __future__ import annotations

from app.board import build_board, retry_variables, shortfall
from app.llm import LLMResult
from app.llm_schemas import QuestBatch
from app.models import Candidate
from app.state import get_store

GOOD_PLACES = ["Taipei 101", "Longshan Temple", "National Palace Museum", "Shilin Night Market", "Dihua Street",
               "Ximending", "Yongkang Street", "Huashan 1914 Creative Park", "Dadaocheng Wharf", "Bopiliao Old Street",
               "Xiahai City God Temple", "228 Peace Memorial Park", "Sun Yat-sen Memorial Hall"]


def quest(title, place, ids, role, social=1, new_tag=None):
    return {"title": title, "place_query": place, "neighborhood": "x", "used_bubble_ids": ids, "role": role,
            "hook": "h", "angle": "", "source_ids": [], "indoor": True, "social_level": social, "cost_tier": "free", "badge_motto": "m",
            "new_tag": new_tag}


class ScriptedLLM:
    """First batch: 2 of 5 exploit quests fail the checks (unknown place, too social). The retry returns what it is asked."""

    def __init__(self, retry_ok=True, good_wildcard=True):
        self.calls: list[tuple[str, dict, dict]] = []
        self.retry_ok = retry_ok
        self.good_wildcard = good_wildcard

    def call(self, call_type, variables, context=None):
        ctx = context or {}
        self.calls.append((call_type, variables, ctx))
        fav = [b["id"] for b in ctx.get("favourites", [])]
        probe = [b["id"] for b in ctx.get("probes", [])]
        if call_type == "quest_batch":
            qs = [quest("Fine one", GOOD_PLACES[0], [fav[0]], "exploit"),
                  quest("Fine two", GOOD_PLACES[1], [fav[1]], "exploit"),
                  quest("Lost city", "Atlantis Palace of Taipei", [fav[2]], "exploit"),
                  quest("Party time", GOOD_PLACES[2], [fav[0]], "exploit", social=3),
                  quest("Probe one", GOOD_PLACES[3], [probe[0]], "probe"),
                  quest("Probe two", GOOD_PLACES[4], [probe[1]], "probe"),
                  quest("Old news", GOOD_PLACES[10], [], "wildcard", new_tag="Night Markets"),  # not new: the traveller has it
                  quest("Puppets", GOOD_PLACES[11], [], "wildcard",
                        new_tag="Puppet Theatre" if self.good_wildcard else "Evening Street Markets")]  # a synonym
        elif call_type == "quest_retry":
            want = ctx["want"]
            qs = [quest(f"Retry {i}", GOOD_PLACES[5 + i], [fav[i % len(fav)]], "exploit") for i in range(want.get("exploit", 0))]
            qs += [quest("New idea", GOOD_PLACES[12], [], "wildcard", new_tag="Calligraphy") for _ in range(want.get("wildcard", 0))]
            if not self.retry_ok:
                qs = [quest("Lost again", "Nowhere Land", [fav[0]], "exploit")]
        else:
            raise AssertionError(call_type)
        return LLMResult(QuestBatch.model_validate({"quests": qs}), True, call_type, "scripted", "v1", 0.001)


def test_shortfall_counts_missing_roles():
    def c(role):
        return Candidate(quest_id=role + str(id(object())), title="t", place_query="p", bubble_ids=["b"], llm_role=role, main_mission="m")
    assert shortfall([c("exploit")] * 3 + [c("probe")] * 2 + [c("wildcard")]) == {}
    assert shortfall([c("exploit"), c("probe")]) == {"exploit": 2, "probe": 1, "wildcard": 1}


def test_retry_asks_only_for_the_missing_quests_and_says_why_the_others_were_dropped(mock_env):
    llm = ScriptedLLM()
    ev = build_board(get_store(), llm=llm)
    assert [c[0] for c in llm.calls] == ["quest_batch", "quest_retry"]
    _, v, ctx = llm.calls[1]
    assert ctx["want"] == {"exploit": 1}  # 2 exploit survived; 3 needed; probes were fine
    assert 'Exactly' not in v["wanted"] and '1 quest with role "exploit"' in v["wanted"] and "probe" not in v["wanted"]
    assert '"Lost city" at Atlantis Palace of Taipei (exploit): place not found' in v["dropped"]
    assert '"Party time"' in v["dropped"] and "social level 3 > battery 2" in v["dropped"]
    assert "map search" in v["fix_hints"] and "social battery" in v["fix_hints"]
    assert "atlantis palace of taipei" in v["do_not_reuse"]  # never ask for the same places again
    assert '"Old news" at' in v["dropped"] and "new_tag is not new" in v["dropped"]  # the bad wildcard is reported too
    assert len(ev.cards) == 6 and [c.role for c in ev.cards] == ["exploit"] * 3 + ["probe"] * 2 + ["wildcard"]
    assert ev.cards[-1].candidate.new_tag == "Puppet Theatre" and not ev.wildcard_note
    assert ev.retry == {"missing": {"exploit": 1}, "dropped": 3, "ok": True, "returned": 1}
    assert {a["attempt"] for a in ev.audit} == {1, 2} and all("role" in a for a in ev.audit)
    meta = get_store().state.board_meta
    assert meta["retry"]["missing"] == {"exploit": 1}


def test_no_retry_when_the_first_batch_fills_the_board(mock_env):
    from app.llm import LLMService

    ev = build_board(get_store(), llm=LLMService())  # the mock writes a full, valid batch
    assert ev.retry is None and {a["attempt"] for a in ev.audit} == {1}


def test_a_failed_retry_still_shows_what_survived_with_a_note(mock_env):
    ev = build_board(get_store(), llm=ScriptedLLM(retry_ok=False))
    assert len(ev.cards) == 5 and "Only 4 valid quests" in ev.note and ev.cards[-1].role == "wildcard"
    assert ev.retry["returned"] == 1 and ev.retry["ok"]


def test_retry_variables_render_in_the_template():
    from app.llm import load_template, placeholders, render

    audit = [{"status": "dropped", "title": "T", "place_query": "P", "role": "probe", "reason": "raining: outdoor quest"}]
    v = retry_variables(audit, {"probe": 2})
    assert "indoor" in v["fix_hints"] and '2 quests with role "probe"' in v["wanted"]
    base = {p: "x" for p in placeholders(load_template("quest_retry"))}
    text = render(load_template("quest_retry"), {**base, **v})
    assert '"T" at P (probe): raining: outdoor quest' in text and "{" not in text.replace("{city}", "")


def test_developer_mode_explains_the_retry_in_plain_words(mock_env):
    from fastapi.testclient import TestClient

    from app.explain import retry_sentence
    from app.main import app

    build_board(get_store(), llm=ScriptedLLM())
    p = TestClient(app).get("/dev/telemetry").json()["pipeline"]
    assert p["retry"] == ("Too few quests passed the checks, so the AI was asked again for 1 safe bet, "
                          "told why the others were removed (it wrote 1).")
    assert retry_sentence(None) == ""
    assert "2 tests" in retry_sentence({"missing": {"probe": 2}, "ok": True, "returned": 2})


def test_a_missing_wildcard_is_asked_for_alone_and_a_failed_one_leaves_five_cards(mock_env):
    llm = ScriptedLLM(good_wildcard=False)
    store = get_store()
    ev = build_board(store, llm=llm)
    _, v, ctx = llm.calls[1]
    assert ctx["want"] == {"exploit": 1, "wildcard": 1}  # both wildcards failed: 1 more is asked for in the same retry
    assert '1 quest with role "wildcard"' in v["wanted"] and "new_tag" in v["fix_hints"]
    assert ev.cards[-1].role == "wildcard" and ev.cards[-1].candidate.new_tag == "Calligraphy"

    llm = ScriptedLLM(good_wildcard=False, retry_ok=False)  # the retry does not help either
    ev = build_board(store, llm=llm)
    assert all(c.role != "wildcard" for c in ev.cards) and "no 'something new' card" in ev.wildcard_note


def test_role_words_are_stripped_from_titles():
    """Live run (23 Nov 2026): "Probe Rituals at Xingtian Temple", "Wildcard: Snap street art in Treasure Hill"."""
    from app.board import clean_title

    assert clean_title("Probe Rituals at Xingtian Temple") == "Rituals at Xingtian Temple"
    assert clean_title("Wildcard: Snap street art in Treasure Hill") == "Snap street art in Treasure Hill"
    assert clean_title("Probe the tunnels under Beitou") == "Probe the tunnels under Beitou"  # the verb, not a role label
    assert clean_title("PROBE: Sip oolong in Maokong") == "Sip oolong in Maokong"
    assert clean_title("Wildcard quest: climb Maokong") == "Climb Maokong"
    assert clean_title("Probing the past at Bopiliao") == "Probing the past at Bopiliao"  # only the role word itself
    assert clean_title("Find the dragon pillars") == "Find the dragon pillars"
