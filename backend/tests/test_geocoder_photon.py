"""Phase 2 fixes, DECISIONS #83: Photon first (parallel), Nominatim fallback, areas are not places. No network: MockTransport.

The fake responses copy the shape of real Photon replies captured on 19 Nov 2026 (GeoJSON features with osm_key / osm_value).
"""
from __future__ import annotations

import threading
import time

import httpx
import pytest

from app import config
from app.models import Candidate, Trip
from app.verifier import CACHE_VERSION, Geocoder, Pool, best_of, is_broad, loose, name_matches, romanise, verify


@pytest.fixture
def city():
    return config.load_city("taipei")


def feature(name, key, value, lat=25.03, lng=121.5):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lng, lat]},
            "properties": {"name": name, "osm_key": key, "osm_value": value, "type": "house"}}


PHOTON = {
    "Raohe Street Night Market": [feature("Raohe St. Night Market (Bade)", "highway", "bus_stop", 25.0505, 121.5770),
                                  feature("Raohe Night Market", "amenity", "marketplace", 25.0510, 121.5775)],
    "Taipei": [feature("Taipei", "place", "city", 25.0375, 121.5637)],
    "Ximending": [feature("Ximending", "place", "village", 25.0421, 121.5081)],
    "Longshan Temple": [feature("Longshan Temple", "railway", "station", 25.0353, 121.4996)],
    "Dihua Street": [feature("Dihua Street Section 1", "highway", "residential", 25.0563, 121.5100)],
}


def photon_handler(calls, delay=0.0, fail=False):
    lock = threading.Lock()
    state = {"now": 0, "max": 0}

    def h(request):
        if "nominatim" in str(request.url):
            calls.append(("nominatim", dict(request.url.params)["q"]))
            return httpx.Response(200, json=[])
        q = dict(request.url.params)["q"]
        with lock:
            calls.append(("photon", q))
            state["now"] += 1
            state["max"] = max(state["max"], state["now"])
        time.sleep(delay)
        with lock:
            state["now"] -= 1
        if fail:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, json={"type": "FeatureCollection", "features": PHOTON.get(q, [])})

    h.state = state
    return h


def geo(city, tmp_path, handler, parallel=4):
    return Geocoder(city, tmp_path / "geo_cache.json", "test-agent/1.0", mock=False, transport=httpx.MockTransport(handler),
                    provider="photon", photon_url="https://photon.test", parallel=parallel, sleep=lambda s: None)


def test_areas_are_not_places_but_named_neighbourhoods_are():
    assert is_broad("place", "city") and is_broad("boundary", "administrative") and is_broad("landuse", "residential")
    assert is_broad("place", "suburb") and not is_broad("place", "village") and not is_broad("place", "quarter")
    assert not is_broad("amenity", "marketplace") and not is_broad("highway", "residential")


def test_venues_beat_streets_and_transport():
    rows = [(1, 1, "stop", "highway", "bus_stop", ""), (2, 2, "street", "highway", "residential", ""),
            (3, 3, "market", "amenity", "marketplace", "")]
    assert best_of(rows) == (3, 3, "market", False)
    assert best_of(rows[:2]) == (2, 2, "street", False)
    assert best_of([(1, 1, "Taipei", "place", "city", "")]) == (1, 1, "Taipei", True)
    assert best_of([]) is None


def test_a_batch_is_looked_up_in_parallel_within_the_limit(city, tmp_path):
    calls = []
    h = photon_handler(calls, delay=0.05)
    g = geo(city, tmp_path, h, parallel=3)
    names = list(PHOTON)
    out = g.geocode_many(names)
    assert {q for kind, q in calls if kind == "photon"} == set(names)
    assert 1 < h.state["max"] <= 3  # really parallel, never above GEO_PARALLEL
    assert out["Raohe Street Night Market"].osm_name == "Raohe Night Market"  # the market, not the bus stop
    assert out["Ximending"].osm_name == "Ximending" and not out["Ximending"].broad
    assert out["Taipei"].broad and out["Dihua Street"].source == "photon"


