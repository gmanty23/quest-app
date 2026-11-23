import json

import httpx
import pytest

from app import config
from app.models import Anchor, Candidate, Constraint, Trip
from app.verifier import (
    Geocoder, Pool, business_checks, distance_filter, hard_filters, haversine, match_landmark, verify,
)

CITY = None


@pytest.fixture
def city():
    return config.load_city("taipei")


def cand(qid="q1", place="Longshan Temple", ids=("b_a",), role="exploit", indoor=False, social=2, cost="budget", **kw):
    return Candidate(quest_id=qid, title=f"T {qid}", place_query=place, bubble_ids=list(ids), llm_role=role,
                     main_mission="m", indoor=indoor, social_level=social, cost_tier=cost, **kw)


def trip(**kw):
    return Trip(trip_id="t", city="taipei", **kw)


POOL = Pool(favourite_ids={"b_a", "b_b"}, probe_ids={"b_p", "b_q"})


# ---- haversine
def test_haversine_known_values():
    assert haversine(0, 0, 0, 1) == pytest.approx(111.195, abs=0.01)  # 1 degree of longitude at the equator
    assert haversine(25.0339, 121.5645, 25.0339, 121.5645) == 0.0
    assert haversine(25.0339, 121.5645, 25.0478, 121.5170) == pytest.approx(5.0, abs=0.3)  # Taipei 101 -> Main Station
    assert haversine(10, 20, 30, 40) == pytest.approx(haversine(30, 40, 10, 20))


# ---- business checks
@pytest.mark.parametrize("c,seen,reason", [
    (cand(ids=()), set(), "no interest matches this quest"),
    (cand(ids=("b_a", "b_b", "b_a", "b_b")), set(), "more than 3 interests"),
    (cand(ids=("b_p", "b_q"), role="probe"), set(), "probe must use exactly 1"),  # two probe interests
    (cand(ids=("b_zzz",)), set(), "not in the prompt pool"),
    (cand(role="probe", ids=("b_a",)), set(), "probe must use exactly 1 probe"),
    (cand(role="probe", ids=("b_p", "b_q")), set(), "probe must use exactly 1 probe"),
    (cand(role="exploit", ids=("b_p",)), set(), "exploit must use favourites"),
    (cand(place="Longshan Temple!"), {"longshan temple"}, "already seen"),
])
def test_business_rejections(c, seen, reason):
    ok, audit = business_checks([c], POOL, seen)
    assert ok == [] and reason in audit[0]["reason"] and audit[0]["status"] == "dropped"


def test_business_accepts_and_dedupes_batch():
    cs = [cand("q1", ids=("b_a",)), cand("q2", ids=("b_a", "b_b"), place="Shilin Night Market"),
          cand("q3", role="probe", ids=("b_p",), place="Taipei 101"), cand("q4", place="longshan temple")]
    ok, audit = business_checks(cs, POOL, set())
    assert [c.quest_id for c in ok] == ["q1", "q2", "q3"]
    assert audit[0]["reason"] == "duplicate place in batch"


# ---- hard filters
@pytest.mark.parametrize("t,c,kept", [
    (trip(social_battery=1), cand(social=2), False),
    (trip(social_battery=1), cand(social=1), True),
    (trip(social_battery=3), cand(social=3), True),
    (trip(session_constraints=[Constraint(text="Raining", kind="raining")]), cand(indoor=False), False),
    (trip(session_constraints=[Constraint(text="Raining", kind="raining")]), cand(indoor=True), True),
    (trip(session_constraints=[Constraint(text="cheap", kind="budget_only")]), cand(cost="mid"), False),
    (trip(session_constraints=[Constraint(text="cheap", kind="budget_only")]), cand(cost="free"), True),
    (trip(session_constraints=[Constraint(text="Want to shop", kind="soft")]), cand(indoor=False, cost="high"), True),
])
def test_hard_filters_table(t, c, kept):
    ok, audit = hard_filters([c], t)
    assert bool(ok) is kept and (kept or audit[0]["stage"] == "hard_filter")


