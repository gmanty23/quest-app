import pytest
from fastapi.testclient import TestClient

from app import config
from app.board import build_board, commit_board, prepare_board, state_fingerprint
from app.main import app
from app.pregen import pregenerate, take_pregenerated
from app.state import Store, get_store


@pytest.fixture
def client():
    return TestClient(app)


def usage_lines(data):
    p = data / "llm_usage.jsonl"
    return len(p.read_text().splitlines()) if p.exists() else 0


def first_ids(client):
    return [c["candidate"]["quest_id"] for c in client.get("/board").json()["board"]]


def test_a_board_is_prepared_in_the_background_after_an_answer_and_served_on_refresh(client, mock_env):
    ids = first_ids(client)
    assert get_store().pregen is None
    client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "not_interested"})
    store = get_store()
    assert store.pregen is not None and store.pregen.fingerprint == state_fingerprint(store.state, "passthrough")
    n_events = len(store.events)
    before = usage_lines(mock_env)
    r = client.get("/board", params={"refresh": "true"}).json()
    assert r["generated"] and r["pregenerated"] and len(r["board"]) == 5
    assert usage_lines(mock_env) == before  # served instantly: no new LLM call
    assert len(store.events) > n_events and store.pregen is None
    assert client.get("/state").json()["board_meta"]["board_id"] == 2


def test_pregenerated_board_equals_a_freshly_generated_one(monkeypatch, tmp_path):
    def run(pregen: bool):
        monkeypatch.setenv("PREGEN", "1" if pregen else "0")
        config.get_settings.cache_clear()
        s = Store(tmp_path / f"p{int(pregen)}", seed=42, city="taipei")
        build_board(s)
        from app.models import FeedbackEvent
        qid = s.state.board[0].candidate.quest_id
        s.emit(FeedbackEvent(quest_id=qid, kind="decline", reason="not_interested", y=0.0))
        pregenerate(s)
        if pregen:
            assert take_pregenerated(s) is not None
        else:
            build_board(s)
        return [(c.candidate.quest_id, c.role, c.why) for c in s.state.board]
    assert run(True) == run(False)


def test_a_changed_situation_invalidates_the_prepared_board(client, mock_env):
    ids = first_ids(client)
    client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "not_interested"})
    assert get_store().pregen is not None
    client.post("/settings", json={"add_constraint": "It is raining"})  # a board for the old situation would be wrong
    before = usage_lines(mock_env)
    r = client.get("/board", params={"refresh": "true"}).json()
    assert r["generated"] and not r["pregenerated"] and usage_lines(mock_env) > before
    assert len(r["board"]) == 5 and all(c["candidate"]["indoor"] for c in r["board"])


def test_answering_again_replaces_the_prepared_board(client):
    ids = first_ids(client)
    client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "not_interested"})
    fp1 = get_store().pregen.fingerprint
    client.post("/feedback", json={"quest_id": ids[1], "kind": "decline", "reason": "not_interested"})
    fp2 = get_store().pregen.fingerprint
    assert fp1 != fp2
    r = client.get("/board", params={"refresh": "true"}).json()
    assert r["pregenerated"]
    placed = {c["candidate"]["place_query"] for c in r["board"]}
    seen = get_store().state.trip.seen_places
    assert len(seen) == 2 and not (placed & set(seen))  # answered places never come back


def test_switching_the_learner_does_not_serve_a_board_made_for_another(client, monkeypatch):
    import learners
    class Other(learners.Passthrough):
        name = "other"
    monkeypatch.setitem(learners.LEARNERS, "other", Other)
    ids = first_ids(client)
    client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "not_interested"})
    assert get_store().pregen is not None
    r = client.get("/board", params={"refresh": "true", "learner": "other"}).json()
    assert not r["pregenerated"] and r["meta"]["learner"] == "other"


def test_pregen_can_be_turned_off(client, monkeypatch):
    monkeypatch.setenv("PREGEN", "0")
    config.get_settings.cache_clear()
    ids = first_ids(client)
    client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "not_interested"})
    assert get_store().pregen is None
    assert client.get("/board", params={"refresh": "true"}).json()["pregenerated"] is False


def test_completing_and_abandoning_also_prepare_the_next_board(client):
    qid = first_ids(client)[0]
    client.post("/feedback", json={"quest_id": qid, "kind": "accept"})
    assert get_store().pregen is not None
    get_store().pregen = None
    client.post(f"/missions/{qid}/complete", json={"stars": 4})
    assert get_store().pregen is not None


def test_a_failing_background_task_never_raises(tmp_path):
    s = Store(tmp_path / "x", seed=1, city="taipei")

    class Boom:
        def call(self, *a, **k):
            raise RuntimeError("LLM down")
    assert pregenerate(s, llm=Boom()) is False and s.pregen is None


def test_stale_prepared_board_is_not_committed(tmp_path):
    from app.models import HelpfulClickEvent
    s = Store(tmp_path / "x", seed=1, city="taipei")
    p = prepare_board(s)
    s.emit(HelpfulClickEvent(category="LORE"))  # helpful counts are part of the prompt
    assert commit_board(s, p) is None and s.state.board_counter == 0
    assert commit_board(s, prepare_board(s)) is not None


def test_prepare_does_not_hold_the_store_lock_while_generating(tmp_path):
    import threading
    s = Store(tmp_path / "x", seed=1, city="taipei")
    seen = {}

    class Probe:
        def call(self, *a, **k):
            # while the (slow) LLM call runs, another thread must be able to take the lock
            t = threading.Thread(target=lambda: (s.lock.acquire(), seen.setdefault("ok", True), s.lock.release()))
            t.start()
            t.join(timeout=2)
            seen["finished"] = not t.is_alive()
            from app.llm import LLMService
            return LLMService().call(*a, **k)
    prepare_board(s, llm=Probe())
    assert seen == {"ok": True, "finished": True}


def test_reset_clears_the_prepared_board(client):
    ids = first_ids(client)
    client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "not_interested"})
    assert get_store().pregen is not None
    client.post("/dev/reset")
    assert get_store().pregen is None


def test_telemetry_reports_a_waiting_board(client):
    ids = first_ids(client)
    assert client.get("/dev/telemetry").json()["pregen_ready"] is False
    client.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "not_interested"})
    assert client.get("/dev/telemetry").json()["pregen_ready"] is True
