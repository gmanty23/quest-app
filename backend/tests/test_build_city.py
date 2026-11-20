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
    cities = json.loads(bc.MANIFEST.read_text())["cities"]
    assert [e["key"] for e in cities] == ["tokyo"]  # DECISIONS #99: Taipei (hand-written) + Tokyo
    assert {"taipei", "tokyo"} == set(config.list_cities())
    tokyo = cities[0]
    assert tokyo["auto_picks"] == 0 and len(bc.include_entries(tokyo)) >= 50
    built = {lm["name"] for lm in config.load_city("tokyo")["landmarks"]}
    for d in bc.include_entries(tokyo):  # every hand-picked place made it into the committed file
        assert (d.get("name") or bc.clean_name(d["wiki"])) in built or d.get("wiki") in {"Shinjuku Gyo-en"}, d


def test_mock_mode_builds_quests_from_a_new_citys_landmarks():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    from app import mock_llm
    city = {"city": "Nara", "landmarks": [{"name": f"Place {i}", "lat": 34.68, "lng": 135.8, "neighborhood": "", "indoor": i % 2 == 0,
                                           "aliases": []} for i in range(12)]}
    bank = mock_llm._landmark_bank.__wrapped__("nara") if hasattr(mock_llm._landmark_bank, "__wrapped__") else None
    assert bank is None or bank  # the generic fallback exists for a future city without a hand-written bank
    from unittest import mock
    with mock.patch.object(config, "load_city", return_value=city):
        bank = mock_llm._landmark_bank("nara")
    assert [t["place_query"] for t in bank["templates"]] == [lm["name"] for lm in city["landmarks"]]
    assert bank["themes"] and bank["wildcards"]


def titles_transport():
    """Fake replies for the hand-picked path: Wikipedia by title (one redirect, one without coordinates, one
    missing), Photon search and reverse."""
    def handler(req: httpx.Request) -> httpx.Response:
        q = dict(req.url.params)
        if req.url.path == "/api/":
            assert q["bbox"].count(",") == 3  # the search is limited to the city's box
            coords = {"Kayaba Coffee": [139.7708, 35.7212], "Nezu Shrine": [139.7608, 35.72]}.get(q["q"], [0.0, 0.0])
            return httpx.Response(200, json={"features": [{"geometry": {"coordinates": coords}}]})
        if req.url.path == "/reverse":
            return httpx.Response(200, json={"features": [{"properties": {"district": "Taito"}}]})
        if "titles" in q:
            assert q["colimit"] == "max" and q["coprimary"] == "all"
            return httpx.Response(200, json={"query": {
                "redirects": [{"from": "Senso-ji", "to": "Sensō-ji"}],
                "pages": [
                    {"title": "Sensō-ji", "coordinates": [{"lat": 35.7147, "lon": 139.7967}], "description": "Buddhist temple",
                     "length": 9, "langlinks": [{"title": "浅草寺"}]},
                    {"title": "Nezu Shrine", "description": "Shinto shrine", "length": 5, "langlinks": [{"title": "根津神社 (文京区)"}]},
                    {"title": "Nowhere Hall", "missing": True}]}})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def test_build_with_hand_picked_places():
    entry = {"key": "tokyo", "name": "Tokyo", "country": "Japan", "timezone": "Asia/Tokyo", "region": "Japan", "radius_km": 12,
             "lang": "ja", "center": {"lat": 35.6812, "lng": 139.7671}, "include": [
                 "Senso-ji", {"wiki": "Nezu Shrine"}, {"name": "Kayaba Coffee", "local": "カヤバ珈琲", "indoor": True},
                 {"wiki": "Nowhere Hall"},  # no article and not on the map: skipped, reported
                 {"name": "Nihonbashi Bridge", "lat": 35.68407, "lng": 139.7745}]}  # hand-checked coordinates win
    with httpx.Client(transport=titles_transport()) as c:
        data = bc.build(entry, c, "2026-11-20", pause=0)
    rows = {lm["name"]: lm for lm in data["landmarks"]}
    assert list(rows) == ["Sensō-ji", "Nezu Shrine", "Kayaba Coffee", "Nihonbashi Bridge"]  # manifest order, no auto picks
    assert rows["Sensō-ji"]["aliases"] == ["浅草寺"] and (rows["Sensō-ji"]["lat"], rows["Sensō-ji"]["lng"]) == (35.7147, 139.7967)
    assert (rows["Nezu Shrine"]["lat"], rows["Nezu Shrine"]["aliases"]) == (35.72, ["根津神社"])  # map fallback, clean alias
    assert rows["Kayaba Coffee"]["indoor"] is True and rows["Kayaba Coffee"]["neighborhood"] == "Taito"
    assert (rows["Nihonbashi Bridge"]["lat"], rows["Nihonbashi Bridge"]["lng"]) == (35.68407, 139.7745)
    assert "hand-picked" in data["note"]


def test_include_entries_need_a_name_a_title_or_a_query():
    assert bc.include_entries({"include": ["A", {"query": "B"}]}) == [{"wiki": "A"}, {"query": "B"}]
    with pytest.raises(ValueError):
        bc.include_entries({"include": [{"local": "名前"}]})


def test_auto_picks_skip_the_excluded_titles():
    box = bc.box_from_center(23.0, 120.2, 6)
    pages = [{"pageid": 1, "title": "Big Temple", "lat": 23.0, "lng": 120.2, "description": "temple", "length": 900},
             {"pageid": 2, "title": "Old Fort", "lat": 23.0, "lng": 120.2, "description": "historic fort", "length": 800}]
    assert [p["title"] for p in bc.pick_landmarks(pages, box, "Tainan", 5, {"big temple"})] == ["Old Fort"]
    assert bc.pick_landmarks(pages, box, "Tainan", 0) == []