# ---- landmark matching
def test_match_landmark(city):
    assert match_landmark(city, "Longshan Temple")["name"] == "Longshan Temple"
    assert match_landmark(city, "lungshan temple")["name"] == "Longshan Temple"  # alias
    assert match_landmark(city, "The famous Shilin Night Market area")["name"] == "Shilin Night Market"
    assert match_landmark(city, "Elephant Mountain")["name"] == "Elephant Mountain Trailhead"
    assert match_landmark(city, "Atlantis Underwater Palace") is None
    assert match_landmark(city, "") is None


# ---- geocoder
class Clock:
    def __init__(self):
        self.t, self.sleeps = 100.0, []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def geocoder(city, tmp_path, handler=None, mock=False, clock=None):
    clock = clock or Clock()
    transport = httpx.MockTransport(handler) if handler else None
    return Geocoder(city, tmp_path / "geo_cache.json", "test-agent/1.0", mock=mock, transport=transport,
                    clock=clock.now, sleep=clock.sleep), clock


def ok_handler(calls):
    def h(request):
        calls.append(request)
        return httpx.Response(200, json=[{"lat": "25.0372", "lon": "121.4999", "name": "Longshan Temple (OSM)", "display_name": "x, y"}])
    return h


def test_geocoder_nominatim_request_and_cache(city, tmp_path):
    calls = []
    g, _ = geocoder(city, tmp_path, ok_handler(calls))
    r = g.geocode("Longshan Temple")
    assert (r.source, r.osm_name, r.lat) == ("nominatim", "Longshan Temple (OSM)", 25.0372)
    req = calls[0]
    assert req.headers["user-agent"] == "test-agent/1.0"
    q = dict(req.url.params)
    assert q["bounded"] == "1" and q["viewbox"] == "121.45,25.21,121.67,24.95" and q["limit"] == "5"  # the best of 5 (DECISIONS #83)
    assert "Longshan Temple" in q["q"] and q["accept-language"] == "en"  # an English name where the map has one
    # same string again (and a normalised variant): cache hit, no HTTP, and it survives a new Geocoder
    assert g.geocode("longshan temple!").source == "cache" and len(calls) == 1
    g2, _ = geocoder(city, tmp_path, ok_handler(calls))
    assert g2.geocode("Longshan Temple").source == "cache" and len(calls) == 1
    assert json.loads((tmp_path / "geo_cache.json").read_text())


def test_geocoder_rate_limit_one_per_second(city, tmp_path):
    calls = []
    g, clock = geocoder(city, tmp_path, ok_handler(calls))
    g.geocode("Longshan Temple")
    g.geocode("Shilin Night Market")
    g.geocode("Taipei 101")
    assert len(calls) == 3 and len(clock.sleeps) == 2 and all(s >= 0.99 for s in clock.sleeps)


def test_geocoder_429_and_network_error_fall_back_without_caching(city, tmp_path):
    g, _ = geocoder(city, tmp_path, lambda r: httpx.Response(429, text="slow down"))
    r = g.geocode("Longshan Temple")
    assert r.source == "landmark" and r.osm_name == "Longshan Temple"
    assert g.geocode("Atlantis") is None

    def boom(request):
        raise httpx.ConnectError("offline")
    g2, _ = geocoder(city, tmp_path, boom)
    assert g2.geocode("Shilin Night Market").source == "landmark"
    assert not (tmp_path / "geo_cache.json").exists()  # failures are not cached: retry next time


def test_geocoder_unknown_everywhere_is_cached_as_miss(city, tmp_path):
    calls = []
    g, _ = geocoder(city, tmp_path, lambda r: (calls.append(r), httpx.Response(200, json=[]))[1])
    assert g.geocode("Atlantis Palace") is None and g.geocode("Atlantis Palace") is None
    assert len(calls) == 1  # never query the same string twice


def test_geocoder_empty_nominatim_but_landmark_known(city, tmp_path):
    g, _ = geocoder(city, tmp_path, lambda r: httpx.Response(200, json=[]))
    assert g.geocode("Longshan Temple").source == "landmark"


