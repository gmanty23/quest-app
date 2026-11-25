"""The softer place check (DECISIONS #132): a place the map cannot find gets simpler spellings, then its neighbourhood
(an approximate location), and is dropped only when even that fails. No network: a fake geocoder."""
from __future__ import annotations

import pytest

from app import config
from app.models import Anchor, Candidate, Trip
from app.state import _see
from app.verifier import APPROX, GeoResult, Pool, name_variants, neighbourhood_query, verify

POOL = Pool(favourite_ids={"b_a"}, probe_ids={"b_p"})
TAIPEI = {"label": "Taipei", "city": "taipei"}


class FakeGeocoder:
    """Answers only the names in `known` (name -> GeoResult); records every batch."""

    def __init__(self, known: dict[str, GeoResult], unchecked: set[str] = frozenset()):
        self.city = config.load_city("taipei")
        self.known, self.unchecked_names, self.batches = known, set(unchecked), []

    def geocode_many(self, queries, box=None, bias=None, unchecked=None):
        self.batches.append(list(queries))
        if unchecked is not None:
            unchecked |= {q for q in queries if q in self.unchecked_names}
        return {q: self.known.get(q) for q in queries}


def cand(qid, place, hood="Datong", **kw):
    return Candidate(quest_id=qid, title=f"T {qid}", place_query=place, neighborhood=hood, bubble_ids=["b_a"],
                     llm_role="exploit", main_mission="m", **kw)


def trip(**kw):
    return Trip(trip_id="t", city="taipei", anchor=Anchor(lat=25.0478, lng=121.5170, label="Main Station"), **kw)


MAP = "photon"
DATONG = GeoResult(25.063, 121.513, "Datong District", MAP, True, MAP)  # an area: fine for a neighbourhood


# ---- pure helpers
@pytest.mark.parametrize("query,expected", [
    ("Causeway Bay Books Taipei", ["Causeway Bay Books"]),
    ("Lin Liu-hsin Puppet Theatre Museum (Taipei)", ["Lin Liu-hsin Puppet Theatre Museum"]),
    ("National Human Rights Museum - Jing-Mei White Terror Memorial Park",
     ["National Human Rights Museum", "Jing-Mei White Terror Memorial Park"]),
    ("Zhinan Temple: main hall", ["Zhinan Temple"]),  # "main hall" alone names no place
    ("Ounce Taipei", []),  # one word left: too vague to look up
    ("The Wall Live House", []),
])
def test_name_variants(query, expected):
    assert name_variants(query, TAIPEI) == expected


def test_neighbourhood_query():
    assert neighbourhood_query("Datong, Taipei") == "Datong"
    assert neighbourhood_query("–") == neighbourhood_query("") == ""


# ---- verify
def test_an_exact_hit_is_unchanged_and_no_second_chance_is_asked():
    g = FakeGeocoder({"Bopiliao": GeoResult(25.036, 121.501, "Bopiliao Historical Block", MAP, origin=MAP)})
    res = verify([cand("q1", "Bopiliao")], POOL, trip(), g)
    assert [c.quest_id for c in res.survivors] == ["q1"] and not res.survivors[0].place_approx
    assert len(g.batches) == 1


def test_a_simpler_spelling_finds_the_exact_place():
    hit = GeoResult(25.05, 121.52, "Causeway Bay Books", MAP, origin=MAP)
    g = FakeGeocoder({"Causeway Bay Books": hit})
    res = verify([cand("q1", "Causeway Bay Books Taipei")], POOL, trip(), g)
    c = res.survivors[0]
    assert (c.lat, c.osm_name, c.place_approx) == (25.05, "Causeway Bay Books", False)
    kept = next(r for r in res.audit if r["status"] == "kept")
    assert kept["source"] == "photon, name variant" and kept["reason"] is None


def test_a_miss_is_kept_at_its_neighbourhood_as_approximate():
    g = FakeGeocoder({"Datong": DATONG}, unchecked={"Lost Bar"})
    res = verify([cand("q1", "Lost Bar")], POOL, trip(), g)
    c = res.survivors[0]
    assert c.place_approx and (c.lat, c.lng) == (DATONG.lat, DATONG.lng) and c.osm_name is None
    assert c.distance_km is not None  # the distance filter still works, from the neighbourhood centre
    kept = next(r for r in res.audit if r["status"] == "kept")
    assert kept["source"] == APPROX and "approximate: located at its neighbourhood (Datong)" in kept["reason"]


@pytest.mark.parametrize("hood_result", [
    None,  # the map does not know the neighbourhood either
    GeoResult(25.04, 121.56, "Taipei", "rule", True, "rule"),  # only the whole city's centre: too vague
    GeoResult(25.06, 121.51, "Ningxia Night Market", "landmark", origin="landmark"),  # a fuzzy landmark guess
    GeoResult(25.06, 121.51, "x", "cache", True, ""),  # an old cache entry: unknown origin
])
def test_dropped_when_the_neighbourhood_is_not_a_real_map_result(hood_result):
    g = FakeGeocoder({"Datong": hood_result} if hood_result else {})
    res = verify([cand("q1", "Lost Bar")], POOL, trip(), g)
    assert res.survivors == [] and res.audit[-1]["reason"] == "place not found"


def test_no_neighbourhood_given_means_dropped_and_unchecked_keeps_its_reason():
    g = FakeGeocoder({"Datong": DATONG}, unchecked={"Lost Bar"})
    res = verify([cand("q1", "Lost Bar", hood="–")], POOL, trip(), g)
    assert res.survivors == [] and res.audit[-1]["reason"] == "map lookup failed or timed out"


def test_two_approximate_quests_in_one_neighbourhood_are_both_kept_but_names_still_count():
    g = FakeGeocoder({"Datong": DATONG})
    res = verify([cand("q1", "Lost Bar"), cand("q2", "Hidden Zine Shop")], POOL, trip(), g)
    assert [c.quest_id for c in res.survivors] == ["q1", "q2"]  # same point, different venues
    res = verify([cand("q3", "Lost Bar")], POOL, trip(seen_places=["lost bar"]), g)
    assert res.survivors == [] and "already seen" in res.audit[-1]["reason"]


def test_an_approximate_point_is_not_remembered_as_a_seen_venue():
    from app.models import Profile
    from app.state import AppState
    g = FakeGeocoder({"Datong": DATONG})
    c = verify([cand("q1", "Lost Bar")], POOL, trip(), g).survivors[0]
    st = AppState(profile=Profile(), trips={"t": trip()}, current_trip_id="t")
    st.candidates[c.quest_id] = c
    _see(st, c.quest_id)
    assert st.trip.seen_points == [] and "lost bar" in st.trip.seen_places
    # so an exact venue at the neighbourhood centre is not mistaken for it
    exact = GeoResult(DATONG.lat, DATONG.lng, "Dadaocheng Wharf", MAP, origin=MAP)
    res = verify([cand("q2", "Dadaocheng Wharf")], POOL, st.trip, FakeGeocoder({"Dadaocheng Wharf": exact}))
    assert [x.quest_id for x in res.survivors] == ["q2"]


def test_the_distance_filter_applies_to_approximate_quests():
    from app.models import Constraint
    far = GeoResult(25.17, 121.45, "Beitou District", MAP, True, MAP)  # ~15 km from Main Station
    g = FakeGeocoder({"Beitou": far})
    t = trip(session_constraints=[Constraint(kind="too_far", text="Too far")])
    res = verify([cand("q1", "Lost Spring", hood="Beitou")], POOL, t, g)
    assert res.survivors == [] and res.audit[-1]["stage"] == "distance"