def test_photon_request_carries_the_area_bias_and_agent(city, tmp_path):
    seen = []

    def h(request):
        seen.append(request)
        return httpx.Response(200, json={"features": PHOTON["Ximending"]})
    g = geo(city, tmp_path, h)
    g.geocode("Ximending", ("city", city["viewbox"]), (25.03, 121.56))
    p = dict(seen[0].url.params)
    vb = city["viewbox"]
    assert p["bbox"] == f"{vb['west']},{vb['south']},{vb['east']},{vb['north']}" and p["lat"] == "25.03000" and p["limit"] == "6"
    assert seen[0].headers["user-agent"] == "test-agent/1.0"


def test_a_photon_miss_falls_back_to_nominatim_and_a_failure_too(city, tmp_path):
    calls = []
    g = geo(city, tmp_path, photon_handler(calls))
    assert g.geocode("Atlantis Palace") is None
    assert calls == [("photon", "Atlantis Palace"), ("nominatim", "Atlantis Palace, Taipei")]
    calls.clear()
    g2 = geo(city, tmp_path / "other", photon_handler(calls, fail=True))
    r = g2.geocode("Longshan Temple")  # Photon down, Nominatim empty: the landmark list still knows it
    assert r.source == "landmark" and ("nominatim", "Longshan Temple, Taipei") in calls


def test_results_are_cached_and_never_feed_the_ai(city, tmp_path):
    calls = []
    g = geo(city, tmp_path, photon_handler(calls))
    g.geocode_many(["Ximending", "Taipei"])
    n = len(calls)
    again = g.geocode_many(["Ximending", "Taipei"])
    assert len(calls) == n and again["Ximending"].source == "cache" and again["Taipei"].broad  # broad is remembered too


def test_a_legacy_cache_entry_is_looked_up_again_once(city, tmp_path):
    """DECISIONS #109: entries written before the stricter place match may hold a wrong place (Jingmei -> Shilin)."""
    import json

    (tmp_path / "geo_cache.json").write_text('{"taipei|ximending": {"lat": 1.0, "lng": 1.0, "osm_name": "Somewhere Else"}}')
    calls = []
    g = geo(city, tmp_path, photon_handler(calls))
    r = g.geocode("Ximending")
    assert calls == [("photon", "Ximending")] and r.osm_name == "Ximending"
    saved = json.loads((tmp_path / "geo_cache.json").read_text())["taipei|ximending"]
    assert saved["v"] == CACHE_VERSION
    g2 = geo(city, tmp_path, lambda r: (_ for _ in ()).throw(AssertionError("no request expected")))
    assert g2.geocode("Ximending").source == "cache"  # a current entry is used as before


def test_wrong_places_from_the_live_run_are_rejected():
    """Real cases from docs/LIVE_LEARNERS_REPORT.md (23 Nov 2026)."""
    cw = frozenset({"taipei", "taiwan", "city"})
    row = lambda name, key="amenity", value="marketplace": (25.0, 121.5, name, key, value, "")  # noqa: E731
    assert best_of([row("Shilin Tourist Night Market")], "Jingmei Night Market", cw) is None
    assert best_of([row("Shengkeng Old Street", "highway", "pedestrian")], "Jiufen Old Street", cw) is None
    assert best_of([row("Museum of Contemporary Art Taipei", "tourism", "museum")], "Museum of Jade Art", cw) is None
    assert best_of([row("Huaxi Night Market")], "Huaxi Street Night Market", cw)[2] == "Huaxi Night Market"
    assert best_of([row("Taipei Fine Arts Museum", "tourism", "museum")], "Taipei Fine Arts Museum", cw) is not None
    # not a venue: the supercharger and the trail's map board lose to the park, and alone they are no match at all
    park = best_of([row("Taipei Expo Park Supercharger", "amenity", "charging_station"),
                    row("Taipei Expo Park", "leisure", "park")], "Taipei Expo Park", cw)
    assert park[2] == "Taipei Expo Park"
    assert best_of([row("Taipei Grand Trail Section 5 Guide Map", "tourism", "information")], "Taipei Grand Trail", cw) is None


