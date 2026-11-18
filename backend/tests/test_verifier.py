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
    assert "Longshan Temple" in q["q"]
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
