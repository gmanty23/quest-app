"""The live learner run (scripts/live_learners.py) offline, in mock mode (--mock-ok): it must work before anyone spends money
on it. Plus its pure helpers: the simulated traveller, the mission checks and the promotion into the mock bank."""
from __future__ import annotations

import importlib.util
import json

import numpy as np

from app import config, state
from tests.conftest import REAL_DATA


def load():
    spec = importlib.util.spec_from_file_location("live_learners", config.BACKEND_DIR / "scripts" / "live_learners.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_run_works_in_mock_mode_for_several_learners(capsys, mock_env, tmp_path):
    real_usage = REAL_DATA / "llm_usage.jsonl"
    size = real_usage.stat().st_size if real_usage.exists() else 0
    mod = load()
    state.reset_store()
    config.get_settings.cache_clear()
    rc = mod.main(["--learners", "passthrough", "bandit", "fewshot", "chain_of_thoughts", "--boards", "2", "--harvest", "3",
                   "--mock-ok", "--harvest-dir", str(tmp_path)])
    assert rc == 0
    out = capsys.readouterr().out
    for section in ("## Summary", "## Learning signal", "## Mission checks", "## Calls by type", "## Every card"):
        assert section in out
    for name in ("passthrough", "bandit", "fewshot", "chain_of_thoughts"):
        assert f"| {name} | 2 (2) | 0 |" in out  # 2 boards, both full, no errors
    assert "fewshot_rank" in out and "cot_rank" in out
    assert (real_usage.stat().st_size if real_usage.exists() else 0) == size  # the real log is untouched in tests
    assert "sk-or" not in out
    files = list(tmp_path.glob("taipei-*.json"))
    assert len(files) == 1
    harvest = json.loads(files[0].read_text(encoding="utf-8"))["templates"]
    assert len(harvest) == 3 and len({t["place_query"] for t in harvest}) == 3
    assert all(t["main_mission"] and t["lore"] and t["_meta"]["learner"] for t in harvest)


def test_the_models_can_be_chosen_for_one_run(capsys, mock_env, tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-4o-mini")  # tracked: main() overwrites these, teardown undoes it
    monkeypatch.setenv("LLM_MISSION_MODEL", "openai/gpt-4.1")
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")  # tracked, so the value main() writes is undone at teardown
    mod = load()
    state.reset_store()
    config.get_settings.cache_clear()
    rc = mod.main(["--learners", "passthrough", "--boards", "1", "--harvest", "0", "--mock-ok", "--harvest-dir", str(tmp_path),
                   "--model", "test/cards-model", "--mission-model", "test/mission-model", "--reasoning", "medium"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "cards `test/cards-model`" in out and "full missions `test/mission-model`" in out
    assert "reasoning effort `medium`" in out and "(of which thinking)" in out
    config.get_settings.cache_clear()


def test_unknown_learner_and_real_mode_refusal(capsys, mock_env):
    mod = load()
    config.get_settings.cache_clear()
    assert mod.main(["--learners", "nope", "--mock-ok"]) == 2
    assert mod.main(["--no-write", "--learners", "passthrough"]) == 2
    assert "Refusing" in capsys.readouterr().out


def test_the_simulated_traveller():
    mod = load()
    assert mod.utility(["b_temples_shrines", "b_night_markets"]) == 0.0
    assert mod.utility([]) == 0.0
    rng = np.random.default_rng(0)
    assert mod.answer(["b_temples_shrines"], rng) == ("accept", None)
    assert mod.answer(["b_night_markets"], rng) == ("decline", "not_interested")
    assert mod.answer(["b_hiking_trails"], rng) is None  # indifferent: no answer
    a = [mod.answer(["b_museum_days"], np.random.default_rng(5)) for _ in range(3)]
    assert a == [a[0]] * 3  # seeded


def test_mission_checks():
    mod = load()
    pairs = mod.near_duplicates(["Morning Calm at Longshan Temple", "Morning Calm at Longshan Temples", "Night Bites"])
    assert len(pairs) == 1 and pairs[0][2] >= 0.8
    assert mod.repeated(["Taipei 101", "taipei 101", "Daan Park"]) == {"taipei 101": 2}
    assert mod.too_broad("臺北市") and mod.too_broad("Daan District") and mod.too_broad("大安區")
    assert not mod.too_broad("Museum of Contemporary Art Taipei") and not mod.too_broad(None)
    c = lambda place, ans=None: {"place": place, "place_query": place, "answer": ans}  # noqa: E731
    assert mod.repeats_after_answer([[c("A", "accept"), c("B")], [c("A"), c("B")]]) == ["A"]
    sig = mod.learning_signal([{"role": "exploit", "u": 1.0, "p": 0.8}, {"role": "probe", "u": -1.0, "p": 0.4},
                               {"role": "wildcard", "u": 0.0, "p": None}])
    assert sig == {"liked": 0.5, "disliked": 0.5, "p_liked": 0.8, "p_disliked": 0.4}


def _harvested(mod, bank, **kw):
    cand = {"title": "Lantern Light at Longshan", "place_query": "Longshan Temple", "neighborhood": "Wanhua", "indoor": False,
            "social_level": 2, "cost_tier": "free", "badge_motto": "Lit one", "hook": "h", "angle": "a", "lore": "A story [S1].",
            "main_mission": "Watch the evening prayers.", "subquests": ["one", "two"],
            "field_notes": [{"type": "SURVIVAL", "title": "Say thanks", "text": "t", "phrase_zh": "謝謝", "phrase_pinyin": "xièxie",
                             "phrase_en": "Thank you"}, {"type": "LORE", "title": "Old", "text": "t"}]}
    cand.update(kw)
    return mod.to_template(cand, ["Temples & Shrines"], bank, {"learner": "bandit", "date": "2026-11-23"})


def test_to_template_and_promote(tmp_path):
    mod = load()
    bank = json.loads((config.BACKEND_DIR / "tests" / "fixtures" / "mock_quests_taipei.json").read_text(encoding="utf-8"))
    t = _harvested(mod, bank)
    assert t["theme"] == "temples" and t["source"] == "live 2026-11-23"
    assert t["field_notes"][0]["phrase_local"] == "謝謝" and "phrase_local" not in t["field_notes"][1]
    city = config.load_city("taipei")
    assert mod.promote_checks(t, bank, city) is None
    assert "landmark" in mod.promote_checks(_harvested(mod, bank, place_query="Somewhere Unknown 123"), bank, city)
    assert "title" in mod.promote_checks(_harvested(mod, bank, title=bank["templates"][0]["title"]), bank, city)

    fixture = tmp_path / "bank.json"
    fixture.write_text(json.dumps(bank, ensure_ascii=False), encoding="utf-8")
    harvest = tmp_path / "h.json"
    harvest.write_text(json.dumps({"templates": [t, _harvested(mod, bank, place_query="Somewhere Unknown 123")]}), encoding="utf-8")
    lines = mod.promote(harvest, [0, 1], fixture=fixture)
    assert "added" in lines[0] and "skipped" in lines[1]
    new = json.loads(fixture.read_text(encoding="utf-8"))["templates"]
    assert len(new) == len(bank["templates"]) + 1 and "_meta" not in new[-1]
    assert new[-1]["lore"] == "A story."  # no dangling source markers in the mock bank


def test_mock_details_prefer_the_template_with_the_same_title(monkeypatch):
    """Two templates at one place (a harvested mission next to a hand-written one): the quest's own mission is used."""
    from app import mock_llm

    bank = json.loads((config.BACKEND_DIR / "tests" / "fixtures" / "mock_quests_taipei.json").read_text(encoding="utf-8"))
    first = bank["templates"][0]
    extra = dict(first, title="A Second Mission Here", main_mission="The second mission.", lore="Second story.")
    bank["templates"].append(extra)
    monkeypatch.setattr(mock_llm, "_bank", lambda city: bank)
    m = mock_llm.MockLLM()
    out = m._quest_details({"city": "taipei", "quest": {"quest_id": "q1", "place_query": first["place_query"], "title": extra["title"]}})
    assert out["main_mission"] == "The second mission." and out["lore"] == "Second story."
    out = m._quest_details({"city": "taipei", "quest": {"quest_id": "q2", "place_query": first["place_query"], "title": first["title"]}})
    assert out["main_mission"] == first["main_mission"]


def test_card_writing_checks():
    mod = load()
    assert mod.generic_title("Explore the National Palace Museum") and mod.generic_title("Visit Longshan Temple")
    assert not mod.generic_title("Find the scene from Yi Yi on the rooftop")
    assert mod.stock_phrases("Immerse yourself in this hidden gem!") == ["immerse yourself", "hidden gem", "!"]
    assert mod.stock_phrases("Order the oyster omelette at the corner stall.") == []


def test_the_specific_traveller_and_the_report_path(capsys, mock_env, tmp_path):
    mod = load()
    state.reset_store()
    config.get_settings.cache_clear()
    out = tmp_path / "r.md"
    rc = mod.main(["--learners", "bandit", "--boards", "2", "--harvest", "0", "--mock-ok", "--traveller", "specific",
                   "--out", str(out)])
    assert rc == 0
    text = capsys.readouterr().out
    assert "traveller `specific`" in text and "Edward Yang Films" in text and "Card writing" in text
    assert "edward_yang_films +1" in text  # its hidden tastes are the ones reported
    assert not out.exists()  # --mock-ok never writes


def test_a_live_run_keeps_its_geocode_lookups(tmp_path):
    """#116: the temp cache's new entries go back into the real cache; failed lookups were never cached, and an entry the
    real cache already holds under the current rules is kept as it is."""
    import importlib.util as _u

    from app.verifier import CACHE_VERSION

    spec = _u.spec_from_file_location("live_smoke", config.BACKEND_DIR / "scripts" / "live_smoke.py")
    smoke = _u.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    real = tmp_path / "real.json"
    run = tmp_path / "run"
    run.mkdir()
    hit = {"lat": 25.0, "lng": 121.5, "osm_name": "A", "broad": False, "provider": "photon", "v": CACHE_VERSION}
    real.write_text(json.dumps({"taipei|a": hit, "taipei|old": None}))
    (run / "geo_cache.json").write_text(json.dumps({
        "taipei|a": {**hit, "osm_name": "changed"},  # already known: untouched
        "taipei|b": {**hit, "osm_name": "B"},  # new
        "taipei|old": {"miss": True, "v": CACHE_VERSION},  # replaces an old-format miss
        "taipei|stale": {**hit, "v": CACHE_VERSION - 1},  # under older rules: not carried over
    }))
    assert smoke.keep_geo_cache(run, real) == 2
    out = json.loads(real.read_text())
    assert out["taipei|a"]["osm_name"] == "A" and out["taipei|b"]["osm_name"] == "B"
    assert out["taipei|old"] == {"miss": True, "v": CACHE_VERSION} and "taipei|stale" not in out
    assert smoke.keep_geo_cache(tmp_path / "nothing", real) == 0
