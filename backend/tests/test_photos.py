"""A real photo of the place, with its credit: helpers, the city files, the mission, real-mode fallback."""
import importlib.util
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, details, photos, research
from app.main import app
from app.util import normalise_place

spec = importlib.util.spec_from_file_location("build_city", config.BACKEND_DIR / "scripts" / "build_city.py")
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)

BOX = {"west": 139.63, "south": 35.57, "east": 139.90, "north": 35.79}


def wiki_transport(pages: dict, files: dict, calls: list | None = None):
    """Fake Wikipedia API: `pages` {title: page json (pageimages + coordinates)}, `files` {File:name: imageinfo json}."""
    def handler(req: httpx.Request) -> httpx.Response:
        q = dict(req.url.params)
        if calls is not None:
            calls.append(q.get("prop"))
        asked = q["titles"].split("|")
        if q["prop"].startswith("pageimages"):
            return httpx.Response(200, json={"query": {
                "redirects": [{"from": "Senso-ji", "to": "Sensō-ji"}],
                "pages": [pages.get(t, {"title": t, "missing": True}) for t in {"Senso-ji": "Sensō-ji"}.get(asked[0], asked[0]).split("|")]
                         + [pages.get(t, {"title": t, "missing": True}) for t in asked[1:]]}})
        if q["prop"] == "imageinfo":
            return httpx.Response(200, json={"query": {"pages": [files[t] for t in asked if t in files]}})
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def page(title, file, lat=None, lng=None, description=""):
    p = {"title": title, "pageimage": file, "description": description,
         "thumbnail": {"source": f"https://upload.wikimedia.org/thumb/{file}/640px-{file}?utm_source=x"}}
    if lat is not None:
        p["coordinates"] = [{"lat": lat, "lon": lng}]
    return p


def fileinfo(name, artist='<a href="//commons.wikimedia.org/wiki/User:A">Ann &amp; Bo</a>', lic="CC BY-SA 4.0"):
    return {"title": f"File:{name.replace('_', ' ')}", "imageinfo": [{
        "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{name}",
        "extmetadata": {"Artist": {"value": artist}, "LicenseShortName": {"value": lic}, "LicenseUrl": {"value": "https://cc/by-sa/4.0"}}}]}


# ---- pure helpers -------------------------------------------------------------------------------------------------
def test_only_photographs_count():
    assert photos.is_photo("Sensoji_2023.jpg") and photos.is_photo("Garden.JPEG")
    for f in ("Taipei_101_logo.svg", "Mori_Art_Museum_-----.png", "Tokyo_location_map.jpg", "Flag_of_Japan.jpg", "Floor_plan.jpg"):
        assert not photos.is_photo(f), f


def test_a_namesake_in_another_city_is_rejected():
    assert photos.in_city({"lat": 35.71, "lng": 139.79}, BOX, "Tokyo")
    assert not photos.in_city({"lat": 35.03, "lng": 135.63}, BOX, "Tokyo")  # Kyoto's Atago Shrine
    assert photos.in_city({"description": "Contemporary art museum in Tokyo, Japan"}, BOX, "Tokyo")  # no coordinates
    assert not photos.in_city({"description": "Shinto shrine in Kyoto, Japan"}, BOX, "Tokyo")


def test_the_credit_is_plain_text_and_required():
    info = photos.parse_imageinfo({"query": {"pages": [fileinfo("Sensoji_2023.jpg")]}})["Sensoji_2023.jpg"]
    assert info == {"page_url": "https://commons.wikimedia.org/wiki/File:Sensoji_2023.jpg", "artist": "Ann & Bo",
                    "license": "CC BY-SA 4.0", "license_url": "https://cc/by-sa/4.0"}
    pg = {"article": "Sensō-ji", "thumb": "https://upload.wikimedia.org/a.jpg?utm_source=en", "file": "a.jpg"}
    assert photos.make_photo(pg, info)["url"] == "https://upload.wikimedia.org/a.jpg"  # no tracking parameters
    assert photos.make_photo(pg, {**info, "license": ""}) is None  # no licence, no photo
    assert photos.make_photo(pg, None) is None


