"""scripts/build_city.py (DECISIONS #96): the curated-city builder, tested offline with fake map / Wikipedia replies."""
import importlib.util

import httpx
import pytest

from app import config

spec = importlib.util.spec_from_file_location("build_city", config.BACKEND_DIR / "scripts" / "build_city.py")
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)


def test_box_from_centre_is_radius_km_each_way():
    box = bc.box_from_center(23.0, 120.2, 6)
    assert box["north"] - 23.0 == pytest.approx(6 / 111.32, abs=1e-4) and 23.0 - box["south"] == pytest.approx(6 / 111.32, abs=1e-4)
    assert box["east"] - 120.2 == pytest.approx(6 / (111.32 * 0.9205), abs=2e-4)  # cos(23°) ≈ 0.9205


def test_grid_covers_the_box_with_cells_of_about_5_km():
    box = bc.box_from_center(35.68, 139.77, 12)  # 24 x 24 km -> 5 x 5 cells
    pts = bc.grid_points(box)
    assert len(pts) == 25 and all(bc.in_box(lat, lng, box) for lat, lng in pts)
    assert bc.grid_points(bc.box_from_center(0, 0, 1)) == [(0.0, 0.0)]  # a tiny box: one point


@pytest.mark.parametrize("title,desc,ok", [
    ("Kinkaku-ji", "Buddhist temple in Kyoto, Japan", True),
    ("Tokyo Tower", "communications and observation tower", True),
    ("Fort Zeelandia", "fortress in Anping District, Tainan", True),  # "district" in a description is fine
    ("Siege of Fort Zeelandia", "1661–1662 siege", False),
    ("Shibuya", "special ward of Tokyo, Japan", False),
    ("Tainan station", "railway station in Tainan", False),
    ("Doshisha Women's College of Liberal Arts", "private women's college", False),  # 'Arts' is not a place word here
    ("National Diet", "national legislature of Japan", False),  # no place word at all
    ("Western Harbour Crossing", "road tunnel in Hong Kong", False),
    ("Tainan", "city in Taiwan", False),  # the city itself
])
def test_place_filter(title, desc, ok):
    assert bc.is_place(title, desc, "Tainan") is ok


def test_indoor_rule_and_clean_name():
    assert bc.is_indoor("Tokyo National Museum", "art museum") and not bc.is_indoor("Ueno Park", "public park")
    assert bc.clean_name("Fort Zeelandia (Taiwan)") == "Fort Zeelandia"


def test_pick_keeps_places_in_the_box_longest_first_one_per_name():
    box = bc.box_from_center(23.0, 120.2, 6)
    pages = [
        {"pageid": 1, "title": "Big Temple", "lat": 23.0, "lng": 120.2, "description": "Buddhist temple", "length": 9000},
        {"pageid": 2, "title": "Big Temple (Tainan)", "lat": 23.0, "lng": 120.2, "description": "temple", "length": 100},
        {"pageid": 3, "title": "Far Museum", "lat": 25.0, "lng": 121.5, "description": "museum", "length": 99999},
        {"pageid": 4, "title": "Some Station", "lat": 23.0, "lng": 120.2, "description": "railway station", "length": 50000},
        {"pageid": 5, "title": "Small Park", "lat": 23.01, "lng": 120.21, "description": "urban park", "length": 500},
    ]
    assert [p["title"] for p in bc.pick_landmarks(pages, box, "Tainan")] == ["Big Temple", "Small Park"]


def fake_transport():
    def handler(req: httpx.Request) -> httpx.Response:
        q = dict(req.url.params)
        if req.url.path == "/api/":
            return httpx.Response(200, json={"features": [{"geometry": {"coordinates": [120.185, 22.991]}}]})
        if req.url.path == "/reverse":
            return httpx.Response(200, json={"features": [{"properties": {"district": "West Central District"}}]})
        if q.get("list") == "geosearch":
            return httpx.Response(200, json={"query": {"geosearch": [
                {"pageid": 10, "title": "Grand Matsu Temple", "lat": 22.997, "lon": 120.201},
                {"pageid": 11, "title": "Tainan Art Museum", "lat": 22.990, "lon": 120.200},
                {"pageid": 12, "title": "Tainan station", "lat": 22.997, "lon": 120.212}]}})
        if q.get("prop", "").startswith("info"):
            pages = {10: ("Taoist temple", 8000, "大天后宮"), 11: ("art museum", 6000, "臺南市美術館"), 12: ("railway station", 9000, "")}
            return httpx.Response(200, json={"query": {"pages": [
                {"pageid": i, "length": n, "description": d, **({"langlinks": [{"lang": "zh", "title": loc}]} if loc else {})}
                for i, (d, n, loc) in pages.items() if str(i) in q["pageids"].split("|")]}})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def test_build_end_to_end_with_fake_replies():
    entry = {"key": "tainan", "name": "Tainan", "country": "Taiwan", "timezone": "Asia/Taipei", "region": "Taiwan",
             "radius_km": 6, "lang": "zh"}
    with httpx.Client(transport=fake_transport()) as c:
        data = bc.build(entry, c, "2026-11-19", pause=0)
    assert data["center"] == {"lat": 22.991, "lng": 120.185} and data["region"] == "Taiwan" and "2026-11-19" in data["note"]
    assert data["landmarks"] == [
        {"name": "Grand Matsu Temple", "lat": 22.997, "lng": 120.201, "neighborhood": "West Central District", "indoor": False,
         "aliases": ["大天后宮"]},
        {"name": "Tainan Art Museum", "lat": 22.99, "lng": 120.2, "neighborhood": "West Central District", "indoor": True,
         "aliases": ["臺南市美術館"]},
    ]  # the station is filtered out


def test_manifest_lists_the_curated_cities():
    import json
    keys = [e["key"] for e in json.loads(bc.MANIFEST.read_text())["cities"]]
    assert keys == ["tainan", "taichung", "kaohsiung", "tokyo", "kyoto", "seoul", "hong_kong"]
    assert set(keys) | {"taipei", "florence"} == set(config.list_cities())


def test_mock_mode_builds_quests_from_a_new_citys_landmarks():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    c.post("/trips", json={"name": "Tainan", "city": "tainan"})
    board = c.get("/board", params={"refresh": "true"}).json()["board"]
    places = {lm["name"] for lm in config.load_city("tainan")["landmarks"]}
    assert len(board) >= 5 and all(x["candidate"]["place_query"] in places for x in board)
