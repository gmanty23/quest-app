from fastapi.testclient import TestClient

from app.main import app


def test_health():
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["llm_mock"] is True and body["geo_mock"] is True
    assert body["city"] == "taipei"