def test_geo_mock_never_touches_network(city, tmp_path):
    def forbidden(request):
        raise AssertionError("network used in GEO_MOCK mode")
    g, _ = geocoder(city, tmp_path, forbidden, mock=True)
    assert g.geocode("Longshan Temple").source == "landmark" and g.geocode("Nowhere") is None
    assert g.http_calls == 0 and not (tmp_path / "geo_cache.json").exists()


# ---- distance
def test_distance_filter(city):
    anchor = Anchor(lat=25.0339, lng=121.5645, label="Taipei 101")
    near = cand("n", lat=25.0360, lng=121.5650)  # ~0.24 km
    far = cand("f", lat=25.0478, lng=121.5170)  # ~5 km
    ok, audit, needs = distance_filter([near, far], anchor, [])
    assert [c.quest_id for c in ok] == ["n", "f"] and not needs and far.distance_km == pytest.approx(5.0, abs=0.3)
    ok, audit, _ = distance_filter([near, far], anchor, [Constraint(text="tired", kind="tired")])
    assert [c.quest_id for c in ok] == ["n"] and audit[0]["stage"] == "distance"
    ok, _, _ = distance_filter([near, far], anchor, [Constraint(text="too far", kind="too_far")])
    assert [c.quest_id for c in ok] == ["n"]
    ok, audit, needs = distance_filter([near, far], None, [Constraint(text="tired", kind="tired")])
    assert len(ok) == 2 and needs  # no anchor: the distance filter is skipped and the flag is raised


# ---- whole pipeline
def test_verify_pipeline(city, tmp_path):
    g, _ = geocoder(city, tmp_path, mock=True)
    t = trip(social_battery=2, anchor=Anchor(lat=25.0339, lng=121.5645, label="Taipei 101"),
             seen_places=["shilin night market"], session_constraints=[Constraint(text="Raining", kind="raining")])
    cs = [
        cand("ok", place="Taipei 101", ids=("b_a",), indoor=True),
        cand("seen", place="Shilin Night Market", indoor=True),
        cand("outdoor", place="Daan Forest Park", indoor=False),
        cand("loud", place="Ximending", indoor=True, social=3),
        cand("ghost", place="Atlantis Palace", indoor=True),
        cand("badids", place="Longshan Temple", ids=("b_zzz",), indoor=True),
    ]
    res = verify(cs, POOL, t, g)
    assert [c.quest_id for c in res.survivors] == ["ok"]
    s = res.survivors[0]
    assert (s.osm_name, s.distance_km) == ("Taipei 101", 0.0) and s.lat and s.lng
    reasons = {r["quest_id"]: r["reason"] for r in res.audit if r["status"] == "dropped"}
    assert "already seen" in reasons["seen"] and "raining" in reasons["outdoor"]
    assert "social level" in reasons["loud"] and reasons["ghost"] == "place not found"
    assert "pool" in reasons["badids"] and res.dropped == 5 and not res.needs_anchor
    kept = [r for r in res.audit if r["status"] == "kept"]
    assert kept[0]["place_query"] == "Taipei 101" and kept[0]["source"] == "landmark"
    assert cs[0].lat is None  # inputs are not mutated


def test_verify_without_anchor_flags_it(city, tmp_path):
    g, _ = geocoder(city, tmp_path, mock=True)
    res = verify([cand("a", place="Taipei 101")], POOL, trip(), g)
    assert res.needs_anchor and len(res.survivors) == 1 and res.survivors[0].distance_km is None


def test_a_probe_may_also_carry_favourites_and_exploit_up_to_three():  # DECISIONS #81
    pool = Pool(favourite_ids={"b_a", "b_b", "b_c"}, probe_ids={"b_p", "b_q"})
    ok, audit = business_checks([cand("q1", ids=("b_p", "b_a"), role="probe"),
                                 cand("q2", place="Shilin Night Market", ids=("b_a", "b_b", "b_c"))], pool, set())
    assert [c.quest_id for c in ok] == ["q1", "q2"] and audit == []


