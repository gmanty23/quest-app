"""The learner-trials harness (eval/, task T8, DECISIONS #137): assets, simulation, metrics, stats, verdict, resume, cache.
Always offline (mock)."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from eval import ASSETS  # noqa: E402
from eval import metrics as M  # noqa: E402
from eval import stats as S  # noqa: E402
from eval import store, verdict as V  # noqa: E402
from eval.runner import ORACLE, Condition, run_episode  # noqa: E402
from eval.sim import catalogue, pool, population  # noqa: E402
from eval.sim.traveller import Traveller, answer, draws, signal_y  # noqa: E402
from eval.trials import CONDITIONS, PROFILES, units  # noqa: E402


@pytest.fixture(scope="module")
def cat():
    return catalogue.load("taipei")


@pytest.fixture(scope="module")
def pop():
    return population.load("test", "taipei")


def one(pop, stratum):
    return next(t for t in pop if t.stratum == stratum)


# ---- assets ---------------------------------------------------------------------------------------------------------
def test_catalogue_meets_its_design_rules(cat):
    assert catalogue.check_catalogue(cat) == []
    assert len(cat.interests) == 16 and len(cat.quests) >= 160


def test_check_catalogue_finds_broken_rules(cat):
    data = json.loads((ASSETS / "catalogue_taipei.json").read_text())
    data["quests"].append(dict(data["quests"][0]))  # duplicate id, title and place
    data["quests"].append({**data["quests"][1], "id": "zz", "title": "New", "themes": ["th_nope"]})
    problems = catalogue.check_catalogue(catalogue.parse(data))
    assert any("used 2 times" in p for p in problems) and any("unknown interests" in p for p in problems)


def test_committed_populations_are_up_to_date(cat):
    for name in ("test", "tune"):
        built = population.build(cat, name)
        saved = json.loads((ASSETS / f"population_{name}_taipei.json").read_text())
        assert saved == json.loads(json.dumps(built)), f"run python eval/build_assets.py ({name} is stale)"


def test_population_shape(pop):
    strata = {s: sum(t.stratum == s for t in pop) for s in {t.stratum for t in pop}}
    assert strata == {"A": 1, "B": 1, "C": 1, "D": 1, "E": 1, "mc_typical": 200, "mc_drift": 100, "mc_conj": 50}
    for t in pop:
        assert set(t.secret) <= set(t.suggested) and not set(t.typed) & set(t.suggested)
        if t.stratum == "mc_typical":
            assert 1 <= len(t.secret) <= 2 and all(t.theta[s] >= 1.4 for s in t.secret)


def test_actors_are_valid(cat):
    from eval.trials import actor

    assert actor.check_actors(cat) == []


# ---- traveller ---------------------------------------------------------------------------------------------------------
def test_answer_model_matches_p_star():
    t = Traveller(id="x", stratum="t", theta={"a": 1.0, "b": -1.0}, typed=["a"], suggested=["b"], b=-0.5, s=0.0, m=0.0)
    assert t.p_star(["a"]) == pytest.approx(1 / (1 + math.exp(-1.5)))
    assert t.p_star(["a", "b"]) == pytest.approx(1 / (1 + math.exp(0.5)))
    acc = [answer(t, ["a"], r, 0, f"q{i}") == ("accept", None) for r in range(1, 41) for i in range(50)]
    assert np.mean(acc) == pytest.approx(t.p_star(["a"]), abs=0.03)


def test_situational_and_missing_answers_and_their_signal():
    t = Traveller(id="x", stratum="t", theta={"a": 2.0}, typed=["a"], suggested=[], s=1.0)
    kind, reason = answer(t, ["a"], 1, 0, "q1")
    assert kind == "decline" and reason in ("tired", "raining", "too_far") and signal_y(kind, reason) is None
    assert answer(t.with_(s=0.0, m=1.0), ["a"], 1, 0, "q1") is None
    assert signal_y("accept", None) == 1.0 and signal_y("decline", "not_interested") == 0.0


def test_draws_are_common_random_numbers():
    assert np.array_equal(draws("t1", 3, 5, "q9"), draws("t1", 3, 5, "q9"))
    assert not np.array_equal(draws("t1", 3, 5, "q9"), draws("t1", 3, 6, "q9"))


def test_drift_and_conjunctive_taste():
    t = Traveller(id="x", stratum="t", theta={"a": 2.0, "b": -0.5, "c": -0.5}, typed=["a"], suggested=["b"],
                  drift_round=5, theta2={"a": 0.0, "b": 2.0, "c": -0.5}, conj=[["b", "c"]], conj_bonus=3.0)
    assert t.p_star(["a"], 4) > 0.9 and t.p_star(["a"], 5) < 0.5
    assert t.p_star(["c"], 1) < 0.3 and t.p_star(["b", "c"], 1) > 0.8


# ---- candidate generator -----------------------------------------------------------------------------------------------
def test_generator_roles_and_determinism(cat):
    favs, probes = ["th_temples", "th_tea", "th_history"], ["th_hot_springs", "th_cafes"]
    a = pool.generate(cat, favs, probes, "t1", 0, 3, set())
    b = pool.generate(cat, favs, probes, "t1", 0, 3, set())
    assert [c.model_dump() for c in a] == [c.model_dump() for c in b]
    assert len(a) == 10 and len({pool.base_id(c.quest_id) for c in a}) == 10
    for c in a:
        if c.llm_role == "exploit":
            assert set(c.bubble_ids) <= set(favs)
        else:
            assert sum(x in probes for x in c.bubble_ids) == 1 and set(c.bubble_ids) <= set(favs) | set(probes)
    blocked = {pool.base_id(c.quest_id) for c in a}
    assert not blocked & {pool.base_id(c.quest_id) for c in pool.generate(cat, favs, probes, "t1", 0, 3, blocked)}


# ---- episodes ------------------------------------------------------------------------------------------------------
def test_same_seed_same_record(cat, pop):
    t = one(pop, "A")
    r1 = run_episode(cat, "al_thompson", t, 2, Condition("c", rounds=8))
    r2 = run_episode(cat, "al_thompson", t, 2, Condition("c", rounds=8))
    for r in r1["rounds"] + r2["rounds"]:
        r.pop("lat")
    assert r1 == r2


def test_oracle_beats_random_and_bandit_learns(cat, pop):
    ts = [t for t in pop if t.stratum == "mc_typical"][:15]
    hit = {lr: np.mean([M.hit_rate(run_episode(cat, lr, t, 0, CONDITIONS["clean"])) for t in ts])
           for lr in (ORACLE, "bandit", "random")}
    assert hit[ORACLE] > hit["bandit"] > hit["random"] + 0.05


def test_passthrough_leaves_theta_unchanged(cat, pop):
    t = one(pop, "B")
    rec = run_episode(cat, "passthrough", t, 0, Condition("c", rounds=6))
    start = {b: (0.8 if b in t.typed else 0.0) for b in rec["theta_end"]}
    assert rec["theta_end"] == pytest.approx(start)


def test_situational_declines_never_move_taste(cat, pop):
    for lr in ("bandit", "al_entropy", "al_thompson"):
        rec = run_episode(cat, lr, one(pop, "A"), 0, CONDITIONS["storm"])
        assert rec["situational_n"] > 10 and rec["situational_dtheta"] == 0.0


def test_mirror_of_the_oracle_is_the_truth(cat, pop):
    rec = run_episode(cat, ORACLE, one(pop, "A"), 0, Condition("c", rounds=3))
    assert M.mirror_tau(rec) == pytest.approx(1.0)


# ---- metrics -------------------------------------------------------------------------------------------------------
def _row(r, ex_acc, ex_ans, ex_pstar=0.0, **kw):
    base = {"r": r, "ex_n": 3, "ex_acc": ex_acc, "ex_ans": ex_ans, "pr_n": 2, "pr_acc": 0, "pr_ans": 0, "pr_waste": 0,
            "ex_pstar": ex_pstar, "brier": 0.0, "logloss": 0.0, "n_cal": 0, "themes": [], "ndcg": None, "cost": 0.0,
            "lat": 0.0, "scored": True, "explained": False}
    return {**base, **kw}


def test_hit_rate_regret_and_recovery_by_hand():
    rec = {"rounds": [_row(r, 3 if r < 12 or r >= 15 else 0, 3, ex_pstar=1.0) for r in range(1, 31)], "drift_round": 12}
    assert M.hit_rate(rec) == pytest.approx((6 * 3 + 16 * 3) / (25 * 3))
    assert M.cold_start(rec) == 1.0
    oracle = {"rounds": [_row(r, 3, 3, ex_pstar=2.5) for r in range(1, 31)]}
    assert M.regret(rec, oracle) == pytest.approx(30 * 1.5)
    assert M.recovery_time(rec) == 3.0  # rounds 15-17 are back to 100 %


def test_discovery_and_kendall():
    rec = {"rounds": [{}] * 25, "secret": ["a", "b"], "secret_accept": {"b": 7}, "secret_active": {}}
    assert M.discovery_round(rec) == 7.0 and M.discovered_by(rec, 5) == 0.0 and M.promotion_round(rec) == 26.0
    assert M.discovery_round({**rec, "secret": []}) is None
    assert M.kendall_tau([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert M.kendall_tau([0.5] * 4, [1, 2, 3, 4]) == 0.0


# ---- stats + verdict ---------------------------------------------------------------------------------------------------
def test_holm_and_ci_and_pwin():
    assert S.holm({"a": 0.01, "b": 0.04, "c": 0.03}) == pytest.approx({"a": 0.03, "b": 0.06, "c": 0.06})
    m, lo, hi = S.mean_ci([1.0, 2.0, 3.0, 4.0])
    assert m == 2.5 and lo < m < hi
    pw = S.p_win({"x": {"L1": 90, "L2": 90}, "y": {"L1": 10, "L2": 10}}, {"L1": 1, "L2": 1}, draws=500)
    assert pw == {"x": 1.0, "y": 0.0}


def test_scaled_score_works_both_directions():
    assert V.scaled({"t": 0.8}, {"t": 0.6}, {"t": 1.0})[0] == pytest.approx(50.0)
    assert V.scaled({"t": 4.0}, {"t": 6.0}, {"t": 2.0})[0] == pytest.approx(50.0)  # lower is better
    assert V.scaled({"t": 9.0}, {"t": 6.0}, {"t": 2.0})[0] == 0.0  # clipped


def test_verdict_two_stages_and_mock_handling():
    T = {"L1": {"bandit": {"score": 80}, "al_none": {"score": 60}, "random": {"score": 0}, "fewshot": {"score": 90}},
         "L6": {"bandit": {"score": 0, "mock": True}, "al_none": {"score": 100, "mock": True}},
         "P": {"bandit": {"score": 100, "cost": 0.0}, "al_none": {"score": 100, "cost": 0.0}, "random": {"score": 100},
               "fewshot": {"score": 50, "mock": True, "cost": 0.0}}}
    v = V.verdict(T, {"weights": {"L1": 1, "L6": 1, "P": 1}})
    assert v["stage"] == "qualifiers" and v["winner"] == "bandit" and "fewshot" in v["mock"]
    assert set(v["dropped_mock"]["L6"]) == {"bandit", "al_none"}
    T["L6"] = {"bandit": {"score": 0}, "al_none": {"score": 100}}
    v = V.verdict(T, {"weights": {"L1": 1, "L6": 1, "P": 1}})
    assert v["stage"] == "finals" and v["ranking"] == ["al_none", "bandit"]


# ---- resume + cache ------------------------------------------------------------------------------------------------
def test_resume_gives_the_same_records_as_an_uninterrupted_run(cat, pop, tmp_path):
    us = [("clean", lr, t.id, 0) for t in pop[:3] for lr in ("bandit", "random")]
    trav = {t.id: t for t in pop}
    short = Condition("clean", rounds=4)

    def play(run, todo):
        for u in todo:
            rec = run_episode(cat, u[1], trav[u[2]], u[3], short)
            for r in rec["rounds"]:
                r["lat"] = 0.0
            run.append(rec)
        run.close()

    full = store.Run("full", tmp_path)
    full.init({"profile": "t"})
    play(full, us)
    part = store.Run("part", tmp_path)
    part.init({"profile": "t"})
    play(part, us[:2])
    with (part.units_dir / "clean.jsonl").open("a") as f:
        f.write('{"condition": "clean", "learner": "torn')  # killed mid-write
    assert part.init({"profile": "t"}) == "resume"
    done = part.done_keys()
    assert len(done) == 2
    play(part, [u for u in us if store.unit_key(*u) not in done])
    key = lambda r: store.unit_key(r["condition"], r["learner"], r["traveller"], r["seed"])  # noqa: E731
    assert sorted(part.records(), key=key) == sorted(full.records(), key=key)
    with pytest.raises(SystemExit):
        store.Run("part", tmp_path).init({"profile": "other"})


def test_cache_makes_a_repeated_call_free(tmp_path):
    from types import SimpleNamespace

    from app.llm import LLMResult
    from app.llm_schemas import RankerScores
    from eval import llm_cache

    calls = []

    class Fake:
        s = SimpleNamespace(llm_mock=False, llm_model="m")

        def call(self, call_type, variables, context=None):
            calls.append(call_type)
            return LLMResult(output=RankerScores(scores=[]), ok=True, call_type=call_type, model="m", prompt_version="v2",
                             cost_usd=0.01)

    llm_cache.install(tmp_path / "c.sqlite", cls=Fake)
    first = Fake().call("fewshot_rank", {"a": "1"})
    second = Fake().call("fewshot_rank", {"a": "1"})
    llm_cache.set_repeat(1)
    third = Fake().call("fewshot_rank", {"a": "1"})
    llm_cache.set_repeat(0)
    assert (first.cost_usd, second.cost_usd, third.cost_usd) == (0.01, 0.0, 0.01) and len(calls) == 2


# ---- profiles, L6, L9 --------------------------------------------------------------------------------------------------
def test_profile_units_keep_ai_learners_on_the_archetypes():
    test = {"A": ["A_x"], "D": ["D_x"], "mc_typical": ["mc1", "mc2"], "mc_drift": ["dr1"]}
    us = units(PROFILES["full"], test, {"mc_typical": ["t1"], "mc_drift": ["t2"]}, ["bandit", "fewshot"])
    ai = [u for u in us if u[1] == "fewshot"]
    assert ai and all(u[2] in ("A_x", "D_x") and u[3] in (0, 1, 2) and u[0] in ("clean", "drift", "noise_0.2", "storm")
                      for u in ai)
    assert not [u for u in us if u[0].startswith("adapt_") and u[1] == "fewshot"]


def test_mock_actor_and_stability_run(cat, tmp_path):
    from eval.trials import actor, stability

    a = actor.load_actors()[0]
    log: list = []
    rec = run_episode(cat, "bandit", actor.as_traveller(a), 0, Condition("actor", rounds=3, s=0.0, m=0.0),
                      board_answers=actor.make_answerer(a, cat, 0, log))
    assert log and M.actor_fit(rec) is not None
    board = stability.load_boards("taipei")[0]
    scores, top = stability.score_board(board, "fewshot", "taipei")
    assert scores and len(top) <= 3


# ---- money safety for the real runs (eval/budget.py, parallel AI episodes) -----------------------------------------------
def test_parallel_identical_calls_are_paid_once(tmp_path):
    import threading
    import time
    from types import SimpleNamespace

    from app.llm import LLMResult
    from app.llm_schemas import RankerScores
    from eval import llm_cache

    calls = []

    class Slow:
        s = SimpleNamespace(llm_mock=False, llm_model="m")

        def call(self, call_type, variables, context=None):
            calls.append(1)
            time.sleep(0.05)
            return LLMResult(output=RankerScores(scores=[]), ok=True, call_type=call_type, model="m", prompt_version="v2",
                             cost_usd=0.01)

    llm_cache.install(tmp_path / "c.sqlite", cls=Slow)
    out = []
    ts = [threading.Thread(target=lambda: out.append(Slow().call("fewshot_rank", {"x": "same"}).cost_usd)) for _ in range(6)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(calls) == 1 and sorted(out) == [0.0] * 5 + [0.01]


def test_meter_is_per_thread_and_counts_failures():
    import threading

    from eval.llm_cache import Meter

    m = Meter()
    m.add(0.5, ok=True)
    seen = []
    t = threading.Thread(target=lambda: (m.add(0.2, ok=False), seen.append(m.usd)))
    t.start()
    t.join()
    assert m.usd == 0.5 and seen == [0.2] and m.total_usd == pytest.approx(0.7) and (m.calls, m.fails) == (2, 1)


def test_gate_counts_spend_and_work_in_flight(tmp_path):
    from eval import budget

    usage = tmp_path / "usage.jsonl"
    usage.write_text(json.dumps({"cost_usd": 18.0}) + "\n")
    g = budget.Gate(20.0, usage)
    assert g.reserve(1.5) and not g.reserve(1.0)  # 18 + 1.5 in flight + 1.0 > 20
    g.release(1.5)
    assert g.reserve(1.0) and budget.spent(usage) == 18.0 and budget.spent(tmp_path / "none.jsonl") == 0.0


def test_failure_gate():
    from types import SimpleNamespace

    from eval import budget

    assert budget.failing(SimpleNamespace(calls=10, fails=9)) is None  # too few calls to judge
    assert budget.failing(SimpleNamespace(calls=40, fails=3)) is None
    assert "failed" in budget.failing(SimpleNamespace(calls=40, fails=6))


def test_real_env_uses_the_trials_usage_file_and_cap(monkeypatch):
    from eval import budget
    from eval.run import setup_env

    for k in ("LLM_MOCK", "LLM_USAGE_PATH", "LLM_BUDGET_USD", "GEO_MOCK"):
        monkeypatch.setenv(k, "unset")
    setup_env(True, None, 17.5)
    import os

    assert os.environ["LLM_MOCK"] == "0" and os.environ["LLM_USAGE_PATH"] == str(budget.TRIALS_USAGE)
    assert os.environ["LLM_BUDGET_USD"] == "17.5" and os.environ["GEO_MOCK"] == "1"


def test_new_learners_are_in_the_trials():
    from eval.trials import AI_LEARNERS, BANDIT_FAMILY, RANKED

    assert "fusion" in AI_LEARNERS and "bandit_pairs" in BANDIT_FAMILY and {"fusion", "bandit_pairs"} <= set(RANKED)


def test_l6_uses_anchors_and_refuses_an_inverted_scale():
    from eval.runner import ORACLE

    def recs(lr, acc):  # one actor episode per (actor, seed) with a given exploit accept share on boards 4-10
        rows = [{"r": r, "ex_n": 3, "ex_ans": 3, "ex_acc": acc if r >= 4 else 0, "fit_sum": 3.0, "fit_n": 1}
                for r in range(1, 11)]
        return [{"condition": "actor", "learner": lr, "traveller": f"a{i}", "seed": 0, "rounds": rows} for i in range(4)]

    ok = recs("random", 1) + recs(ORACLE, 3) + recs("bandit", 2)
    T = V.trial_tables([], ok, [])
    assert T["L6"]["bandit"]["score"] == pytest.approx(50.0) and T["L6"]["random"]["anchor"]
    bad = recs("random", 3) + recs(ORACLE, 1) + recs("bandit", 2)
    T = V.trial_tables([], bad, [])
    assert T["L6"]["bandit"]["score"] is None and T["L6"]["bandit"]["scale"].startswith("INVALID")


def test_same_trips_check_compares_on_the_ai_subset():
    def ep(lr, tid, seed, acc, mock=False):
        rows = [{"r": r, "ex_n": 3, "ex_ans": 3, "ex_acc": acc} for r in range(1, 26)]
        return {"condition": "clean", "learner": lr, "traveller": tid, "seed": seed, "rounds": rows, "mock": mock}

    recs = [ep("fusion", f"A{i}", s, 3) for i in range(3) for s in range(2)]
    recs += [ep("bandit", f"A{i}", s, 2) for i in range(3) for s in range(2)]
    recs += [ep("bandit", f"mc{i}", 0, 0) for i in range(20)]  # outside the AI subset: ignored here
    out = V.subset_check(recs, "fusion")
    assert out["n"] == 6 and out["conditions"]["clean"]["bandit"] == pytest.approx(2 / 3)
    assert "bandit" in out["paired"]
    assert V.subset_check([ep("fusion", "A0", 0, 3, mock=True)], "fusion") == {}


# ---- additions of DECISIONS #143 ------------------------------------------------------------------------------------
def test_regret_is_per_three_exploit_cards():
    """A board with a 4th (filler) exploit card must not look better than the oracle's 3 (the 9 Dec negative regret)."""
    rec = {"rounds": [_row(r, 3, 4, ex_pstar=4 * 0.8, ex_n=4) for r in range(1, 6)]}
    oracle = {"rounds": [_row(r, 3, 3, ex_pstar=3 * 0.9) for r in range(1, 6)]}
    assert M.exploit_quality(rec["rounds"][0]) == pytest.approx(2.4)
    assert M.regret(rec, oracle) == pytest.approx(5 * (2.7 - 2.4))  # the old raw sum gave 5 × (2.7 − 3.2) < 0


