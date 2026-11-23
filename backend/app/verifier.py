"""Two-stage verification of LLM candidates (SKELETON_SPEC §8): business checks and hard filters in code,
then geocoding (Nominatim + cache + landmark fallback) and Haversine distance from the manual anchor.

Nominatim tells you a place exists and where; NOT its opening hours or prices.
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import httpx

from . import config
from .models import Anchor, Candidate, Constraint, Trip
from .similarity import _ascii
from .util import normalise_place
from . import mobility
from .wildcard import tag_conflict

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
EARTH_RADIUS_KM = 6371.0
BUDGET_OK = {"free", "budget"}


# ---- distance ------------------------------------------------------------------------------------
def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in km (R = 6371)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


# ---- stage 1: business checks + hard filters ---------------------------------------------------------
@dataclass
class Pool:
    """The bubble ids that were in the prompt."""

    favourite_ids: set[str]
    probe_ids: set[str]
    trip: Trip | None = None  # for the wildcard rule: a new_tag must be new for this trip


def business_checks(cands: list[Candidate], pool: Pool, seen_places: set[str]) -> tuple[list[Candidate], list[dict]]:
    """§8.1: 1-3 known bubble ids; exploit uses only favourites; probe uses exactly 1 probe bubble (+ favourites); a wildcard uses no
    bubble and a new_tag that is new for this trip (Phase 2 P3); place not
    seen before and not repeated inside the batch."""
    ok: list[Candidate] = []
    audit: list[dict] = []
    in_batch: set[str] = set()
    for c in cands:
        reason = None
        ids = c.bubble_ids
        place = normalise_place(c.place_query)
        if c.llm_role == "wildcard":
            if ids:
                reason = "wildcard must not use existing bubbles"
            elif pool.trip is not None and (why := tag_conflict(c.new_tag, pool.trip)):
                reason = why
        elif not ids:
            reason = "no interest matches this quest"
        elif len(ids) > config.MAX_BUBBLES_PER_QUEST:
            reason = f"more than {config.MAX_BUBBLES_PER_QUEST} interests"
        elif any(i not in pool.favourite_ids | pool.probe_ids for i in ids):
            reason = "bubble id not in the prompt pool"
        elif c.llm_role == "probe" and not (sum(i in pool.probe_ids for i in ids) == 1
                                           and all(i in pool.favourite_ids | pool.probe_ids for i in ids)):
            reason = "probe must use exactly 1 probe bubble"
        elif c.llm_role == "exploit" and not all(i in pool.favourite_ids for i in ids):
            reason = "exploit must use favourites only"
        if reason:
            pass
        elif place in seen_places:
            reason = "place already seen"
        elif place in in_batch:
            reason = "duplicate place in batch"
        if reason:
            audit.append(_row(c, "dropped", reason, stage="business"))
        else:
            in_batch.add(place)
            ok.append(c)
    return ok, audit


def hard_filters(cands: list[Candidate], trip: Trip) -> tuple[list[Candidate], list[dict]]:
    """Social Battery, raining → indoor, budget_only → free/budget. Enforced here, never trusted to the prompt."""
    kinds = {c.kind for c in trip.session_constraints}
    ok: list[Candidate] = []
    audit: list[dict] = []
    for c in cands:
        reason = None
        if c.talk and trip.social_battery < 2:  # a conversation quest on a quiet day (DECISIONS #110)
            reason = "Speak local quest at social battery 1"
        elif c.social_level > trip.social_battery:
            reason = f"social level {c.social_level} > battery {trip.social_battery}"
        elif "raining" in kinds and not c.indoor:
            reason = "raining: outdoor quest"
        elif "budget_only" in kinds and c.cost_tier not in BUDGET_OK:
            reason = f"budget only: cost tier {c.cost_tier}"
        if reason:
            audit.append(_row(c, "dropped", reason, stage="hard_filter"))
        else:
            ok.append(c)
    return ok, audit


# ---- stage 2: geocoding ------------------------------------------------------------------------------------
@dataclass
class GeoResult:
    lat: float
    lng: float
    osm_name: str
    source: str  # cache | photon | nominatim | landmark
    broad: bool = False  # the name only matched a whole area (a city, a district): not a place for a quest (DECISIONS #83)


# ---- what counts as a place (DECISIONS #83) ---------------------------------------------------------------------------
# An AREA is not a venue. Named neighbourhoods (Ximending is place=village, Shida a quarter) stay valid destinations.
BROAD_PLACE = {"city", "town", "county", "state", "country", "region", "province", "municipality", "suburb", "borough",
               "district", "city_district"}
BROAD_KEYS = {("boundary", "administrative"), ("landuse", "residential"), ("landuse", "industrial")}
# results that are only HOW to get somewhere: used only when nothing better matched
TRANSPORT = {"railway", "public_transport", "aeroway"}
TRANSPORT_VALUES = {"bus_stop", "subway_entrance", "bicycle_rental", "parking", "taxi", "bus_station", "platform"}


def is_broad(key: str, value: str, addresstype: str = "") -> bool:
    return (key == "place" and value in BROAD_PLACE) or (key, value) in BROAD_KEYS or addresstype in BROAD_PLACE


def rank(key: str, value: str) -> int:
    """0 = a venue (temple, museum, park, market, shop, peak…), 1 = a street, 2 = transport (a station named after it)."""
    if key in TRANSPORT or value in TRANSPORT_VALUES:
        return 2
    if key == "highway":
        return 1
    return 0


AREA_WORDS = ("district", "city", "county", "area", "region", "province", "township")
GENERIC_WORDS = {"the", "of", "a", "an", "and", "at", "in", "on", "de", "la", "st", "rd"}


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", _ascii(text).lower()) if w not in GENERIC_WORDS}


def names_an_area(query: str) -> bool:
    """'Daan District', 'Taipei City', 'Xinyi area': the name itself says it is an area."""
    last = re.findall(r"[a-z]+", query.lower())[-1:] or [""]
    return last[0] in AREA_WORDS


def name_matches(query: str, name: str, city_words: set[str]) -> bool:
    """A result in Latin script must contain more than half of the query's distinctive words (city name and filler words
    removed): 'Taipei City Urban Garden' must not become 'Urban Redevelopment office'. Results named in another script
    (國立故宮博物院) cannot be compared word by word and pass."""
    if not re.search(r"[A-Za-z]", name):
        return True
    q = _words(query) - city_words
    if not q:
        return True
    return len(q & _words(name)) / len(q) > 0.5


def best_of(rows: list[tuple[float, float, str, str, str, str]], query: str = "",
            city_words: frozenset[str] = frozenset()) -> tuple[float, float, str, bool] | None:
    """rows = (lat, lng, name, osm_key, osm_value, addresstype), in the provider's order. The best non-area result
    (venues before streets before transport) whose name matches the query, or a broad flag when the query names an area
    (its top answer is an area, or it ends in 'District' / 'City'…), or None."""
    if not rows:
        return None
    if is_broad(rows[0][3], rows[0][4], rows[0][5]) or (query and names_an_area(query)):
        lat, lng, name, *_ = rows[0]
        return lat, lng, name, True
    places = [r for r in rows if not is_broad(r[3], r[4], r[5]) and (not query or name_matches(query, r[2], set(city_words)))]
    if not places:
        return None
    lat, lng, name, *_ = sorted(places, key=lambda r: rank(r[3], r[4]))[0]  # stable: provider order within a rank
    return lat, lng, name, False


def match_landmark(city: dict, query: str) -> dict | None:
    """Fuzzy match a place query against the city's landmark list (name, aliases)."""
    q = normalise_place(query)
    if not q:
        return None
    qt = set(q.split())
    best, best_score = None, 0.0
    for lm in city.get("landmarks", []):
        for name in [lm["name"], *lm.get("aliases", [])]:
            n = normalise_place(name)
            if not n:
                continue
            if n == q:
                return lm
            score = 0.0
            if len(n) >= 6 and (n in q or q in n):
                score = 0.85
            else:
                nt = set(n.split())
                union = qt | nt
                score = len(qt & nt) / len(union) if union else 0.0
            if score > best_score:
                best, best_score = lm, score
    return best if best_score >= 0.6 else None


