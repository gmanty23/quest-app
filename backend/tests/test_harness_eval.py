"""The M4 harness tests (scripts/harness_eval.py, DECISIONS #144) offline, in mock mode: build -> run -> report."""
from __future__ import annotations

import importlib.util
import json

import pytest

from app import config


@pytest.fixture
def mod(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("harness_eval", config.BACKEND_DIR / "scripts" / "harness_eval.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "OUT", tmp_path / "harness")
    monkeypatch.setattr(m, "REPORT", tmp_path / "REPORT.md")
    m.GEOCODER.clear()
    return m


def test_each_case_puts_exactly_its_interests_in_the_prompt(mod):
    from app.selection import select_prompt_bubbles

    for c in mod.CASES:
        pb = select_prompt_bubbles(mod.make_trip(c), 0)
        assert sorted(b.name for b in pb.favourites) == sorted(c["favourites"])
        assert sorted(b.name for b in pb.probes) == sorted(c["probes"])


def test_direct_prompt_is_told_today_s_rules(mod):
    h5 = next(c for c in mod.CASES if c["id"] == "h5")
    text = mod.today_text(h5, mod.make_trip(h5))
    assert "raining" in text and "Low social energy" in text
    h6 = next(c for c in mod.CASES if c["id"] == "h6")
    assert "1 km" in mod.today_text(h6, mod.make_trip(h6))


def test_violations_use_the_judge_not_the_writer(mod):
    h5 = next(c for c in mod.CASES if c["id"] == "h5")
    card = {"id": "c1", "tag_indoor": True, "found": True}
    assert mod.violations(h5, card, {"indoor": False, "social": 1, "cost": "free"}) == ["outdoor in rain"]
    assert mod.violations(h5, card, {"indoor": True, "social": 2, "cost": "free"}) == ["too social for battery"]
    h6 = next(c for c in mod.CASES if c["id"] == "h6")
    assert mod.violations(h6, {"found": True, "km": 3.2}, {"indoor": True, "social": 2, "cost": "free"}) == ["too far"]
    assert mod.violations(h6, {"found": False}, None) == []  # not on the map: no distance to check
    h7 = next(c for c in mod.CASES if c["id"] == "h7")
    assert mod.violations(h7, {}, {"indoor": True, "social": 2, "cost": "mid"}) == ["over budget"]


def test_kappa_and_keyword_baseline(mod):
    assert mod.kappa([(True, True), (False, False)]) == 1.0
    assert mod.kappa([(True, False), (False, True)]) < 0
    assert mod.keyword_label("it's raining") == ("S", "raining")
    assert mod.keyword_label("museums bore me") == ("T", None)


def test_build_run_report_end_to_end(mod):
    assert mod.main(["build"]) == 0
    cases = json.loads((mod.OUT / "cases.json").read_text())
    assert [c["id"] for c in cases] == [f"h{i}" for i in range(1, 9)]
    assert mod.main(["run", "--k", "1", "--dry-run"]) == 0
    assert mod.main(["run", "--k", "1"]) == 2  # mock mode needs --mock-ok
    assert mod.main(["run", "--k", "1", "--mock-ok"]) == 0
    boards = mod.load_boards(mod.OUT / "boards.jsonl")
    assert len(boards) == 8 * 3 and all(b["ok"] for b in boards)
    assert mod.main(["run", "--k", "1", "--mock-ok"]) == 0  # resumes: nothing left to do
    assert len(mod.load_boards(mod.OUT / "boards.jsonl")) == 24
    assert mod.main(["report"]) == 0
    text = mod.REPORT.read_text()
    assert "H1 / H2 results" in text and "H5: decline reasons" in text
    s = mod.score(cases, boards)
    # the code checks never show a too-far card on the tired-at-Beitou case (the mock geocoder knows every place)
    h6 = next(r for r in s["per_case"] if r["case"] == "h6" and r["set"] == "harness")
    assert "too far" not in h6["violations"]
    for f in ("harness_summary.csv", "harness_cases.csv", "decline_summary.csv"):
        assert (mod.OUT / f).exists()


def test_grounding_checks_every_shown_card(mod):
    assert mod.main(["build"]) == 0
    assert mod.main(["run", "--k", "1", "--mock-ok"]) == 0
    assert mod.main(["grounding"]) == 2  # mock mode needs --mock-ok
    assert mod.main(["grounding", "--mock-ok"]) == 0
    assert mod.main(["grounding", "--mock-ok"]) == 0  # resumes: nothing left to do
    rows = [json.loads(line) for line in (mod.OUT / "grounding.jsonl").read_text().splitlines()]
    assert len(rows) == 24
    g = mod.score_grounding(mod.OUT / "grounding.jsonl")
    assert g["harness"]["judged"] == g["harness"]["cards"] > 0
    assert mod.main(["report"]) == 0
    assert "## Grounding" in mod.REPORT.read_text()
