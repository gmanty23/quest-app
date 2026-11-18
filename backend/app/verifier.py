"""Two-stage verification of LLM candidates (SKELETON_SPEC §8): business checks and hard filters in code,
then geocoding (Nominatim + cache + landmark fallback) and Haversine distance from the manual anchor.

Nominatim tells you a place exists and where; NOT its opening hours or prices.
"""
from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import httpx

from . import config
from .models import Anchor, Candidate, Constraint, Trip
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
        if c.social_level > trip.social_battery:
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
    source: str  # cache | nominatim | landmark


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


class Geocoder:
    """Nominatim search with the city viewbox (bounded=1), max 1 req/s, persistent cache, landmark fallback.

    GEO_MOCK=1 never touches the network: only the landmark list is used. `transport`, `clock` and `sleep`
    can be injected for tests.
    """

    def __init__(self, city: dict, cache_path: Path, user_agent: str, mock: bool = True,
                 transport: httpx.BaseTransport | None = None, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep, min_interval: float = 1.0):
        self.city, self.cache_path, self.user_agent, self.mock = city, Path(cache_path), user_agent, mock
        self._transport, self._clock, self._sleep, self.min_interval = transport, clock, sleep, min_interval
        self._last_request: float | None = None
        self._cache: dict = self._load()
        self.http_calls = 0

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

    def _key(self, query: str) -> str:
        return f"{self.city.get('label', self.city.get('city', ''))}|{normalise_place(query)}".lower()

    def geocode(self, query: str, box: tuple[str, dict] | None = None) -> GeoResult | None:
        """`box` = (name, {west, south, east, north}) from `mobility.search_box`; None = the city's own box."""
        key = self._key(query) + (f"|{box[0]}" if box and box[0] != "city" else "")
        if not self.mock and key in self._cache:  # never query the same string twice (None = known miss)
            hit = self._cache[key]
            return GeoResult(hit["lat"], hit["lng"], hit["osm_name"], "cache") if hit else None
        lm = match_landmark(self.city, query)
        if self.mock:
            return GeoResult(lm["lat"], lm["lng"], lm["name"], "landmark") if lm else None
        try:
            found = self._nominatim(query, box[1] if box else None)
        except (httpx.HTTPError, ValueError):  # offline, rate-limited (429), server error: fall back, do not cache
            return GeoResult(lm["lat"], lm["lng"], lm["name"], "landmark") if lm else None
        if found:
            self._cache[key] = {"lat": found[0], "lng": found[1], "osm_name": found[2]}
            self._save()
            return GeoResult(found[0], found[1], found[2], "nominatim")
        if lm:  # Nominatim knows nothing but our landmark list does: keep it
            self._cache[key] = {"lat": lm["lat"], "lng": lm["lng"], "osm_name": lm["name"]}
            self._save()
            return GeoResult(lm["lat"], lm["lng"], lm["name"], "landmark")
        self._cache[key] = None
        self._save()
        return None

    def _nominatim(self, query: str, vb: dict | None = None) -> tuple[float, float, str] | None:
        if self._last_request is not None:
            wait = self.min_interval - (self._clock() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()
        vb = vb or self.city["viewbox"]
        params = {
            "q": f"{query}, {self.city.get('label', '')}".strip(", "), "format": "jsonv2", "limit": "1",
            "viewbox": f"{vb['west']},{vb['north']},{vb['east']},{vb['south']}", "bounded": "1",
        }
        self.http_calls += 1
        with httpx.Client(transport=self._transport, timeout=10.0, headers={"User-Agent": self.user_agent}) as c:
            r = c.get(NOMINATIM_URL, params=params)
        r.raise_for_status()  # 429 / 5xx -> HTTPStatusError -> caller falls back
        rows = r.json()
        if not rows:
            return None
        top = rows[0]
        name = top.get("name") or str(top.get("display_name", "")).split(",")[0] or query
        return float(top["lat"]), float(top["lon"]), name


# ---- the whole stage ------------------------------------------------------------------------------------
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
    for c in stage2:
        g = geocoder.geocode(c.place_query, box)
        if g is None:
            audit.append(_row(c, "dropped", "place not found", stage="geocode"))
            continue
        c = c.model_copy(update={"lat": g.lat, "lng": g.lng, "osm_name": g.osm_name})
        sources[c.quest_id] = g.source
        located.append(c)
    survivors, a, needs_anchor = distance_filter(located, trip.anchor, trip.session_constraints, mobility.radius_km(trip))
    audit += a
    for c in survivors:
        audit.append(_row(c, "kept", None, stage="ok", source=sources.get(c.quest_id)))
    return VerifyResult(survivors, audit, needs_anchor, dropped=len(cands) - len(survivors))
