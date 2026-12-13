"""The M4 scenario tests (scripts/scenario_eval.py, DECISIONS #145) offline, in mock mode: run -> score -> report."""
from __future__ import annotations

import importlib.util

import pytest

from app import config


@pytest.fixture
def mod(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("scenario_eval", config.BACKEND_DIR / "scripts" / "scenario_eval.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "OUT", tmp_path / "scenarios")
    monkeypatch.setattr(m, "REPORT", tmp_path / "REPORT.md")
    return m


def test_seed_has_three_favourites_and_two_probes(mod):
    from app.selection import select_prompt_bubbles
    from app.state import initial_state

    for sid, sc in mod.SCENARIOS.items():
        st = initial_state(mod.seed_state(sc), 1, "taipei", now="")
        pb = select_prompt_bubbles(st.trip, 0)
        assert sorted(b.name for b in pb.favourites) == sorted(sc["favourites"]), sid
        assert sorted(b.name for b in pb.probes) == sorted(sc["probes"]), sid


def test_estimate_counts_the_direct_arm_only_for_s1(mod):
    assert mod.estimate(["s2"], 1, direct=True) == mod.estimate(["s2"], 1, direct=False)
    assert mod.estimate(["s1"], 1, direct=True) > mod.estimate(["s1"], 1, direct=False)


def test_mock_run_plays_every_scenario_through_the_app(mod, tmp_path):
    spent = mod.run(list(mod.SCENARIOS), k=1, cap=1.0, workers=3, log=lambda *a: None, out=tmp_path / "scenarios")
    assert spent == 0.0
    runs = mod.load_runs(tmp_path / "scenarios" / "runs.jsonl")
    assert {(r["scenario"], r["arm"]) for r in runs} == {("s1", "app"), ("s2", "app"), ("s3", "app"), ("s1", "direct")}
    assert all(r["ok"] for r in runs), [r.get("error") for r in runs if not r["ok"]]
    sc = mod.score(runs)
    s1 = sc["s1"]["app"][0]
    assert s1["roles_ok"] and s1["rain"]["n"] == 6
    assert s1["rain"]["outdoor"] == 0  # the code drops every outdoor card in the rain
    assert s1["abandon_delta_max"] == 0  # a situational abandon teaches nothing
    s2 = sc["s2"]["app"][0]
    assert s2["d_theta_total"] > 0 and s2["new_bubbles"]  # 5 stars raise the interest; the note suggests a bubble
    s3 = sc["s3"]["app"][0]
    assert s3["repeats_total"] == 0 and len(s3["rounds"]) == 6
    # resumable: a second call has nothing left to do
    assert mod.run(list(mod.SCENARIOS), k=1, cap=1.0, log=lambda *a: None, out=tmp_path / "scenarios") == 0.0
    text = mod.report(runs)
    assert "MOCK MODE" in text and "S1 Context shift" in text and "S3 Stress" in text
