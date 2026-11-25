"""The idea-finder A/B (scripts/idea_ab.py, DECISIONS #130) offline, in mock mode: build -> run -> page -> score."""
from __future__ import annotations

import csv
import importlib.util
import json

import pytest

from app import config


@pytest.fixture
def mod(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("idea_ab", config.BACKEND_DIR / "scripts" / "idea_ab.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "REPORT", tmp_path / "REPORT.md")
    return m


def test_each_traveller_puts_exactly_its_interests_in_the_prompt(mod):
    from app.selection import select_prompt_bubbles

    for t in mod.TRAVELLERS:
        pb = select_prompt_bubbles(mod.make_trip(t), 0)
        assert sorted(b.name for b in pb.favourites) == sorted(t["favourites"])
        assert sorted(b.name for b in pb.probes) == sorted(t["probes"])


def test_build_run_page_score_end_to_end(mod, tmp_path):
    out = tmp_path / "ab"
    assert mod.main(["build", "--out-dir", str(out)]) == 0
    prompts = json.loads((out / "prompts.json").read_text())
    assert [q["id"] for q in prompts] == ["q1", "q2", "q3", "q4", "q5"]
    assert "Edward Yang films" in prompts[1]["variables"]["favourites"] and "Natural wine" in prompts[2]["variables"]["probes"]

    assert mod.main(["run", "--dry-run", "--out-dir", str(out)]) == 0
    assert mod.main(["run", "--out-dir", str(out)]) == 2  # mock mode needs --mock-ok
    assert mod.main(["run", "--mock-ok", "--out-dir", str(out), "--models", "m/one", "m/two"]) == 0
    rows = json.loads((out / "ideas.json").read_text())
    assert len(rows) == 10 and all(r["ok"] and r["ideas"] for r in rows)
    assert all(i["role"] in ("exploit", "probe") for r in rows for i in r["ideas"])  # no wildcards shown
    assert {"kept", "headline", "generic_title", "cites", "interests"} <= set(rows[0]["ideas"][0])

    assert mod.main(["page", "--out-dir", str(out)]) == 0
    data = json.loads((out / "data.json").read_text())
    q = data["questions"][0]
    assert set(q["lists"]) == set(q["reveal"]) == {"A", "B"}
    assert {v["model"] for v in q["reveal"].values()} == {"m/one", "m/two"}
    assert "Idea Taste Test" in (out / "rate.html").read_text()

    key = json.loads((out / "key.json").read_text())
    fav_label = next(lbl for lbl, m in key["q1"].items() if m == "m/two")
    db = {"u_rater": {"choices": {"q1": {"fav": fav_label, "seen": ["A", "B"], "boring": {"A": True},
                                         "stars": {fav_label: {"original": 5}}, "notes": {"A": "all famous sights"}},
                                  "q2": {"fav": None, "seen": ["A", "B"]}}}}
    (out / "ratings.json").write_text(json.dumps(db))
    assert mod.main(["score", str(out / "ratings.json"), "--out-dir", str(out)]) == 0
    report = mod.REPORT.read_text()
    assert "Idea finder A/B" in report and "`m/two` | **100%**" in report and "all famous sights" in report


def test_csv_ratings_and_score(mod, tmp_path):
    key = {"q1": {"A": "x/a", "B": "x/b"}, "q2": {"A": "x/b", "B": "x/a"}}
    p = tmp_path / "ratings_ana.csv"
    with open(p, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=mod.FIELDS)
        w.writeheader()
        for qid, label, fav, wrong in [("q1", "A", 1, 0), ("q1", "B", 0, 1), ("q2", "A", 0, 0), ("q2", "B", 1, 0)]:
            w.writerow({"q_id": qid, "label": label, "favourite": fav, "wrong": wrong, "original": 4 if fav else ""})
    rows = [{"q_id": q, "model": m, "ok": True, "cost_usd": 0.01, "latency_s": 3.0,
             "ideas": [{"place": pl, "kept": True, "headline": False, "generic_title": False, "cites": True}]}
            for q in ("q1", "q2") for m, pl in (("x/a", "Bopiliao"), ("x/b", "Bopiliao" if q == "q1" else "Huashan 1914"))]
    s = mod.score(mod.read_ratings([p]), key, rows)
    assert s["models"]["x/a"]["wins"] == 2 and s["models"]["x/a"]["win_share"] == 1.0 and s["raters"] == ["ana"]
    assert s["models"]["x/b"]["wrong"] == 1 and s["models"]["x/a"]["original"] == (4.0, 2)
    assert s["auto"]["x/b"]["unique_places"] == 0.5 and s["auto"]["x/a"]["unique_places"] == 0.5


def test_a_star_outside_1_to_5_is_refused(mod, tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("rater,q_id,label,original,fit,boring,wrong,favourite,comment\nx,q1,A,7,,0,0,1,\n")
    with pytest.raises(ValueError):
        mod.read_ratings([p])