def test_the_verifier_drops_an_area_with_a_reason(city, tmp_path):
    calls = []
    g = geo(city, tmp_path, photon_handler(calls))
    cands = [Candidate(quest_id="q1", title="Somewhere in Taipei", place_query="Taipei", bubble_ids=["b_a"], llm_role="exploit"),
             Candidate(quest_id="q2", title="Market", place_query="Raohe Street Night Market", bubble_ids=["b_a"], llm_role="exploit")]
    vr = verify(cands, Pool({"b_a"}, set()), Trip(trip_id="t", city="taipei"), g)
    assert [c.quest_id for c in vr.survivors] == ["q2"]
    drop = next(a for a in vr.audit if a["status"] == "dropped")
    assert drop["reason"] == "too broad: an area, not a place (Taipei)" and drop["stage"] == "geocode"
    kept = next(a for a in vr.audit if a["status"] == "kept")
    assert kept["source"] == "photon"


def test_the_retry_is_told_to_name_a_venue():
    from app.board import retry_variables

    v = retry_variables([{"status": "dropped", "title": "T", "place_query": "Taipei", "role": "exploit",
                          "reason": "too broad: an area, not a place (Taipei)"}], {"exploit": 1})
    assert "one specific venue" in v["fix_hints"]


def test_geo_mock_still_never_touches_the_network(city, tmp_path):
    g = Geocoder(city, tmp_path / "geo_cache.json", "x", mock=True, provider="photon",
                 transport=httpx.MockTransport(lambda r: (_ for _ in ()).throw(AssertionError("network"))))
    assert g.geocode_many(["Longshan Temple", "Nowhere"]) == {"Longshan Temple": g.geocode("Longshan Temple"), "Nowhere": None}
    assert g.photon_calls == 0 and g.http_calls == 0


def test_a_name_that_says_area_is_an_area_and_fuzzy_mismatches_are_refused():
    from app.verifier import name_matches, names_an_area

    assert names_an_area("Daan District") and names_an_area("Taipei City") and not names_an_area("Taipei City Hall")
    city_words = {"taipei", "taiwan", "city"}
    assert not name_matches("Taipei City Urban Garden", "Urban Redevelopment office, New Taipei City Government", city_words)
    assert name_matches("Raohe Street Night Market", "Raohe Night Market", city_words)
    assert not name_matches("National Palace Museum", "國立故宮博物院", city_words)  # translated: the landmark list places it (#111)
    assert best_of([(1, 1, "Taipei Main Station", "railway", "station", "")], "Taipei City", frozenset(city_words))[3] is True


def test_the_nominatim_fallback_has_a_time_budget(city, tmp_path):
    clock = {"t": 0.0}
    calls = []

    def h(request):
        if "nominatim" in str(request.url):
            calls.append(dict(request.url.params)["q"])
            clock["t"] += 4.0  # a slow Nominatim answer
            return httpx.Response(200, json=[])
        return httpx.Response(200, json={"features": []})  # Photon finds nothing for any of them

    g = Geocoder(city, tmp_path / "geo_cache.json", "x", mock=False, transport=httpx.MockTransport(h), provider="photon",
                 photon_url="https://photon.test", clock=lambda: clock["t"], sleep=lambda s: None, fallback_budget_s=6.0)
    unchecked: set[str] = set()
    out = g.geocode_many(["Nowhere A", "Nowhere B", "Nowhere C", "Nowhere D"], unchecked=unchecked)
    assert len(calls) == 2 and all(v is None for v in out.values())  # 2 fallbacks fit in 6 s, the rest wait for next time
    assert unchecked == {"Nowhere C", "Nowhere D"}  # not checked, which is not the same as not found (#115)
    import json as _j
    cached = _j.loads((tmp_path / "geo_cache.json").read_text())
    assert len(cached) == 2  # only the names really asked are cached as misses; the others are retried next board