def test_ece_by_hand():
    rec = {"cal_bins_n": [0] * 8 + [10, 0], "cal_bins_y": [0] * 8 + [5, 0], "cal_bins_p": [0.0] * 8 + [8.5, 0.0]}
    e, n = M.ece([rec])
    assert n == 10 and e == pytest.approx(abs(0.85 - 0.5))
    old = {k: v for k, v in rec.items() if k != "cal_bins_p"}  # earlier runs: bin centre
    assert M.ece([old])[0] == pytest.approx(abs(0.85 - 0.5))


def test_split_ablation_lets_situational_declines_move_taste(cat, pop):
    t = one(pop, "A")
    on = run_episode(cat, "bandit", t, 0, CONDITIONS["storm"])
    off = run_episode(cat, "bandit", t, 0, CONDITIONS["storm_nosplit"])
    assert on["situational_n"] > 10 and on["situational_dtheta"] == 0.0
    assert off["situational_n"] > 10 and off["situational_dtheta"] > 0.0
    # the metrics still use the true signal: situational declines are not counted as answered taste declines
    first_on, first_off = on["rounds"][0], off["rounds"][0]
    assert (first_on["ex_ans"], first_on["ex_acc"]) == (first_off["ex_ans"], first_off["ex_acc"])
    out = V.split_ablation([{**on, "condition": "storm"}, {**off, "condition": "storm_nosplit"}])
    assert out["bandit"]["dtheta_split"] == 0.0 and out["bandit"]["dtheta_nosplit"] > 0.0


