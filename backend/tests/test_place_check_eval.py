"""The M4 H3 place check (scripts/place_check_eval.py, DECISIONS #145) offline: labels, outcomes, report."""
from __future__ import annotations

import importlib.util

import pytest

from app import config


@pytest.fixture
def mod(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("place_check_eval", config.BACKEND_DIR / "scripts" / "place_check_eval.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "OUT", tmp_path / "pc")
    monkeypatch.setattr(m, "REPORT", tmp_path / "REPORT.md")
    return m


def test_every_truth_is_a_landmark_of_the_city_file(mod):
    names = set(mod.landmarks(config.load_city("taipei")))
    assert len(mod.ITEMS) == 52
    assert all(lm in names for _, _, kind, lm in mod.ITEMS if kind in ("real", "trap", "elsewhere"))
    assert len({q for q, *_ in mod.ITEMS}) == len(mod.ITEMS)


def test_outcomes(mod):
    lms = mod.landmarks(config.load_city("taipei"))
    lat, lng = lms["Longshan Temple"]
    row = lambda kind, lm, **app: {"kind": kind, "landmark": lm, "app": {"kept": True, "approx": False, "lat": lat, "lng": lng, **app}}
    assert mod.outcome(row("real", "Longshan Temple"), "app", lms) == "exact-right"
    assert mod.outcome(row("real", "Taipei 101"), "app", lms) == "exact-wrong"
    assert mod.outcome(row("trap", "Longshan Temple"), "app", lms) == "exact-wrong"  # landed on its look-alike
    assert mod.outcome(row("invented", None), "app", lms) == "exact-wrong"
    assert mod.outcome(row("invented", None, approx=True), "app", lms) == "approx"
    assert mod.outcome(row("broad", None, kept=False), "app", lms) == "dropped"
    assert mod.outcome(row("invented", None), "none", lms) == "kept-unchecked"


def test_mock_run_and_report(mod):
    rows = mod.run(log=lambda *a: None)
    assert len(rows) == 52
    text = mod.report({"geo_mock": True, "rows": rows}, before={"rows": rows})
    assert "GEO_MOCK: not results" in text and "Bug found by this test" in text