# ---- the team script ----------------------------------------------------------------------------------------------
def test_add_photos_changes_only_the_photo_fields():
    data = {"label": "Tokyo", "viewbox": BOX, "landmarks": [
        {"name": "Sensō-ji", "aliases": ["Senso-ji", "浅草寺"], "lat": 35.71, "lng": 139.79},
        {"name": "Atago Shrine", "aliases": ["Mount Atago"], "lat": 35.66, "lng": 139.74, "photo": {"url": "old"}},
        {"name": "Kayaba Coffee", "aliases": ["カヤバ珈琲"], "lat": 35.72, "lng": 139.77}]}
    before = json.loads(json.dumps(data))
    pages = {"Sensō-ji": page("Sensō-ji", "Sensoji_2023.jpg", 35.7147, 139.7967),
             "Atago Shrine": page("Atago Shrine", "Atago_Kyoto.jpg", 35.03, 135.63)}  # the Kyoto namesake
    calls = []
    with httpx.Client(transport=wiki_transport(pages, {"File:Sensoji_2023.jpg": fileinfo("Sensoji_2023.jpg")}, calls)) as c:
        n = bc.add_photos(data, c, pause=0)
    assert n == 1 and calls == ["pageimages|coordinates|description", "imageinfo"]  # one batch each
    s = data["landmarks"][0]["photo"]
    assert s["article"] == "Sensō-ji" and s["artist"] == "Ann & Bo" and s["license"] == "CC BY-SA 4.0"
    assert "photo" not in data["landmarks"][1]  # the old photo goes: the only article found is in another city
    assert "photo" not in data["landmarks"][2]  # no article, no guessing
    for lm, old in zip(data["landmarks"], before["landmarks"]):
        assert {k: v for k, v in lm.items() if k != "photo"} == {k: v for k, v in old.items() if k != "photo"}
    assert bc.landmark_titles(data["landmarks"][0]) == ["Sensō-ji", "Senso-ji"]  # Latin-script aliases only


@pytest.mark.parametrize("key", ["taipei", "tokyo"])
def test_the_committed_city_photos_are_credited_commons_images(key):
    lms = config.load_city(key)["landmarks"]
    with_photo = [lm for lm in lms if lm.get("photo")]
    assert len(with_photo) >= 40, key
    for lm in with_photo:
        p = lm["photo"]
        assert p["url"].startswith("https://") and "wikimedia.org/" in p["url"] and "?" not in p["url"], lm["name"]
        assert p["page_url"].startswith("https://commons.wikimedia.org/wiki/File:"), lm["name"]
        assert p["artist"] and p["license"] and p["article"], lm["name"]
        assert photos.is_photo(p["url"].rsplit("/", 1)[-1].split("px-", 1)[-1]), lm["name"]


# ---- the mission ----------------------------------------------------------------------------------------------------
def test_a_mission_at_a_landmark_gets_its_photo_in_mock_mode():
    c = TestClient(app)
    c.post("/trips", json={"name": "Tokyo", "city": "tokyo"})
    city = config.load_city("tokyo")
    by_name = {normalise_place(lm["name"]): lm for lm in city["landmarks"]}
    got = 0
    for card in c.get("/board").json()["board"]:
        qid = card["candidate"]["quest_id"]
        cand = next(x["candidate"] for x in c.post(f"/quests/{qid}/details").json()["board"] if x["candidate"]["quest_id"] == qid)
        lm = by_name.get(normalise_place(cand["place_query"]))
        expected = lm.get("photo") if lm else None
        assert cand["photo"] == expected, cand["place_query"]
        got += expected is not None
    assert got >= 1


def test_the_landmark_photo_needs_the_same_place_not_a_neighbour():
    city = {"landmarks": [{"name": "Meiji Shrine", "aliases": ["明治神宮"], "photo": {"url": "u"}}]}
    assert details.landmark_photo(city, ["Meiji Shrine"]) == {"url": "u"}
    assert details.landmark_photo(city, [None, "明治神宮"]) == {"url": "u"}
    assert details.landmark_photo(city, ["Meiji Shrine Museum"]) is None  # fuzzy matching is not enough for a photo


def test_real_mode_falls_back_to_the_places_own_article(monkeypatch, tmp_path):
    pages = {"Hoshinoya Tokyo": page("Hoshinoya Tokyo", "Hoshinoya.jpg", 35.69, 139.76)}
    r = research.Research(tmp_path / "cache.json", "test-agent", transport=wiki_transport(pages, {"File:Hoshinoya.jpg": fileinfo("Hoshinoya.jpg")}))
    monkeypatch.setattr(research, "make_research", lambda: r)
    srcs = [research.Source("S1", "Some film", "u", "t", "wikipedia", "card"),
            research.Source("S2", "Hoshinoya Tokyo", "u", "t", "wikipedia", "Hoshinoya Tokyo")]
    city = {"viewbox": BOX, "label": "Tokyo", "landmarks": []}
    p = details.research_photo(srcs, "Hoshinoya Tokyo", city)
    assert p["article"] == "Hoshinoya Tokyo" and p["license"] == "CC BY-SA 4.0"
    calls = r.http_calls
    assert details.research_photo(srcs, "Hoshinoya Tokyo", city) == p and r.http_calls == calls  # cached
    assert details.research_photo(srcs, "Somewhere else", city) is None  # only the place's own article
    other = [research.Source("S1", "Hoshinoya Tokyo", "u", "t", "wikipedia", "Qingshan Temple")]
    assert details.research_photo(other, "Qingshan Temple", city) is None  # the search found an article about another place
    monkeypatch.setattr(research, "make_research", lambda: None)  # mock mode / research off: no live lookup
    assert details.research_photo(srcs, "Hoshinoya Tokyo", city) is None