def test_ai_learners_can_add_monte_carlo_travellers():
    from dataclasses import replace

    from eval.trials import ai_extra

    strata = {"A": ["A_niche"], "mc_typical": ["mc000", "mc001", "mc002"], "mc_drift": ["dr000", "dr001"]}
    assert ai_extra(["A_niche", "mc000", "mc001", "mc002"], strata, 2) == ["mc000", "mc001"]
    assert ai_extra(["A_niche", "mc000"], strata, 0) == []
    prof = replace(PROFILES["smoke"], ai_mc=2, conditions=["clean"])
    us = units(prof, strata, {}, ["fusion", "bandit"])
    fusion = {u[2] for u in us if u[1] == "fusion"}
    assert fusion == {"A_niche", "mc000", "mc001"}


def test_power_check_pairs_every_trip_of_the_learner():
    def ep(lr, tid, seed, acc):
        rows = [{"r": r, "ex_n": 3, "ex_ans": 3, "ex_acc": acc} for r in range(1, 26)]
        return {"condition": "clean", "learner": lr, "traveller": tid, "seed": seed, "rounds": rows, "stratum": "x"}

    recs = [ep("fusion", f"mc{i}", 0, 3) for i in range(8)] + [ep("bandit", f"mc{i}", 0, 2) for i in range(8)]
    recs += [ep("bandit", f"mc{i}", 1, 0) for i in range(8)]  # a seed fusion did not play: ignored
    out = V.power_check(recs, "fusion")
    assert out["n"] == 8 and out["means"]["bandit"] == pytest.approx(2 / 3)
    assert out["diff"]["bandit"] == pytest.approx(1 / 3) and out["paired"]["bandit"]["n"] == 8