# ---- the same venue under two names (DECISIONS #109) --------------------------------------------------------------------
def test_venue_keys_know_the_landmark_behind_a_name(city):
    from app.verifier import landmark_key, venue_keys

    assert landmark_key(city, "Xiangshan Park") == "elephant mountain trailhead"  # alias 'xiangshan' + a kind-of-place word
    assert landmark_key(city, "Confucius Temple") == "taipei confucius temple"
    assert landmark_key(city, "Huaxi Street Night Market") == "huaxi street night market"  # itself, never Raohe
    assert landmark_key(city, "Jingmei Night Market") is None  # shares only kind-of-place words with the landmarks
    keys = venue_keys(cand(place="Confucius Temple", osm_name="Taipei Confucius Temple"), city)
    assert keys == ["confucius temple", "taipei confucius temple"]


def test_a_venue_seen_under_another_name_is_dropped(city):
    from app.verifier import same_venue_checks

    a = cand("q1", "Xiangshan Park", osm_name="象山", lat=25.027, lng=121.576)
    ok, audit = same_venue_checks([a], {"elephant mountain trailhead"}, city)
    assert ok == [] and audit[0]["reason"] == "place already seen (as elephant mountain trailhead)"


def test_the_same_venue_twice_in_one_batch_keeps_the_first(city):
    from app.verifier import same_venue_checks

    a = cand("q1", "Taipei Confucius Temple", osm_name="Taipei Confucius Temple", lat=25.0727, lng=121.5161)
    b = cand("q2", "Confucius Temple", osm_name="臺北孔子廟", lat=25.0730, lng=121.5165)
    c = cand("q3", "Some Café", osm_name="Some Café", lat=25.07271, lng=121.51611)  # ~the same map point as q1
    d = cand("q4", "Din Tai Fung", osm_name="Din Tai Fung", lat=25.0730, lng=121.5300)
    ok, audit = same_venue_checks([a, b, c, d], set(), city)
    assert [x.quest_id for x in ok] == ["q1", "q4"] and ok[0].venue_keys
    assert all(r["reason"].startswith("same place as another quest") for r in audit)


def test_names_in_kanji_are_not_read_as_pinyin_outside_pinyin_cities(tmp_path):
    """Tokyo: 浅草寺 read as pinyin (qian cao si) can never match 'Sensoji', so the sound check is for pinyin cities only
    (DECISIONS #115); Taipei keeps it."""
    from app.verifier import name_matches

    tokyo = config.load_city("tokyo")

    def kanji(calls):
        def h(request):
            calls.append(request)
            return httpx.Response(200, json=[{"lat": "35.7148", "lon": "139.7967", "name": "浅草寺", "display_name": "x"}])
        return h

    g, _ = geocoder(tokyo, tmp_path, kanji([]))
    assert not g.by_sound and g.geocode("Sensoji Temple").osm_name == "浅草寺"
    assert not name_matches("Sensoji Temple", "浅草寺", set())  # what the pinyin check would have said
    assert name_matches("Sensoji Temple", "浅草寺", set(), by_sound=False)
    tp, _ = geocoder(config.load_city("taipei"), tmp_path / "tp", kanji([]))
    assert tp.by_sound


def test_misses_carry_the_cache_version_and_old_misses_are_looked_up_again(city, tmp_path):
    from app.verifier import CACHE_VERSION, cache_valid

    calls = []
    g, _ = geocoder(city, tmp_path, lambda r: (calls.append(r), httpx.Response(200, json=[]))[1])
    assert g.geocode("Atlantis") is None and len(calls) == 1
    raw = json.loads((tmp_path / "geo_cache.json").read_text())
    assert list(raw.values()) == [{"miss": True, "v": CACHE_VERSION}]
    assert g.geocode("Atlantis") is None and len(calls) == 1  # a current miss is cached
    assert not cache_valid(None) and not cache_valid({"miss": True, "v": CACHE_VERSION - 1})
    key = next(iter(raw))
    (tmp_path / "geo_cache.json").write_text(json.dumps({key: None}))  # an old-format miss
    g2, _ = geocoder(city, tmp_path, lambda r: (calls.append(r), httpx.Response(200, json=[]))[1])
    assert g2.geocode("Atlantis") is None and len(calls) == 2  # looked up again once