_PHOTON_DOWN_UNTIL: dict[str, float] = {}  # photon_url -> monotonic time: a simple circuit breaker shared by every board
PHOTON_COOLDOWN_S = 300.0


class Geocoder:
    """Place lookup: persistent cache → Photon (parallel) → Nominatim (≤ 1 request/s) → the city's landmark list.

    `provider="photon"` (the app's default, DECISIONS #83) looks a whole batch up in parallel and falls back to Nominatim
    for names Photon misses or when it is down; `provider="nominatim"` uses Nominatim only. Results that are only an
    area (a city, a district) are flagged `broad`. GEO_MOCK=1 never touches the network: only the landmark list is used.
    The cache only remembers where a name is; it is never shown to the AI. `transport`, `clock` and `sleep` can be
    injected for tests.
    """

    def __init__(self, city: dict, cache_path: Path, user_agent: str, mock: bool = True,
                 transport: httpx.BaseTransport | None = None, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep, min_interval: float = 1.0, provider: str = "nominatim",
                 photon_url: str = "https://photon.komoot.io", parallel: int = 4, fallback_budget_s: float = 6.0):
        self.city, self.cache_path, self.user_agent, self.mock = city, Path(cache_path), user_agent, mock
        self._transport, self._clock, self._sleep, self.min_interval = transport, clock, sleep, min_interval
        self.provider, self.photon_url, self.parallel = provider, photon_url.rstrip("/"), max(1, parallel)
        self.fallback_budget_s = fallback_budget_s  # max seconds of sequential Nominatim fallback per batch
        self.city_words = frozenset(_words(f"{city.get('label', '')} {city.get('city', '')} {city.get('country', '')} city"))
        self._last_request: float | None = None
        self._cache: dict = self._load()
        self._cache_lock = threading.Lock()
        self._nominatim_lock = threading.Lock()
        self.http_calls = 0  # Nominatim requests
        self.photon_calls = 0

    def _load(self) -> dict:
        try:
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def _save(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._cache, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.cache_path)

    def _key(self, query: str, box: tuple[str, dict] | None = None) -> str:
        base = f"{self.city.get('label', self.city.get('city', ''))}|{normalise_place(query)}".lower()
        return base + (f"|{box[0]}" if box and box[0] != "city" else "")

    def _remember(self, key: str, value: dict | None) -> None:
        with self._cache_lock:
            self._cache[key] = value
            self._save()

    def _from_cache(self, hit: dict | None) -> GeoResult | None:
        if not hit:
            return None
        return GeoResult(hit["lat"], hit["lng"], hit["osm_name"], "cache", bool(hit.get("broad")))  # old entries: not broad

    # -- public
    def geocode(self, query: str, box: tuple[str, dict] | None = None, bias: tuple[float, float] | None = None) -> GeoResult | None:
        """`box` = (name, {west, south, east, north}) from `mobility.search_box`; None = the city's own box."""
        return self.geocode_many([query], box, bias)[query]

    def geocode_many(self, queries: list[str], box: tuple[str, dict] | None = None,
                     bias: tuple[float, float] | None = None) -> dict[str, GeoResult | None]:
        out: dict[str, GeoResult | None] = {}
        todo: list[str] = []
        for q in dict.fromkeys(queries):
            if self.mock:
                lm = match_landmark(self.city, q)
                out[q] = GeoResult(lm["lat"], lm["lng"], lm["name"], "landmark") if lm else None
            elif self._key(q, box) in self._cache:  # never query the same string twice (None = known miss)
                out[q] = self._from_cache(self._cache[self._key(q, box)])
            else:
                todo.append(q)
        if not todo:
            return out
        vb = box[1] if box else self.city["viewbox"]
        found: dict[str, tuple | str | None] = {}  # "error" = Photon failed for that name
        if self.provider == "photon" and _PHOTON_DOWN_UNTIL.get(self.photon_url, 0.0) <= time.monotonic():
            with ThreadPoolExecutor(max_workers=self.parallel) as pool:  # Photon: a few requests at once (fair use)
                for q, r in zip(todo, pool.map(lambda q: self._photon_safe(q, vb, bias), todo)):
                    found[q] = r
            if found and all(r == "error" for r in found.values()):  # down or refusing us: skip it for a while
                _PHOTON_DOWN_UNTIL[self.photon_url] = time.monotonic() + PHOTON_COOLDOWN_S
        t0 = self._clock()
        for q in todo:
            r, source, transient = found.get(q), "photon", False
            if r is None or r == "error":  # Photon missed it or is down (or Nominatim is the provider): ask Nominatim
                source = "nominatim"
                if self.provider == "photon" and self._clock() - t0 > self.fallback_budget_s:
                    r, transient = None, True  # out of time for this board: "not found" now, retried next time (not cached)
                else:
                    try:
                        r = self._nominatim(q, vb)
                    except (httpx.HTTPError, ValueError):  # offline, 429, 5xx, timeout: fall back, do not cache
                        r, transient = None, True
            out[q] = self._settle(q, box, r, source, transient)
        return out

    def _settle(self, query: str, box, r: tuple | None, source: str, transient: bool) -> GeoResult | None:
        """Turn a provider answer into a result and cache it (failures are not cached: retried next time)."""
        key = self._key(query, box)
        if r is None and self._is_area_name(query):  # "Taipei", "Daan District": an area, never a fuzzy landmark
            c = self.city.get("center", {"lat": 0.0, "lng": 0.0})
            if not transient:
                self._remember(key, {"lat": c["lat"], "lng": c["lng"], "osm_name": query, "broad": True, "provider": "rule"})
            return GeoResult(c["lat"], c["lng"], query, "rule", True)
        lm = match_landmark(self.city, query)
        if r is not None:
            lat, lng, name, broad = r
            exact = lm is not None and normalise_place(query) in {normalise_place(n) for n in [lm["name"], *lm.get("aliases", [])]}
            if broad and exact:  # only an area matched, but our landmark list knows a place with exactly this name
                r = (lm["lat"], lm["lng"], lm["name"], False)
                lat, lng, name, broad = r
                source = "landmark"
            self._remember(key, {"lat": lat, "lng": lng, "osm_name": name, "broad": broad, "provider": source})
            return GeoResult(lat, lng, name, source, broad)
        if lm:  # nobody found it (or the network failed) but the landmark list knows it
            if not transient:
                self._remember(key, {"lat": lm["lat"], "lng": lm["lng"], "osm_name": lm["name"], "provider": "landmark"})
            return GeoResult(lm["lat"], lm["lng"], lm["name"], "landmark")
        if not transient:
            self._remember(key, None)
        return None

    def _is_area_name(self, query: str) -> bool:
        return names_an_area(query) or not (_words(query) - self.city_words)

    # -- providers
    def _client(self) -> httpx.Client:
        return httpx.Client(transport=self._transport, timeout=6.0, headers={"User-Agent": self.user_agent})

    def _photon_safe(self, query: str, vb: dict, bias: tuple[float, float] | None):
        try:
            return self._photon(query, vb, bias)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return "error"

    def _photon(self, query: str, vb: dict, bias: tuple[float, float] | None) -> tuple[float, float, str, bool] | None:
        params = {"q": query, "limit": "6", "lang": "en",
                  "bbox": f"{vb['west']},{vb['south']},{vb['east']},{vb['north']}"}
        if bias:
            params.update(lat=f"{bias[0]:.5f}", lon=f"{bias[1]:.5f}")
        with self._cache_lock:
            self.photon_calls += 1
        with self._client() as c:
            r = c.get(f"{self.photon_url}/api/", params=params)
        r.raise_for_status()
        rows = []
        for f in r.json().get("features", []):
            p = f.get("properties", {})
            lng, lat = f["geometry"]["coordinates"][:2]
            rows.append((float(lat), float(lng), p.get("name") or query, p.get("osm_key", ""), p.get("osm_value", ""), ""))
        return best_of(rows, query, self.city_words)

    def _nominatim(self, query: str, vb: dict | None = None) -> tuple[float, float, str, bool] | None:
        with self._nominatim_lock:  # ≤ 1 request per second, whichever thread asks
            if self._last_request is not None:
                wait = self.min_interval - (self._clock() - self._last_request)
                if wait > 0:
                    self._sleep(wait)
            self._last_request = self._clock()
            vb = vb or self.city["viewbox"]
            params = {
                "q": f"{query}, {self.city.get('label', '')}".strip(", "), "format": "jsonv2", "limit": "5",
                "viewbox": f"{vb['west']},{vb['north']},{vb['east']},{vb['south']}", "bounded": "1",
            }
            self.http_calls += 1
            with self._client() as c:
                r = c.get(NOMINATIM_URL, params=params)
        r.raise_for_status()  # 429 / 5xx -> HTTPStatusError -> caller falls back
        rows = []
        for top in r.json():
            name = top.get("name") or str(top.get("display_name", "")).split(",")[0] or query
            rows.append((float(top["lat"]), float(top["lon"]), name, top.get("category", ""), top.get("type", ""),
                         top.get("addresstype", "")))
        return best_of(rows, query, self.city_words)