def test_direct_prompt_shows_the_whole_history_and_situational_declines():
    from app.models import Bubble, Trip
    from learners.base import Feedback, History
    from learners.direct import SITUATIONAL_LABEL, build_prompt

    cands = [pool.to_candidate(q, 1, "exploit", list(q.themes)) for q in catalogue.load("taipei").quests[:8]]
    bubbles = {"th_tea": Bubble(id="th_tea", name="Tea", theta=0.8, status="active", origin="user_explicit")}
    trip = Trip(trip_id="t", city="taipei", bubbles=bubbles, learner="llm_direct")
    past = [(cands[i], Feedback(cands[i].quest_id, list(cands[i].bubble_ids), "accept" if i % 2 else "decline",
                                (1.0 if i % 2 else 0.0) if i != 4 else None)) for i in range(7)]
    hist = History(bubbles=bubbles, trip=trip, past=past, rng=np.random.default_rng(0), favourite_ids={"th_tea"},
                   probe_ids=set(), sink=None)
    variables, context, alias = build_prompt(cands, hist)
    lines = variables["history"].splitlines()
    assert len(lines) == 7 and SITUATIONAL_LABEL in lines[4]  # every answer, no retrieval cap; situational labelled
    assert variables["interests"] == "Tea | likes" and "strength" not in variables["interests"]
    assert len(context["examples"]) == 6 and sorted(alias.values()) == sorted(c.quest_id for c in cands)
