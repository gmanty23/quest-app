"""Any city: search, the city file, the background enrichment and the routes. Offline: fake Photon / Wikipedia / Wikivoyage."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import any_city, config, state as state_mod
from app.any_city import CityMatch, language_for, timezone_for
from app.main import app
from app.verifier import fold_kinds, name_matches

VALENCIA = CityMatch(name="Valencia", state="Valencian Community", country="Spain", countrycode="es", lat=39.4699, lng=-0.3763,
                     extent=[-0.4325, 39.5666, -0.2757, 39.2784], osm_id=344953)


def feature(name, cc, country, state="", lat=1.0, lng=2.0, osm_id=1, extent=None):
    p = {"name": name, "countrycode": cc, "country": country, "state": state, "osm_id": osm_id}
    return {"geometry": {"coordinates": [lng, lat]}, "properties": {**p, "extent": extent} if extent else p}


def photon(by_kind):
    """A fake map: answers by the kind of place asked for ("place:city" / "place:village")."""
    def handler(req: httpx.Request) -> httpx.Response:
        kind = req.url.params.get_list("osm_tag")[0]
        return httpx.Response(200, json={"features": by_kind.get(kind, [])})
    return httpx.MockTransport(handler)


# ---- search
def test_search_keeps_namesakes_apart_and_drops_repeats():
    t = photon({"place:city": [feature("Valencia", "ES", "Spain", "Valencian Community"), feature("Valencia", "VE", "Venezuela", "Carabobo"),
                               feature("Valencia", "ES", "Spain", "Valencian Community", osm_id=9)]})
    found = any_city.search("valencia", t)
    assert [(m.country, m.countrycode) for m in found] == [("Spain", "es"), ("Venezuela", "ve")]


def test_a_village_is_found_when_only_lookalike_towns_exist():
    t = photon({"place:city": [feature("El Arenal", "SV", "El Salvador")], "place:village": [feature("El Chalten", "AR", "Argentina")]})
    assert [m.name for m in any_city.search("el chaltén", t)] == ["El Chalten"]
    assert [m.name for m in any_city.search("el arenal", t)] == ["El Arenal"]


def test_search_says_when_the_map_does_not_answer():
    with pytest.raises(any_city.CitySearchError):
        any_city.search("paris", httpx.MockTransport(lambda r: httpx.Response(503)))
    assert any_city.search(" x ") == []


# ---- tables
@pytest.mark.parametrize("cc, places, tag, romanisation", [
    ("es", ("",), "es", "say it"), ("ca", ("Quebec", "Montreal"), "fr", "say it"), ("ca", ("Ontario", "Toronto"), "en", "say it"),
    ("ch", ("Geneva",), "fr", "say it"), ("cn", ("Hong Kong", "Hong Kong"), "zh-HK", "jyutping"), ("cn", ("Beijing",), "zh-Hans", "pinyin"),
    ("et", ("Addis Ababa",), "am", "romanised"), ("ee", ("Tallinn",), "et", "say it"), ("in", ("Tamil Nadu", "Chennai"), "ta", "romanised"),
    ("zz", ("Nowhere",), "en", "say it")])
def test_language_by_country_and_region(cc, places, tag, romanisation):
    lang = language_for(cc, *places)
    assert (lang["tag"], lang["romanisation"]) == (tag, romanisation)
    assert all(lang.values())


@pytest.mark.parametrize("cc, lat, lng, zone", [
    ("es", 39.47, -0.38, "Europe/Madrid"), ("es", 28.1, -15.4, "Atlantic/Canary"), ("us", 34.05, -118.24, "America/Los_Angeles"),
    ("us", 40.7, -74.0, "America/New_York"), ("in", 13.08, 80.27, "Asia/Kolkata"), ("au", -33.87, 151.2, "Australia/Sydney")])
def test_timezone_is_the_nearest_of_the_country(cc, lat, lng, zone):
    assert timezone_for(cc, lat, lng) == zone


# ---- the city file
def test_the_city_file_has_what_a_board_needs(mock_env):
    c = any_city.city_file(VALENCIA, "k")
    assert c["prompt_name"] == "Valencia, Spain" and c["custom"] and c["timezone"] == "Europe/Madrid"
    b = c["viewbox"]
    assert b["south"] < 39.4699 < b["north"] and b["west"] < -0.3763 < b["east"]
    assert (b["north"] - b["south"]) * 110.574 / 2 == pytest.approx(15, abs=0.2)  # 16 km on the map, capped at 15
    us = any_city.city_file(CityMatch(name="Springfield", state="Illinois", country="United States", countrycode="us", lat=39.8, lng=-89.6), "k")
    assert us["prompt_name"] == "Springfield, Illinois, United States"
    sg = any_city.city_file(CityMatch(name="Singapore", country="Singapore", countrycode="sg", lat=1.3, lng=103.8), "k")
    assert sg["prompt_name"] == "Singapore"


def test_namesakes_get_their_own_file_and_a_curated_city_keeps_its_own(mock_env):
    a = any_city.create(VALENCIA)
    b = any_city.create(VALENCIA.model_copy(update={"country": "Venezuela", "countrycode": "ve", "lat": 10.2, "lng": -68.0, "osm_id": 5}))
    assert a != b and config.list_cities() == ["taipei", "tokyo", *sorted([a, b])]
    assert any_city.create(VALENCIA) == a  # adding it twice is the same city
    assert config.city_prompt_name(a) == "Valencia, Spain" and config.city_label(a) == "Valencia"
    assert any_city.create(CityMatch(name="Taipei", country="Taiwan", countrycode="tw", lat=25.04, lng=121.56)) == "taipei"
    assert config.city_prompt_name("taipei") == "Taipei"


def test_a_name_with_no_latin_letters_or_path_signs_is_safe(mock_env):
    for name in ("東京", "../../etc", "a/b"):
        key = any_city.create(CityMatch(name=name, countrycode="jp", lat=-10, lng=-20))
        assert key and "/" not in key and "." not in key
        assert (config.custom_cities_dir() / f"{key}.json").exists()


# ---- the guide
VOYAGE = """Valencia is a charming old city and the capital of the region, loved for its light. It has two names.
== Eat ==
=== Budget ===
1 Some Bar, Carrer Major 5, ☏ +34 963 000 000. Mon-Sat 10:00-20:00 and it is a long enough line to be read as prose here.
Paella was born here and people eat it at lunch, never at dinner, and usually on Sundays. A menu costs €12 in most places. Tiger nut milk is the local drink of the summer.
== Sleep ==
There are many hotels in the old town and all of them are lovely and quiet, or so they say.
"""


def test_the_guide_quotes_sentences_and_skips_listings_prices_and_hotels():
    lines = any_city.guide_lines("Valencia", VOYAGE, "Spain", "== Respect ==\nSpaniards are warm and direct, and they greet shopkeepers when they walk into a small shop.")
    assert [x.split(":")[0] for x in lines] == ["About Valencia", "Food", "Etiquette"]
    assert "Paella was born here" in lines[1] and "€" not in lines[1] and "☏" not in lines[1] and "Tiger nut" in lines[1]


def wiki(fail=()):
    """Fake Wikipedia + Wikivoyage for one city with two places."""
    def handler(req: httpx.Request) -> httpx.Response:
        q, host = req.url.params, req.url.host
        what = q.get("list") or q.get("prop", "")
        if (host, what) in fail:
            return httpx.Response(500)
        if host == "en.wikivoyage.org":
            if what == "geosearch":
                return httpx.Response(200, json={"query": {"geosearch": [{"title": "Valencia/Ruzafa"}, {"title": "Valencia"}]}})
            return httpx.Response(200, json={"query": {"pages": [{"title": q["titles"], "extract": VOYAGE if q["titles"] == "Valencia" else ""}]}})
        if what == "search":
            return httpx.Response(200, json={"query": {"search": [{"pageid": 1}, {"pageid": 2}, {"pageid": 3}]}})
        if what == "langlinks|coordinates":
            return httpx.Response(200, json={"query": {"pages": [{"coordinates": [{"lat": 39.47, "lon": -0.37}], "langlinks": [{"title": "València (ciudad)"}]}]}})
        if what.startswith("coordinates|description"):
            return httpx.Response(200, json={"query": {"pages": [
                {"pageid": 2, "title": "Silk Exchange", "description": "Civil building in Valencia", "coordinates": [{"lat": 39.474, "lon": -0.378}], "langlinks": [{"title": "Lonja de la Seda"}]},
                {"pageid": 1, "title": "Valencia Cathedral", "description": "Cathedral in Valencia", "coordinates": [{"lat": 39.475, "lon": -0.375}]},
                {"pageid": 3, "title": "2008 European Grand Prix", "description": "Formula One race", "coordinates": [{"lat": 39.46, "lon": -0.33}]}]}})
        return httpx.Response(200, json={"query": {"pages": []}})
    return httpx.MockTransport(handler)


def test_enrich_adds_places_names_and_a_credited_guide(mock_env):
    key = any_city.create(VALENCIA)
    assert any_city.enrich(key, wiki())
    c = config.load_city(key)
    assert c["ready"] and c["local_name"] == "València"
    assert [x["name"] for x in c["landmarks"]] == ["Valencia Cathedral", "Silk Exchange"]  # best known first, no events
    assert "Lonja de la Seda" in c["landmarks"][1]["aliases"]
    assert c["guide"] and c["guide_sources"][0]["url"] == "https://en.wikivoyage.org/wiki/Valencia"


def test_one_source_down_keeps_the_rest_and_is_tried_again(mock_env):
    key = any_city.create(VALENCIA)
    assert not any_city.enrich(key, wiki(fail={("en.wikivoyage.org", "geosearch")}))
    c = config.load_city(key)
    assert c["landmarks"] and not c["guide"] and not c["ready"]
    assert any_city.enrich(key, wiki()) and config.load_city(key)["guide"]


def test_offline_mode_never_starts_background_work(mock_env):
    assert any_city.start_enrich(any_city.create(VALENCIA)) is None
    any_city.wait_ready("taipei")


# ---- matching names across languages
@pytest.mark.parametrize("asked, found", [
    ("Central Market", "Mercat Central"), ("Plaza de la Virgen", "Plaça de la Virgen"), ("Monforte Garden", "Jardí de Monforte"),
    ("Church of Saint Nicholas", "Église Saint Nicholas"), ("Marienplatz", "Marienplatz"),
    ("Taverna Klimataria", "Ταβέρνα Κληματαριά"), ("Zhenski Pazar", "Женски пазар"), ("Anafiotika", "Αναφιώτικα")])
def test_kinds_of_place_match_across_languages(asked, found):
    assert name_matches(asked, found, {"valencia"}, by_sound=False, fold=True)


def test_folding_does_not_join_different_places():
    assert fold_kinds("Mercat de Colón") == "market colon"
    assert not name_matches("Mercado de Colón", "Mercat Central", {"valencia"}, by_sound=False, fold=True)
    assert not name_matches("Benaki Museum", "Μουσείο Ακρόπολης", {"athens"}, by_sound=False, fold=True)
    assert not name_matches("Central Market", "Mercat Central", {"valencia"})  # curated cities: exactly as before


# ---- routes
@pytest.fixture
def client(mock_env, monkeypatch):
    monkeypatch.setenv("GEO_MOCK", "0")
    config.get_settings.cache_clear()
    monkeypatch.setattr(any_city, "start_enrich", lambda key: None)
    state_mod.reset_store()
    yield TestClient(app)
    config.get_settings.cache_clear()


def test_add_a_city_and_travel_there(client, monkeypatch):
    monkeypatch.setattr(any_city, "search", lambda q: [VALENCIA])
    found = client.get("/cities/search", params={"q": "valencia"}).json()
    d = client.post("/cities", json=found[0]).json()
    assert d["label"] == "Valencia" and d["custom"] and d["region"] == "Your cities"
    s = client.post("/trips", json={"city": d["key"]}).json()
    assert s["trip"]["city"] == d["key"] and s["trip"]["name"] == "Valencia" and not s["needs_destination"]
    assert d["key"] in s["cities"] and s["city_center"]["label"] == "Valencia"
    assert [x["custom"] for x in s["destinations"]] == [False, False, True]


def test_the_search_explains_a_map_failure(client, monkeypatch):
    def down(q):
        raise any_city.CitySearchError("The map search did not answer.")
    monkeypatch.setattr(any_city, "search", down)
    r = client.get("/cities/search", params={"q": "valencia"})
    assert r.status_code == 503 and "did not answer" in r.json()["detail"]


def test_simulated_mode_explains_why_it_has_two_cities(mock_env):
    state_mod.reset_store()
    c = TestClient(app)
    assert c.get("/cities/search", params={"q": "x"}).status_code == 409
    assert "GEO_MOCK=0" in c.post("/cities", json=json.loads(VALENCIA.model_dump_json())).json()["detail"]