def test_photon_down_is_skipped_for_a_while(city, tmp_path, monkeypatch):
    from app import verifier

    monkeypatch.setattr(verifier, "_PHOTON_DOWN_UNTIL", {})
    monkeypatch.setattr(verifier, "PHOTON_STATS", {"lookups": 0, "failed": 0, "skipped": 0})
    calls = []

    def refused(request):
        calls.append(str(request.url))
        if "photon" in str(request.url):
            raise httpx.ConnectError("refused")
        return httpx.Response(200, json=[])

    g = geo(city, tmp_path, refused)
    g.geocode_many(["Nowhere A", "Nowhere B"])
    assert sum("photon" in c for c in calls) == 2
    g2 = geo(city, tmp_path / "x", refused)
    g2.geocode_many(["Nowhere C"])
    assert sum("photon" in c for c in calls) == 2  # the breaker is open: straight to the fallbacks
    assert verifier.PHOTON_STATS == {"lookups": 2, "failed": 2, "skipped": 1}  # the live reports show the outage (#116)


def test_the_city_name_or_an_area_name_is_never_a_fuzzy_landmark(city, tmp_path, monkeypatch):
    from app import verifier

    monkeypatch.setattr(verifier, "_PHOTON_DOWN_UNTIL", {})
    g = geo(city, tmp_path, lambda r: httpx.Response(200, json=[] if "nominatim" in str(r.url) else {"features": []}))
    out = g.geocode_many(["Taipei", "Xinyi District", "Taipei 101"])
    assert out["Taipei"].broad and out["Xinyi District"].broad
    assert out["Taipei 101"].source == "landmark" and not out["Taipei 101"].broad


# ---- Chinese-only names are compared by sound (DECISIONS #111; cases from the live run of 23 Nov 2026) -----------------
@pytest.mark.parametrize("query,name", [
    ("The Red House", "小紅厝月經博物館"),            # a translated name: cannot be checked by sound
    ("Chen San Ding", "國父百年誕辰紀念館"),          # one syllable in common is not the place
    ("Tea House", "茶館"),                            # no proper-name word to check
    ("Taipei Confucius Temple", "臺北孔廟"),          # translated: the landmark list places it
    ("Meiji Shrine", "とうきょう"),                   # kana: no syllables
])
def test_a_chinese_only_name_that_does_not_sound_like_the_query_is_rejected(query, name):
    assert not name_matches(query, name, {"taipei"})


@pytest.mark.parametrize("query,name", [
    ("Xiangshan Park", "象山"), ("Jingmei Night Market", "景美夜市"), ("Lungshan Temple", "龍山寺"),
    ("Dadaocheng Wharf", "大稻埕碼頭"), ("Hsimenting", "西門町"),
])
def test_a_chinese_only_name_that_sounds_like_the_query_passes(query, name):
    assert name_matches(query, name, {"taipei"})


def test_romanise_and_loose_spellings():
    assert romanise("景美夜市") == ["jing", "mei", "ye", "shi"] and romanise("とうきょう") == []
    assert loose("Lungshan") == loose("longshan") and loose("Hsimen") == loose("ximen") and loose("Taipei") == loose("taibei")
    assert loose("Tsai") == loose("cai") and loose("Shih") == loose("shi")


def test_a_wrong_chinese_only_result_falls_back_to_the_landmark_or_nothing(city, tmp_path):
    def h(request):
        q = request.url.params.get("q", "")
        if "photon" in str(request.url):
            return httpx.Response(200, json={"features": [feature("國父百年誕辰紀念館", "tourism", "museum")]})
        return httpx.Response(200, json=[])
    g = geo(city, tmp_path, h)
    r = g.geocode("Longshan Temple")  # a curated landmark: placed at its own coordinates, not at the wrong museum
    assert r.source == "landmark" and r.osm_name == "Longshan Temple"
    assert g.geocode("Chen San Ding") is None


def test_names_in_han_characters_get_their_own_cache_entry(city, tmp_path):
    """DECISIONS #145 (found by the H3 place check): CJK names normalise to "", so they all shared one cache key and the
    first one looked up answered for every other ('士林夜市' came back as a mailbox at Longshan Temple)."""
    g = geo(city, tmp_path, photon_handler([]))
    assert g._key("龍山寺") != g._key("士林夜市")
    assert g._key("龍山寺") == g._key(" 龍山寺 ")
    assert g._key("Longshan Temple") == "taipei|longshan temple"  # Latin names: the key is unchanged
