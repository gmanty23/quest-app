"""BeReal step proofs: a photo ticks a subquest, a retake replaces it, Undo-free removal, the photo route, replay."""
import base64

import pytest
from fastapi.testclient import TestClient

from app import proofs
from app.main import app
from app.state import get_store, replay

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64  # the checks read only the magic bytes
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def url(data: bytes, mime: str = "jpeg") -> str:
    return f"data:image/{mime};base64," + base64.b64encode(data).decode()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def mission(client):
    """An accepted mission with its steps written."""
    qid = client.get("/board").json()["board"][0]["candidate"]["quest_id"]
    assert client.post("/feedback", json={"quest_id": qid, "kind": "accept"}).status_code == 200
    assert client.post(f"/quests/{qid}/details").status_code == 200
    return qid


def proof_url(qid: str, step: int) -> str:
    return f"/missions/{qid}/subquests/{step}/proof"


# ---- pure helpers
def test_decode_photo_accepts_images_and_rejects_the_rest():
    assert proofs.decode_photo(url(JPEG)) == (JPEG, "jpg")
    assert proofs.decode_photo(url(PNG, "png"))[1] == "png"
    assert proofs.image_ext(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "webp"
    for bad in ["", "hello", url(b"GIF89a....", "jpeg"), "data:text/plain;base64,aGk=", url(b"<svg/>", "png")]:
        with pytest.raises(proofs.BadPhoto):
            proofs.decode_photo(bad)


def test_decode_photo_rejects_a_huge_upload(monkeypatch):
    monkeypatch.setattr(proofs, "MAX_BYTES", 32)
    with pytest.raises(proofs.BadPhoto, match="too large"):
        proofs.decode_photo(url(JPEG))


def test_photo_path_refuses_path_tricks():
    assert proofs.photo_path("trip_1", "../events.jsonl") is None
    assert proofs.photo_path("..", "x.jpg") is None
    assert proofs.photo_path("trip_1", "missing.jpg") is None


# ---- routes
def test_a_photo_ticks_a_step_and_lands_in_the_trip_gallery(client, mission):
    j = client.post(proof_url(mission, 0), json={"back": url(JPEG), "front": url(PNG, "png")}).json()
    [p] = j["trip"]["proofs"]
    assert (p["quest_id"], p["step"]) == (mission, 0) and p["step_text"] and p["quest_title"]
    assert p["back"].endswith(".jpg") and p["front"].endswith(".png") and p["taken_at"]
    assert p["prompt"]  # the step's BeReal prompt is kept with the photo (#107)
    trip_id = j["trip"]["trip_id"]
    assert [t["proofs"] for t in j["trips"] if t["trip_id"] == trip_id] == [[p]]
    r = client.get(f"/photos/{trip_id}/{p['back']}")
    assert r.status_code == 200 and r.content == JPEG
    assert client.get(f"/photos/{trip_id}/{p['front']}").content == PNG


def test_the_selfie_is_optional(client, mission):
    j = client.post(proof_url(mission, 1), json={"back": url(JPEG)}).json()
    assert j["trip"]["proofs"][0]["front"] is None


def test_a_retake_replaces_the_step_photo_and_untick_removes_it(client, mission):
    client.post(proof_url(mission, 0), json={"back": url(JPEG)})
    client.post(proof_url(mission, 1), json={"back": url(JPEG)})
    j = client.post(proof_url(mission, 0), json={"back": url(JPEG + b"x")}).json()
    assert [(p["step"]) for p in j["trip"]["proofs"]] == [1, 0]  # one proof per step, the retake last
    j = client.delete(proof_url(mission, 0)).json()
    assert [p["step"] for p in j["trip"]["proofs"]] == [1]
    assert client.delete(proof_url(mission, 0)).status_code == 404


def test_proofs_need_an_active_mission_a_real_step_and_an_image(client, mission):
    assert client.post(proof_url(mission, 99), json={"back": url(JPEG)}).status_code == 404
    assert client.post(proof_url("nope", 0), json={"back": url(JPEG)}).status_code == 409
    assert client.post(proof_url(mission, 0), json={"back": "data:image/jpeg;base64,AAAA"}).status_code == 422
    assert client.post(proof_url(mission, 0), json={}).status_code == 422
    client.post(f"/missions/{mission}/complete", json={})
    assert client.post(proof_url(mission, 0), json={"back": url(JPEG)}).status_code == 409  # done: no new photos


def test_photos_survive_completion_and_replay_and_never_reach_the_learner(client, mission):
    client.post(proof_url(mission, 0), json={"back": url(JPEG), "front": url(JPEG)})
    n_feedback = len([e for e in get_store().events if e.type in ("FEEDBACK", "LEARNER_UPDATE")])
    client.post(proof_url(mission, 1), json={"back": url(JPEG)})
    client.delete(proof_url(mission, 1))
    assert len([e for e in get_store().events if e.type in ("FEEDBACK", "LEARNER_UPDATE")]) == n_feedback
    j = client.post(f"/missions/{mission}/complete", json={"stars": 5}).json()
    assert [p["step"] for p in j["trip"]["proofs"]] == [0]
    store = get_store()
    again = replay(store.initial(), store.events)
    assert again.trip.proofs == store.state.trip.proofs


def test_a_new_trip_starts_with_an_empty_gallery_and_the_old_one_keeps_its_photos(client, mission):
    j = client.post(proof_url(mission, 0), json={"back": url(JPEG)}).json()
    old = j["trip"]["trip_id"]
    j = client.post("/trips", json={"name": "Next", "city": "tokyo"}).json()
    assert j["trip"]["proofs"] == []
    assert len(next(t for t in j["trips"] if t["trip_id"] == old)["proofs"]) == 1
