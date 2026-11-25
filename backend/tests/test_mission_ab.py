"""The blind mission-writer A/B (scripts/mission_ab.py, DECISIONS #129) offline, in mock mode: build -> run -> score."""
from __future__ import annotations

import csv
import importlib.util
import json

import pytest

from app import config


@pytest.fixture
def mod(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("mission_ab", config.BACKEND_DIR / "scripts" / "mission_ab.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    harvest = tmp_path / "harvest"
    harvest.mkdir()
    cards = [{"title": f"Card {i}", "place_query": place, "neighborhood": "Wanhua", "indoor": True, "social_level": 1,
              "cost_tier": "free", "hook": f"Hook {i}", "angle": "", "lore": "old lore", "_meta": {"interests": ["Temples"],
                                                                                                   "osm_name": place}}
             for i, place in enumerate(["Longshan Temple", "Bopiliao", "Longshan Temple", "Taipei 101", "Dihua Street"])]
    cards.append({"title": "No interests", "place_query": "Somewhere", "_meta": {}})
    (harvest / "taipei-x.json").write_text(json.dumps({"city": "taipei", "templates": cards}))
    monkeypatch.setattr(m, "HARVEST", harvest)
    monkeypatch.setattr(m, "REPORT", tmp_path / "REPORT.md")
    return m


def test_pick_cards_dedupes_places_and_needs_interests(mod):
    picked = mod.pick_cards(list(mod.HARVEST.glob("*.json")), 10)
    places = [c["place_query"] for c in picked]
    assert len(places) == len(set(places)) == 4 and "Somewhere" not in places
    assert picked == mod.pick_cards(list(mod.HARVEST.glob("*.json")), 10)  # seeded
    capped = mod.pick_cards(list(mod.HARVEST.glob("*.json")), 2, per_interest=1)
    assert len(capped) == 2  # the cap gives way when nothing else is left


def test_blind_key_is_seeded_and_a_permutation(mod):
    a = mod.blind_key(["c01", "c02", "c03"], mod.MODELS, seed=3)
    assert a == mod.blind_key(["c01", "c02", "c03"], mod.MODELS, seed=3)
    for labels in a.values():
        assert sorted(labels.values()) == sorted(mod.MODELS) and list(labels) == list("ABCD")
    assert len({tuple(v.values()) for v in mod.blind_key([f"c{i}" for i in range(8)], mod.MODELS).values()}) > 1


def test_build_run_score_end_to_end(mod, tmp_path):
    out = tmp_path / "ab"
    assert mod.main(["build", "--cards", "3", "--out-dir", str(out)]) == 0
    items = json.loads((out / "cards.json").read_text())
    assert len(items) == 3 and all(it["variables"]["title"] and "sources" in it["variables"] for it in items)
    assert "old lore" not in json.dumps(items)  # the harvest's own mission never reaches the writers

    assert mod.main(["run", "--dry-run", "--out-dir", str(out)]) == 0
    assert mod.main(["run", "--out-dir", str(out)]) == 2  # mock mode needs --mock-ok
    assert mod.main(["run", "--mock-ok", "--out-dir", str(out), "--models", "m/one", "m/two"]) == 0
    rows = json.loads((out / "missions.json").read_text())
    assert len(rows) == 6 and all(r["ok"] and r["mission"]["main_mission"] for r in rows)
    packet = (out / "packet.md").read_text()
    assert "m/one" not in packet and "m/two" not in packet  # blind
    assert packet.count("### Mission A") == 3 and packet.count("### Mission B") == 3

    key = json.loads((out / "key.json").read_text())
    with open(out / "ratings_template.csv") as f:
        template = list(csv.DictReader(f))
    assert len(template) == 6
    # two raters: whoever wrote as m/one gets 5s, m/two gets 2s; the favourite is always m/one
    for rater, bump in (("ana", 0), ("ben", 1)):
        with open(out / f"ratings_{rater}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=mod.FIELDS)
            w.writeheader()
            for row in template:
                good = key[row["card_id"]][row["label"]] == "m/one"
                score = 5 - bump if good else 2
                w.writerow({**row, "rater": "", **{k: score for k in mod.CRITERIA},
                            "unsupported_claims": 0 if good else 2, "favourite": int(good)})
    assert mod.main(["score", str(out / "ratings_ana.csv"), str(out / "ratings_ben.csv"), "--out-dir", str(out)]) == 0
    report = mod.REPORT.read_text()
    assert report.index("`m/one`") < report.index("`m/two`")  # ranked first
    assert "2 rater(s)" in report and "**Pick: `m/one`.**" in report

    stats = mod.score(mod.read_ratings([out / "ratings_ana.csv", out / "ratings_ben.csv"]), key, rows)
    assert stats["models"]["m/one"]["overall"] == (4.5, 0.5) and stats["models"]["m/two"]["win_share"] == 0
    assert stats["models"]["m/one"]["win_share"] == 1.0 and stats["favourite_agreement"] == 1.0
    assert stats["agreement_within_1"]["vivid"] == 1.0

    # the rating page: blind (no model id, no price), every card, only the labels
    assert mod.main(["page", "--out-dir", str(out)]) == 0
    page = (out / "data.json").read_text() + (out / "rate.html").read_text()
    assert "m/one" not in page and "m/two" not in page and "cost" not in page and "<title>Mission Taste Test</title>" in page
    data = json.loads((out / "data.json").read_text())
    assert len(data["cards"]) == 3 and all(sorted(c["missions"]) == ["A", "B"] for c in data["cards"])


def test_page_records_become_rating_rows_without_stars(mod, tmp_path):
    docs = {"u1": {"choices": {"c01": {"fav": "B", "flags": {"A": True}, "notes": {"A": "no such film"}, "stars": {},
                                       "seen": ["A", "B", "C"]},
                               "c02": {"fav": None, "seen": ["A", "B"]}}}}
    rows = mod.ratings_from_db(docs)
    assert [(r["label"], r["favourite"], r["unsupported_claims"]) for r in rows] == [("A", 0, 1), ("B", 1, 0), ("C", 0, 0)]
    assert rows[0]["comment"] == "no such film"
    p = tmp_path / "ratings_u1.csv"
    mod.write_ratings_csv(rows, p)
    back = mod.read_ratings([p])
    assert len(back) == 3 and all("tailored" not in r for r in back)  # stars are optional
    key = {"c01": {"A": "x/pricey", "B": "x/cheap", "C": "x/mid"}}
    stats = mod.score(back, key, [{"card_id": "c01", "model": m, "ok": True, "cost_usd": c, "latency_s": 1}
                                  for m, c in (("x/pricey", 0.05), ("x/cheap", 0.01), ("x/mid", 0.02))])
    assert stats["models"]["x/cheap"]["win_share"] == 1.0 and stats["models"]["x/pricey"]["flags_per_mission"] == 1.0


def test_recommend_takes_the_cheaper_of_tied_writers(mod):
    def p(wins, cards, cost, flags=0.0):
        return {"cards": cards, "wins": wins, "win_share": wins / cards, "win_ci": mod.wilson(wins, cards),
                "cost_per_mission": cost, "flags_per_mission": flags}
    per = {"big": p(8, 15, 0.05), "small": p(6, 15, 0.01), "bad": p(1, 15, 0.005)}
    pick, tied, _ = mod.recommend(per)
    assert pick == "small" and "bad" not in tied  # within noise of the best, and 5x cheaper
    per["small"]["flags_per_mission"] = 0.5
    assert mod.recommend(per)[0] == "big"  # fewer invented claims beats price among the tied
    assert mod.wilson(0, 0) == (0.0, 0.0) and mod.wilson(15, 15)[1] == 1.0


def test_a_score_outside_1_to_5_is_refused(mod, tmp_path):
    p = tmp_path / "ratings_x.csv"
    p.write_text(",".join(mod.FIELDS) + "\nx,c01,A,6,3,3,3,0,1,\n")
    with pytest.raises(ValueError, match="1–5"):
        mod.read_ratings([p])


def test_gpt5_and_claude_get_no_temperature():
    from app.llm import takes_temperature

    assert not takes_temperature("openai/gpt-5.6-terra") and not takes_temperature("anthropic/claude-opus-5.5")
    assert takes_temperature("google/gemini-3.8-flash") and takes_temperature("openai/gpt-4.1")
    assert takes_temperature("openai/gpt-5-image-mini")
