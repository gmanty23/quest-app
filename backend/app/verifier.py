"""Two-stage verification of LLM candidates: business checks and hard filters in code,
then geocoding (Nominatim + cache + landmark fallback) and Haversine distance from the manual anchor.

Nominatim tells you a place exists and where; NOT its opening hours or prices.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("quest.verifier")
from typing import Callable

import httpx
from pypinyin import Style, lazy_pinyin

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
    bubble and a new_tag that is new for this trip; place not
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


def talk_allowed(battery: int) -> int:
    """How many "Speak local" quests a board may have at this social battery: 0 / 1 / 2."""
    return max(0, min(2, battery - 1))


def cap_talk(cands: list[Candidate], battery: int) -> int:
    """Keep talk=True on the first `talk_allowed(battery)` candidates (in order) and turn the rest into ordinary quests,
    so no card is lost. Returns how many were turned off. Enforced here, never trusted to the prompt."""
    left, off = talk_allowed(battery), 0
    for c in cands:
        if c.talk:
            if left > 0:
                left -= 1
            else:
                c.talk, off = False, off + 1
    return off


def hard_filters(cands: list[Candidate], trip: Trip) -> tuple[list[Candidate], list[dict]]:
    """Social Battery, raining → indoor, budget_only → free/budget. Enforced here, never trusted to the prompt."""
    kinds = {c.kind for c in trip.session_constraints}
    ok: list[Candidate] = []
    audit: list[dict] = []
    for c in cands:
        reason = None
        if c.talk and trip.social_battery < 2:  # a conversation quest on a quiet day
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
    broad: bool = False  # the name only matched a whole area (a city, a district): not a place for a quest
    origin: str = ""  # who really found it, also for a cache hit: photon | nominatim | landmark | rule ("" = unknown)

    @property
    def from_map(self) -> bool:
        """Found by a map service (not our fuzzy landmark list or the city-centre rule): the neighbourhood fallback of
        trusts only these."""
        return self.origin in ("photon", "nominatim")


# ---- what counts as a place ---------------------------------------------------------------------------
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


# Words that say what KIND of place it is: two different night markets share them ("Jingmei Night Market" is not "Shilin
# Tourist Night Market"), so they cannot carry a match alone. Stems as `_words` makes them (no final s).
CATEGORY_WORDS = frozenset(_w.rstrip("s") for _w in (
    "night market street old museum temple shrine park art house tea cafe coffee trail mountain river riverside garden "
    "hall center centre creative cultural culture national historic historical history memorial square plaza library "
    "gallery station road lane alley bridge lake hill peak forest botanical zoo palace tower building complex village "
    "shop store bookstore restaurant bar theatre theater cinema hot spring spa tourist food snack craft design scenic "
    "area site heritage ancient public main new little big great walk path point district").split())
# Results that are not a place to spend an hour: a car charger, a map board, an office, a clinic (live run, 23 Nov 2026).
NOT_VENUE_KEYS = {"office"}
NOT_VENUE_VALUES = {"charging_station", "information", "board", "guidepost", "map", "atm", "toilets", "vending_machine",
                    "parking_entrance", "parking_space", "fuel", "bench", "waste_basket", "post_box", "clinic", "doctors",
                    "dentist", "pharmacy", "car_wash", "bicycle_parking", "motorcycle_parking"}


def is_venue(key: str, value: str) -> bool:
    return key not in NOT_VENUE_KEYS and value not in NOT_VENUE_VALUES


# Wade-Giles / Taiwan spellings folded onto Hanyu pinyin (applied to both sides): "Lungshan" ~ "Longshan",
# "Hsimen" ~ "Ximen", "Taipei" ~ "Taibei". Order matters ("ch" before "c", "hs" before "s"). Hokkien names (Tamsui) and
# translated names (Red House) do not fold: those rely on the landmark list.
_LOOSE_FOLDS = (("hs", "x"), ("tz", "z"), ("ts", "z"), ("zh", "j"), ("ch", "j"), ("q", "j"), ("c", "z"), ("k", "g"),
                ("p", "b"), ("t", "d"), ("ung", "ong"), ("ien", "ian"), ("ih", "i"))


def loose(s: str) -> str:
    s = re.sub(r"[^a-z]", "", s.lower())
    for a, b in _LOOSE_FOLDS:
        s = s.replace(a, b)
    return s


def romanise(name: str) -> list[str]:
    """Tone-less pinyin syllables of the Han characters of a name ('景美夜市' -> jing mei ye shi). Kana, digits and other
    scripts give nothing."""
    out: list[str] = []
    for piece in lazy_pinyin(name, style=Style.NORMAL, errors="ignore"):
        out += re.findall(r"[a-z]+", piece.lower())
    return out


def sound_matches(query: str, name: str, city_words: set[str]) -> bool:
    """A name with no Latin letters (景美夜市, 象山) is compared by sound: at least half of the query's proper-name words
    (city, filler and category words removed) must equal a run of 1-4 consecutive pinyin syllables of the name. A query
    with no proper-name word ('Tea House'), a translated name ('The Red House' -> 小紅厝月經博物館) or a kana name cannot
    be checked this way and is rejected; a curated landmark can still place it."""
    proper = _words(query) - city_words - CATEGORY_WORDS
    syl = romanise(name)
    if not proper or not syl:
        return False
    runs = {loose("".join(syl[i:i + k])) for k in range(1, 5) for i in range(len(syl) - k + 1)}
    return sum(loose(w) in runs for w in proper) / len(proper) >= 0.5


# The same kinds of place in other languages, folded onto the English word: the map often knows only "Mercat Central" when
# the AI writes "Central Market". Used only in cities the traveller added; Taipei and Tokyo are matched as before.
_KINDS = {
    "market": "mercado mercat mercato marche markt marknad rynek trh piata pazar carsi", "museum": "museo museu musee muzeum muzej muze",
    "church": "iglesia esglesia eglise chiesa igreja kirche kerk kirke kyrka kosciol kostel crkva biserica",
    "cathedral": "catedral cathedrale cattedrale duomo domkirke katedra katedrala katedral",
    "square": "plaza placa place piazza praca platz plein plads torg plac namesti trg piata meydani", "park": "parque parc parco",
    "garden": "jardin jardins jardi jardines giardino giardini jardim garten tuin zahrada", "palace": "palacio palau palais palazzo palast paleis palac saray sarayi",
    "castle": "castillo castell chateau castello castelo schloss burg kasteel zamek hrad kale", "tower": "torre torres tour turm toren wieza kule",
    "bridge": "puente pont ponte brucke brug kopru koprusu", "street": "calle carrer rue via rua strasse straat gade gata ulica ulice utca cadde caddesi",
    "library": "biblioteca bibliotheque bibliothek bibliotheek biblioteka knihovna", "theatre": "theater teatro teatre teater teatr divadlo",
    "beach": "playa platja plage spiaggia praia strand", "fountain": "fuente font fontaine fontana fonte brunnen",
    "gallery": "galeria galerie galleria", "mosque": "mezquita mosquee moschea masjid cami camii",
    "monastery": "monasterio monestir monastere monastero mosteiro kloster", "station": "estacion estacio gare stazione estacao bahnhof",
    "house": "casa maison haus huis", "hill": "colina turo colline collina", "central": "centrale", "national": "nacional nazionale",
    "modern": "moderno moderna moderne", "art": "arte arts kunst", "tavern": "taverna taberna", "cafe": "caffe kafeneio kafenio kafe kahve kawiarnia kavarna", "old": "vieja viejo vieux vecchio velho alt",
}
_FOLD = {v: k for k, vs in _KINDS.items() for v in vs.split()}
_FOREIGN_FILLERS = frozenset("de el los las le les du des di del della delle dei da do dos das der die den het van von und et y i e il lo gli l d s".split())
_LETTERS = str.maketrans({"ß": "ss", "ø": "o", "ł": "l", "đ": "d", "æ": "ae", "œ": "oe", "ı": "i", "Ø": "O", "Ł": "L", "İ": "I"})
# Greek and Cyrillic letters as place names are usually written in English; other scripts are not converted
_ALPHABETS = {**dict(zip("αβγδεζηθικλμνξοπρσςτυφχψω", "a v g d e z i th i k l m n x o p r s s t y f ch ps o".split())),
              **dict(zip("абвгдежзийклмнопрстуфхцчшщъыьэюяіїєґ", "a b v g d e zh z i y k l m n o p r s t u f h ts ch sh sht a y _ e yu ya i yi ye g".split()))}


def to_latin(text: str) -> str:
    """'Ταβέρνα Κληματαριά' -> 'taverna klimataria', 'Женски пазар' -> 'zhenski pazar'. Other text is unchanged."""
    if not re.search(r"[\u0370-\u03ff\u0400-\u04ff]", text):
        return text
    plain = "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("й", "y")) if not unicodedata.combining(c))
    return "".join(_ALPHABETS.get(c, c) for c in plain).replace("_", "").replace("oy", "ou").replace("mp", "b")


def fold_kinds(text: str) -> str:
    """'Mercat Central de València' -> 'market central valencia': filler words out, kinds of place in English."""
    words = re.findall(r"[a-z0-9]+", _ascii(to_latin(text).translate(_LETTERS)).lower())
    return " ".join(_FOLD.get(w, w) for w in words if w not in _FOREIGN_FILLERS)


def name_matches(query: str, name: str, city_words: set[str], by_sound: bool = True, fold: bool = False) -> bool:
    """A result in Latin script must contain more than half of the query's distinctive words (city name and filler words
    removed): 'Taipei City Urban Garden' must not become 'Urban Redevelopment office'. And when the query has words that
    are not about the kind of place (its proper name: Jingmei, Jiufen, Jade), at least half of THOSE must be in the result:
    'Jingmei Night Market' must not become 'Shilin Tourist Night Market'. Results named in another script
    (國父百年誕辰紀念館) are compared by sound (`sound_matches`) in a city whose place names romanise to
    pinyin; elsewhere (Tokyo: kanji read as pinyin never match romaji) such a name cannot be checked and is accepted."""
    if fold:
        name = to_latin(name)
    if not re.search(r"[A-Za-z]", name):
        return sound_matches(query, name, city_words) if by_sound else True
    if fold:
        query, name = fold_kinds(query), fold_kinds(name)
    q = _words(query) - city_words
    if not q:
        return True
    n = _words(name)
    if len(q & n) / len(q) <= 0.5:
        return False
    proper = q - CATEGORY_WORDS
    return not proper or len(proper & n) / len(proper) >= 0.5


def best_of(rows: list[tuple[float, float, str, str, str, str]], query: str = "",
            city_words: frozenset[str] = frozenset(), by_sound: bool = True, fold: bool = False) -> tuple[float, float, str, bool] | None:
    """rows = (lat, lng, name, osm_key, osm_value, addresstype), in the provider's order. The best non-area result
    (venues before streets before transport) whose name matches the query, or a broad flag when the query names an area
    (its top answer is an area, or it ends in 'District' / 'City'…), or None."""
    if not rows:
        return None
    if is_broad(rows[0][3], rows[0][4], rows[0][5]) or (query and names_an_area(query)):
        lat, lng, name, *_ = rows[0]
        return lat, lng, name, True
    places = [r for r in rows if not is_broad(r[3], r[4], r[5]) and is_venue(r[3], r[4])
              and (not query or name_matches(query, r[2], set(city_words), by_sound, fold))]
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


# Cache entries written before the stricter place match, the check of Chinese-only names or its
# limit to pinyin cities may hold a wrong place or a wrong miss: looked up again once. Misses carry the version too.
CACHE_VERSION = 4
_PHOTON_DOWN_UNTIL: dict[str, float] = {}  # photon_url -> monotonic time: a simple circuit breaker shared by every board
PHOTON_COOLDOWN_S = 300.0
PHOTON_STATS = {"lookups": 0, "failed": 0, "skipped": 0}  # since the process started (the live scripts print it)


def cache_valid(hit: dict | None) -> bool:
    """A landmark / rule entry, or a lookup or miss made with the current rules. Older ones, and old-format misses (None),
    are looked up again once: a stricter rule may have caused the miss."""
    if hit is None:
        return False
    return hit.get("provider") in ("landmark", "rule") or hit.get("v", 1) >= CACHE_VERSION


class Geocoder:
    """Place lookup: persistent cache → Photon (parallel) → Nominatim (≤ 1 request/s) → the city's landmark list.

    `provider="photon"` (the app's default) looks a whole batch up in parallel and falls back to Nominatim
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
        self.city_words = frozenset(_words(f"{city.get('label', '')} {city.get('city', '')} {city.get('country', '')} {city.get('local_name', '')} city"))
        self.fold = bool(city.get("custom"))  # match kinds of place across languages
        # names in Han characters are checked by their pinyin only where pinyin is the city's romanisation
        self.by_sound = (city.get("language") or {}).get("romanisation", "pinyin") == "pinyin"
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
        # a name in Han / kana normalises to "": key it by its own text, or every such name shares one entry
        name = normalise_place(query) or re.sub(r"\s+", " ", query.strip().lower())
        city = self.city.get("key") or self.city.get("label", self.city.get("city", ""))  # key: two cities can share a name
        base = f"{city}|{name}".lower()
        return base + (f"|{box[0]}" if box and box[0] != "city" else "")

    def _remember(self, key: str, value: dict | None) -> None:
        with self._cache_lock:
            self._cache[key] = {**value, "v": CACHE_VERSION} if value else {"miss": True, "v": CACHE_VERSION}
            self._save()

    def _from_cache(self, hit: dict | None) -> GeoResult | None:
        if not hit or hit.get("miss"):
            return None
        return GeoResult(hit["lat"], hit["lng"], hit["osm_name"], "cache", bool(hit.get("broad")),  # old entries: not broad
                         hit.get("provider", ""))

    # -- public
    def geocode(self, query: str, box: tuple[str, dict] | None = None, bias: tuple[float, float] | None = None) -> GeoResult | None:
        """`box` = (name, {west, south, east, north}) from `mobility.search_box`; None = the city's own box."""
        return self.geocode_many([query], box, bias)[query]

    def geocode_many(self, queries: list[str], box: tuple[str, dict] | None = None,
                     bias: tuple[float, float] | None = None, unchecked: set[str] | None = None) -> dict[str, GeoResult | None]:
        """`unchecked` (optional) collects the names no map service could check (down, refusing us, out of time): their
        None means "not checked", not "not found"."""
        out: dict[str, GeoResult | None] = {}
        todo: list[str] = []
        for q in dict.fromkeys(queries):
            if self.mock:
                lm = match_landmark(self.city, q)
                out[q] = GeoResult(lm["lat"], lm["lng"], lm["name"], "landmark", origin="landmark") if lm else None
            elif self._key(q, box) in self._cache and cache_valid(self._cache[self._key(q, box)]):  # a known miss is {"miss": True}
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
            with self._cache_lock:  # process-wide tally: an outage shows in the live reports
                PHOTON_STATS["lookups"] += len(found)
                PHOTON_STATS["failed"] += sum(1 for r in found.values() if r == "error")
            if found and all(r == "error" for r in found.values()):  # down or refusing us: skip it for a while
                _PHOTON_DOWN_UNTIL[self.photon_url] = time.monotonic() + PHOTON_COOLDOWN_S
                log.warning("Photon failed every lookup of this batch (down, or refusing this IP after too many requests); "
                            "using Nominatim (1 request/s) for %d min", int(PHOTON_COOLDOWN_S // 60))
        elif self.provider == "photon" and todo:  # in its cooldown: straight to Nominatim
            PHOTON_STATS["skipped"] += len(todo)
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
            if transient and out[q] is None and unchecked is not None:
                unchecked.add(q)
        return out

    def _settle(self, query: str, box, r: tuple | None, source: str, transient: bool) -> GeoResult | None:
        """Turn a provider answer into a result and cache it (failures are not cached: retried next time)."""
        key = self._key(query, box)
        if r is None and self._is_area_name(query):  # "Taipei", "Daan District": an area, never a fuzzy landmark
            c = self.city.get("center", {"lat": 0.0, "lng": 0.0})
            if not transient:
                self._remember(key, {"lat": c["lat"], "lng": c["lng"], "osm_name": query, "broad": True, "provider": "rule"})
            return GeoResult(c["lat"], c["lng"], query, "rule", True, "rule")
        lm = match_landmark(self.city, query)
        if r is not None:
            lat, lng, name, broad = r
            exact = lm is not None and normalise_place(query) in {normalise_place(n) for n in [lm["name"], *lm.get("aliases", [])]}
            if broad and exact:  # only an area matched, but our landmark list knows a place with exactly this name
                r = (lm["lat"], lm["lng"], lm["name"], False)
                lat, lng, name, broad = r
                source = "landmark"
            self._remember(key, {"lat": lat, "lng": lng, "osm_name": name, "broad": broad, "provider": source})
            return GeoResult(lat, lng, name, source, broad, source)
        if lm:  # nobody found it (or the network failed) but the landmark list knows it
            if not transient:
                self._remember(key, {"lat": lm["lat"], "lng": lm["lng"], "osm_name": lm["name"], "provider": "landmark"})
            return GeoResult(lm["lat"], lm["lng"], lm["name"], "landmark", origin="landmark")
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
        return best_of(rows, query, self.city_words, self.by_sound, self.fold)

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
                "accept-language": "en",  # an English name where the map has one (Photon: lang=en)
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
        return best_of(rows, query, self.city_words, self.by_sound, self.fold)


MAP_UNCHECKED = "map lookup failed or timed out"  # not the place's fault: Photon down and Nominatim out of time
APPROX = "approximate"  # audit `source` of a quest located at its neighbourhood


def name_variants(query: str, city: dict) -> list[str]:
    """Simpler spellings of a place name the map did not find: without the city's own words, without
    text in brackets, and each side of a " - " / ":" / "/" split that keeps >= 2 words. Pure; never the original; max 3.
    'Causeway Bay Books Taipei' -> 'Causeway Bay Books'; 'National Human Rights Museum - Jing-Mei Park' -> both sides."""
    city_words = _words(f"{city.get('label', '')} {city.get('city', '')}")
    base = re.sub(r"\s+", " ", re.sub(r"[(（\[].*?[)）\]]", " ", query)).strip(" ,-")
    out: list[str] = []

    def add(v: str) -> None:  # >= 2 words and a proper name in them ("main hall" alone would match any temple)
        v = re.sub(r"\s+", " ", v).strip(" ,-:/")
        if (v and len(v.split()) >= 2 and _words(v) - city_words - CATEGORY_WORDS
                and normalise_place(v) != normalise_place(query) and v not in out):
            out.append(v)

    def no_city(v: str) -> str:
        return " ".join(w for w in v.split() if not (_words(w) and _words(w) <= city_words)) or v

    add(base)
    add(no_city(base))
    for part in re.split(r"\s[-–—]\s|:|/", base):
        add(no_city(part))
    return out[:3]


def neighbourhood_query(neighborhood: str) -> str:
    """The neighbourhood as a map query: the part before a comma ('Datong, Taipei' -> 'Datong'); '' when not given."""
    n = (neighborhood or "").split(",")[0].strip()
    return "" if n in ("", "-", "–", "—") else n
SAME_VENUE_KM = 0.02  # ~the same map point; real neighbours can be 33 m apart (Din Tai Fung on Yongkang Street)


def landmark_key(city: dict, text: str) -> str | None:
    """The city landmark this name means, when it is the landmark's name or alias, possibly with words that only say what
    kind of place it is ('Xiangshan Park' = alias 'xiangshan'). Stricter than `match_landmark` on purpose: 'Huaxi Street
    Night Market' must not become Raohe."""
    n = normalise_place(text)
    if not n:
        return None
    nw = set(n.split())
    city_words = _words(f"{city.get('label', '')} {city.get('city', '')}")
    for lm in city.get("landmarks", []):
        for a in [lm["name"], *lm.get("aliases", [])]:
            aw = set(normalise_place(a).split())
            if aw and aw <= nw and {w.rstrip("s") for w in nw - aw} <= CATEGORY_WORDS | city_words:
                return normalise_place(lm["name"])
    return None


def map_name_is_specific(query: str, osm_name: str, city_words: set[str]) -> bool:
    """The map's name names THIS venue only when it carries every proper-name word of the query: 'Din Tai Fung Yongkang
    Street' -> map 'Din Tai Fung' is a chain name shared by every branch, so it cannot identify the venue."""
    proper = _words(query) - city_words - CATEGORY_WORDS
    return bool(osm_name) and proper <= _words(osm_name)


def venue_keys(c: Candidate, city: dict) -> list[str]:
    """Every name of the quest's venue: the query, the map's name (when it is specific), the landmark either one is
   . Two branches of a chain still meet as one venue only when < 20 m apart (`same_venue_checks`)."""
    city_words = _words(f"{city.get('label', '')} {city.get('city', '')}")
    osm = c.osm_name or ""
    specific = map_name_is_specific(c.place_query, osm, city_words)
    keys = [normalise_place(c.place_query), normalise_place(osm) if specific else "",
            landmark_key(city, c.place_query), landmark_key(city, osm) if specific else None]
    return list(dict.fromkeys(k for k in keys if k))


def same_venue_checks(cands: list[Candidate], seen: set[str], city: dict, prior: list[Candidate] = (),  # type: ignore[assignment]
                      seen_points: list[list[float]] = ()) -> tuple[list[Candidate], list[dict]]:  # type: ignore[assignment]
    """After geocoding: drop a quest whose venue was already seen under another name, or that is the same venue as an
    earlier quest of this batch or of `prior` (the first pass's survivors, on a retry): a shared name or < 20 m apart.
    `seen_points` = where the traveller's answered venues are: < 20 m from one = already seen, whatever its name (a map
    name in Han characters gives no key). Sets `venue_keys` on the survivors."""
    ok: list[Candidate] = []
    audit: list[dict] = []
    for c in cands:
        c = c.model_copy(update={"venue_keys": venue_keys(c, city)})
        hit = next((k for k in c.venue_keys if k in seen), None)
        if hit is None and not c.place_approx and c.lat is not None and c.lng is not None and any(
                haversine(lat, lng, c.lat, c.lng) < SAME_VENUE_KM for lat, lng in seen_points):
            hit = "the same map point"
        exact = not c.place_approx  # an approximate point is a neighbourhood centre, not a venue: names only
        twin = next((o for o in [*prior, *ok] if set(o.venue_keys) & set(c.venue_keys)
                     or (exact and not o.place_approx and o.lat is not None and c.lat is not None
                         and haversine(o.lat, o.lng, c.lat, c.lng) < SAME_VENUE_KM)), None)
        if hit:
            audit.append(_row(c, "dropped", f"place already seen (as {hit})", stage="geocode"))
        elif twin:
            audit.append(_row(c, "dropped", f"same place as another quest ({twin.title})", stage="geocode"))
        else:
            ok.append(c)
    return ok, audit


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
           exclude: frozenset[str] | set[str] = frozenset(), prior: list[Candidate] = ()) -> VerifyResult:  # type: ignore[assignment]
    """business checks → hard filters → geocode survivors → distance. Returns survivors (with lat/lng/km) + audit.
    `exclude` = extra normalised places to avoid (the board being replaced: one-round exclusion).
    `prior` = quests already kept for this board (a retry): no venue twin of them may pass."""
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
    unchecked: set[str] = set()
    found = geocoder.geocode_many([c.place_query for c in stage2], box, bias, unchecked)  # one batch: parallel with Photon
    # a miss gets a second chance: simpler spellings of the name, then the quest's neighbourhood
    missed = [c for c in stage2 if found.get(c.place_query) is None]
    variants = {c.quest_id: name_variants(c.place_query, geocoder.city) for c in missed}
    by_variant = geocoder.geocode_many([v for vs in variants.values() for v in vs], box, bias) if missed else {}
    via_variant: dict[str, GeoResult] = {}
    for c in missed:
        g = next((by_variant[v] for v in variants[c.quest_id] if by_variant.get(v) and not by_variant[v].broad), None)
        if g:
            via_variant[c.quest_id] = g
    still = [c for c in missed if c.quest_id not in via_variant and neighbourhood_query(c.neighborhood)]
    hoods = geocoder.geocode_many([neighbourhood_query(c.neighborhood) for c in still], box, bias) if still else {}
    for c in stage2:
        g = via_variant.get(c.quest_id) or found.get(c.place_query)
        if g is None:
            h = hoods.get(neighbourhood_query(c.neighborhood)) if neighbourhood_query(c.neighborhood) else None
            if h is not None and h.from_map:  # never the fuzzy landmark list or the whole-city centre: too vague / wrong
                c = c.model_copy(update={"lat": h.lat, "lng": h.lng, "osm_name": None, "place_approx": True})
                sources[c.quest_id] = APPROX
                located.append(c)
                continue
            reason = MAP_UNCHECKED if c.place_query in unchecked else "place not found"
            audit.append(_row(c, "dropped", reason, stage="geocode"))
            continue
        if g.broad:
            audit.append(_row(c, "dropped", f"too broad: an area, not a place ({g.osm_name})", stage="geocode"))
            continue
        c = c.model_copy(update={"lat": g.lat, "lng": g.lng, "osm_name": g.osm_name})
        sources[c.quest_id] = g.source if c.quest_id not in via_variant else f"{g.source}, name variant"
        located.append(c)
    located, a = same_venue_checks(located, set(trip.seen_places) | set(exclude), geocoder.city, list(prior),
                                  trip.seen_points)
    audit += a
    survivors, a, needs_anchor = distance_filter(located, trip.anchor, trip.session_constraints, mobility.radius_km(trip))
    audit += a
    for c in survivors:
        why = f"approximate: located at its neighbourhood ({neighbourhood_query(c.neighborhood)})" if c.place_approx else None
        audit.append(_row(c, "kept", why, stage="ok", source=sources.get(c.quest_id)))
    return VerifyResult(survivors, audit, needs_anchor, dropped=len(cands) - len(survivors))
