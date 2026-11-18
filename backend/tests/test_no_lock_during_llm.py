"""Phase 2 P2: no LLM call may run while the store lock is held (a slow real call must not freeze the app).

Every LLMService.call is wrapped: from ANOTHER thread it tries to take the store lock with a short timeout. If the
calling thread holds the (re-entrant) lock, the other thread cannot get it and the test records a violation.
"""
from __future__ import annotations

import threading

import pytest
from fastapi.testclient import TestClient

from app import config, llm as llm_mod
from app.main import app
from app.pregen import pregenerate
from app.state import get_store
from app.suggest import maybe_suggest


@pytest.fixture
def probe(monkeypatch):
    seen: list[tuple[str, bool]] = []
    original = llm_mod.LLMService.call

    def checked(self, call_type, variables, context=None):
        store = get_store()
        got: list[bool] = []

        def try_lock():
            ok = store.lock.acquire(timeout=0.5)
            got.append(ok)
            if ok:
                store.lock.release()

        t = threading.Thread(target=try_lock)
        t.start()
        t.join()
        seen.append((call_type, got[0]))
        return original(self, call_type, variables, context)

    monkeypatch.setattr(llm_mod.LLMService, "call", checked)
    return seen


def test_every_llm_call_runs_without_the_store_lock(probe, monkeypatch):
    monkeypatch.setenv("BUBBLE_SUGGEST_MIN_MINUTES", "0")
    monkeypatch.setenv("BUBBLE_SUGGEST_EVERY", "1")
    monkeypatch.setenv("PREGEN", "0")  # pre-generation is checked separately below
    config.get_settings.cache_clear()
    c = TestClient(app)
    board = c.get("/board").json()["board"]  # quest_batch (+ quest_retry if short)
    ids = [x["candidate"]["quest_id"] for x in board]
    c.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "custom_text": "too touristy for me"})  # decline_reason
    c.post("/feedback", json={"quest_id": ids[1], "kind": "accept"})  # + background suggester (bubble_suggest, bubble_relate)
    c.post("/dna/text", json={"text": "I love hot springs and quiet tea houses"})  # bubble_extract + bubble_relate
    c.post("/field-notes/ask", json={"quest_id": ids[1], "question": "Any good coffee nearby?"})  # field_note_answer
    c.post("/archetype")  # archetype
    c.post(f"/quests/{ids[2]}/details")  # quest_details (the accept above also wrote ids[1]'s in the background)
    c.post(f"/missions/{ids[1]}/complete", json={"stars": 5, "note": "loved the old shophouses and tea"})  # bubble_extract
    c.get("/board", params={"refresh": "true"})
    ids2 = [x["candidate"]["quest_id"] for x in c.get("/board").json()["board"]]
    c.post("/feedback", json={"quest_id": ids2[0], "kind": "accept"})
    c.post(f"/missions/{ids2[0]}/abandon", json={"custom_text": "it started to rain"})  # decline_reason
    calls = {t for t, _ in probe}
    assert {"quest_batch", "decline_reason", "bubble_extract", "bubble_relate", "field_note_answer", "archetype",
            "quest_details"} <= calls
    held = [t for t, free in probe if not free]
    assert held == [], f"LLM calls made while holding the store lock: {held}"


def test_background_workers_call_the_llm_without_the_lock(probe, monkeypatch):
    monkeypatch.setenv("BUBBLE_SUGGEST_MIN_MINUTES", "0")
    monkeypatch.setenv("BUBBLE_SUGGEST_EVERY", "1")
    config.get_settings.cache_clear()
    c = TestClient(app)
    ids = [x["candidate"]["quest_id"] for x in c.get("/board").json()["board"]]
    c.post("/feedback", json={"quest_id": ids[0], "kind": "decline", "reason": "not_interested"})
    probe.clear()
    store = get_store()
    assert pregenerate(store) is True
    maybe_suggest(store)
    assert {"quest_batch", "bubble_suggest"} <= {t for t, _ in probe}
    assert all(free for _, free in probe)


def test_the_probe_does_detect_a_call_under_the_lock(probe):
    store = get_store()
    with store.lock:
        llm_mod.LLMService().call("archetype", {"top_bubbles": "x", "stamps": "y"}, {"top_bubbles": [], "stamps": []})
    assert probe == [("archetype", False)]