def test_a_chain_name_on_the_map_does_not_merge_two_branches(city):
    """'Din Tai Fung' on the map names every branch: it is not a venue key unless the query says no more than it."""
    from app.verifier import same_venue_checks, venue_keys

    a = cand("q1", "Din Tai Fung Xinyi A13", osm_name="Din Tai Fung", lat=25.0390, lng=121.5670)
    b = cand("q2", "Din Tai Fung Yongkang Street", osm_name="Din Tai Fung", lat=25.0330, lng=121.5300)
    assert "din tai fung" not in venue_keys(a, city)
    ok, _ = same_venue_checks([a, b], set(), city)
    assert [x.quest_id for x in ok] == ["q1", "q2"]
    same = cand("q3", "Din Tai Fung", osm_name="Din Tai Fung", lat=25.0330, lng=121.5300)
    assert "din tai fung" in venue_keys(same, city)
    _, audit = same_venue_checks([same], {"din tai fung"}, city)  # the plain name was answered before: still seen
    assert audit and audit[0]["reason"].startswith("place already seen")


def test_a_retry_quest_at_a_first_pass_venue_is_dropped(city):
    """The retry's quests are checked against the first pass's survivors too: < 20 m apart = the same venue."""
    from app.verifier import same_venue_checks

    first = cand("q1", "Elephant Mountain Trailhead", osm_name="Xiangshan Trail", lat=25.02700, lng=121.57600)
    first = first.model_copy(update={"venue_keys": ["elephant mountain trailhead", "xiangshan trail"]})
    retry = cand("q2", "Six Giant Rocks viewpoint hike", osm_name="Viewpoint", lat=25.02705, lng=121.57605)
    ok, audit = same_venue_checks([retry], set(), city, prior=[first])
    assert ok == [] and audit[0]["reason"] == "same place as another quest (T q1)"
    ok, _ = same_venue_checks([retry], set(), city)
    assert len(ok) == 1  # without the first pass it would have passed


def test_a_venue_answered_under_another_name_is_found_by_its_point(city):
    """Live run 4: 'Chun Shui Tang' answered (map name 春水堂人文茶館, no Latin key), then 'Chun Shui Tang Original Store'
    geocoded to the same point came back. < 20 m from an answered venue = already seen (#115)."""
    from app.verifier import same_venue_checks

    again = cand("q2", "Chun Shui Tang Original Store", osm_name="春水堂人文茶館", lat=25.03312, lng=121.53011)
    ok, audit = same_venue_checks([again], {"chun shui tang"}, city, seen_points=[[25.0331, 121.5301]])
    assert ok == [] and audit[0]["reason"] == "place already seen (as the same map point)"
    branch = cand("q3", "Chun Shui Tang Songshan", osm_name="春水堂人文茶館", lat=25.0500, lng=121.5600)
    assert len(same_venue_checks([branch], set(), city, seen_points=[[25.0331, 121.5301]])[0]) == 1  # another branch


def test_a_place_the_map_could_not_check_is_not_called_not_found(city, tmp_path):
    """#115: Photon down + Nominatim out of time = "map lookup failed or timed out", so the retry does not tell the model
    to rename a real place."""
    from app.board import retry_variables
    from app.verifier import MAP_UNCHECKED

    def boom(request):
        raise httpx.ConnectError("offline")

    g, _ = geocoder(city, tmp_path, boom)
    res = verify([cand("q1", "Wistaria Tea House")], POOL, trip(), g)
    assert res.survivors == [] and res.audit[-1]["reason"] == MAP_UNCHECKED
    assert "not your mistake" in retry_variables(res.audit, {"exploit": 1})["fix_hints"]