@dataclass
class VerifyResult:
    survivors: list[Candidate]
    audit: list[dict]
    needs_anchor: bool = False
    dropped: int = 0


def _row(c: Candidate, status: str, reason: str | None = None, stage: str = "", source: str | None = None) -> dict:
    return {
        "quest_id": c.quest_id, "title": c.title, "place_query": c.place_query, "osm_name": c.osm_name,
        "lat": c.lat, "lng": c.lng, "distance_km": c.distance_km, "source": source, "status": status,
        "reason": reason, "stage": stage, "role": c.llm_role,
    }


def distance_filter(cands: list[Candidate], anchor: Anchor | None, constraints: list[Constraint],
                    limit: tuple[float | None, str] | None = None) -> tuple[list[Candidate], list[dict], bool]:
    """Set distance_km from the anchor and drop what is too far. `limit` = (km or None, why) from "How far will you go?"
    (`mobility.radius_km`, already capped at 1 km when tired / too far); without it, only tired / too far limit (1 km).
    No anchor → skip the filter."""
    if anchor is None:
        return cands, [], True
    if limit is None:
        tired = any(c.kind in ("tired", "too_far") for c in constraints)
        limit = (config.TIRED_MAX_KM, "tired / too far") if tired else (None, "")
    km, why = limit
    ok, audit = [], []
    for c in cands:
        assert c.lat is not None and c.lng is not None
        c.distance_km = round(haversine(anchor.lat, anchor.lng, c.lat, c.lng), 2)
        if km is not None and c.distance_km > km:
            audit.append(_row(c, "dropped", f"{c.distance_km} km > {km:g} km ({why})", stage="distance"))
        else:
            ok.append(c)
    return ok, audit, False


