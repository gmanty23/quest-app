import json

from app import config
from app.board import build_board, prepare_board, save_candidate_pool
from app.models import Candidate
from app.state import Store


def pool_files(data, city="taipei"):
    d = data / "candidate_pool" / city
    return sorted(d.glob("*.json"), key=lambda p: int(p.stem)) if d.exists() else []


def make(tmp_path, name="s"):
    return Store(tmp_path / name, seed=42, city="taipei")


def test_every_board_saves_its_validated_candidates(tmp_path):
    s = make(tmp_path)
    ev = build_board(s)
    files = pool_files(s.data_dir)
    assert [p.name for p in files] == ["1.json"]
    rec = json.loads(files[0].read_text())
    assert rec["n"] == 1 and rec["city"] == "taipei" and rec["board_id"] == 1 and rec["seed"] == 42
    assert rec["learner"] == "passthrough" and rec["social_battery"] == 2 and rec["anchor"] is None
    cands = [Candidate(**c) for c in rec["candidates"]]  # they validate against the model
    assert [c.quest_id for c in cands] == [c.quest_id for c in ev.candidates]
    assert 5 <= len(cands) <= config.N_CANDIDATES and all(c.lat and c.lng and c.osm_name for c in cands)
    assert set(rec["sent_bubbles"]) == set(ev.sent_bubble_ids)


def test_numbering_and_one_folder_per_city(tmp_path):
    s = make(tmp_path)
    build_board(s)
    build_board(s)
    build_board(s)
    assert [p.name for p in pool_files(s.data_dir)] == ["1.json", "2.json", "3.json"]
    save_candidate_pool(s.data_dir, {"city": "tokyo", "candidates": []})
    assert [p.name for p in pool_files(s.data_dir, "tokyo")] == ["1.json"]
    assert len(pool_files(s.data_dir)) == 3


def test_numbering_survives_gaps(tmp_path):
    s = make(tmp_path)
    build_board(s)
    (s.data_dir / "candidate_pool" / "taipei" / "7.json").write_text("{}")
    build_board(s)
    assert [p.name for p in pool_files(s.data_dir)] == ["1.json", "7.json", "8.json"]


def test_a_prepared_but_uncommitted_board_leaves_no_trace(tmp_path):
    s = make(tmp_path)
    prepare_board(s)  # e.g. a pre-generated board that is never served
    assert pool_files(s.data_dir) == [] and s.events == []


def test_reloading_the_store_does_not_write_pools(tmp_path):
    s = make(tmp_path)
    build_board(s)
    Store(s.data_dir, seed=42, city="taipei")
    assert len(pool_files(s.data_dir)) == 1


def test_the_pool_records_the_situation_it_was_generated_in(tmp_path):
    from app.models import Anchor, Constraint, ConstraintAddedEvent, SettingChangeEvent
    s = make(tmp_path)
    s.emit(SettingChangeEvent(setting="battery", value=1))
    s.emit(SettingChangeEvent(setting="anchor", value=Anchor(lat=25.03, lng=121.56, label="Taipei 101").model_dump()))
    s.emit(ConstraintAddedEvent(constraint=Constraint(text="Raining", kind="raining")))
    build_board(s)
    rec = json.loads(pool_files(s.data_dir)[0].read_text())
    assert rec["social_battery"] == 1 and rec["anchor"]["label"] == "Taipei 101"
    assert rec["constraints"] == [{"text": "Raining", "kind": "raining"}]
    assert all(c["indoor"] and c["social_level"] <= 1 for c in rec["candidates"])