def verify(cands: list[Candidate], pool: Pool, trip: Trip, geocoder: Geocoder,
           exclude: frozenset[str] | set[str] = frozenset()) -> VerifyResult:
    """business checks → hard filters → geocode survivors → distance. Returns survivors (with lat/lng/km) + audit.
    `exclude` = extra normalised places to avoid (the board being replaced: one-round exclusion, DECISIONS #39)."""
    audit: list[dict] = []
    stage1, a = business_checks(cands, pool, set(trip.seen_places) | set(exclude))
    audit += a
    stage2, a = hard_filters(stage1, trip)
    audit += a
    box = mobility.search_box(trip, geocoder.city)  # "How far will you go?": a day trip searches a wider area
    located: list[Candidate] = []
    sources: dict[str, str] = {}
    anchor = trip.anchor
    bias = (anchor.lat, anchor.lng) if anchor else (geocoder.city["center"]["lat"], geocoder.city["center"]["lng"])
    found = geocoder.geocode_many([c.place_query for c in stage2], box, bias)  # one batch: parallel with Photon
    for c in stage2:
        g = found.get(c.place_query)
        if g is None:
            audit.append(_row(c, "dropped", "place not found", stage="geocode"))
            continue
        if g.broad:
            audit.append(_row(c, "dropped", f"too broad: an area, not a place ({g.osm_name})", stage="geocode"))
            continue
        c = c.model_copy(update={"lat": g.lat, "lng": g.lng, "osm_name": g.osm_name})
        sources[c.quest_id] = g.source
        located.append(c)
    survivors, a, needs_anchor = distance_filter(located, trip.anchor, trip.session_constraints, mobility.radius_km(trip))
    audit += a
    for c in survivors:
        audit.append(_row(c, "kept", None, stage="ok", source=sources.get(c.quest_id)))
    return VerifyResult(survivors, audit, needs_anchor, dropped=len(cands) - len(survivors))
