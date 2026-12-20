"""Any city: the traveller searches for a city and the app builds its file by itself.

1. `search`: the map (Photon, OpenStreetMap) finds cities and towns by name, with region and country, so the right
   Valencia can be chosen.
2. `create`: writes data/custom_cities/<key>.json at once with what a board needs: centre, map box, language, time zone.
3. `enrich` (background, ~10 s): the well-known places with their photos (Wikipedia) and a short local guide
   (Wikivoyage, written by people). A first board waits a little for it (`wait_ready`); if it fails, the app works
   without it and tries again on a later board.

No AI call here: every fact comes from open data or from the tables below. These cities are marked `custom`; the curated
ones (data/cities) are checked by hand and never changed here.
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
from difflib import SequenceMatcher
from importlib import resources
from pathlib import Path

import httpx
from pydantic import BaseModel, Field

from . import config
from .city_builder import KM_PER_DEG_LAT, WIKI_API, add_photos, box_from_center, clean_name, in_box, landmark_row, pick_landmarks
from .logs import get_logger
from .util import _ascii

log = get_logger()
VOYAGE_API = "https://en.wikivoyage.org/w/api.php"
N_LANDMARKS = 40
# kinds of place the curated cities' filter (made for Taiwan and Japan) does not know
MORE_PLACES = ("basilica", "chapel", "abbey", "monastery", "convent", "synagogue", "madrasa", "medersa", "zawiya", "religious building",
               "civil building", "cultural property", "fortification", "city walls", "citadel", "cemetery", "opera house", "fountain",
               "lighthouse", "waterfall", "canal", "souk", "bazaar", "town hall", "city hall", "arena", "archaeological site",
               "viewpoint", "promenade", "pyramid", "stupa", "monolith", "hot spring", "botanical")
POPULAR_KM = 8  # well-known places are searched this far from the centre
RADIUS_MIN_KM, RADIUS_MAX_KM = 6.0, 15.0  # the map box around the centre
GUIDE_LINE = 420  # characters per line of the local guide
TIMEOUT_S = 15.0


# ---- language and time zone (tables, no network) ------------------------------------------------------------
_SAY = "simple pronunciation for English speakers, with the stressed syllable in capitals"
# code: (name for the AI, language tag, label of the script, label and description of the pronunciation)
LANGUAGES: dict[str, tuple[str, str, str, str, str]] = {
    "en": ("English", "en", "English", "say it", "the same English text again"),
    "zh": ("Mandarin Chinese written in Simplified Chinese characters", "zh-Hans", "中文", "pinyin", "pinyin with tone marks"),
    "tw": ("Mandarin Chinese written in Traditional Chinese characters", "zh-Hant", "中文", "pinyin", "pinyin with tone marks"),
    "yue": ("Cantonese written in Traditional Chinese characters", "zh-HK", "中文", "jyutping", "Jyutping romanisation"),
    "ja": ("Japanese", "ja", "日本語", "romaji", "Hepburn romaji"),
    "ko": ("Korean", "ko", "한국어", "romanised", "Revised Romanization"),
    "th": ("Thai", "th", "ไทย", "romanised", "simple romanisation"), "lo": ("Lao", "lo", "ລາວ", "romanised", "simple romanisation"),
    "km": ("Khmer", "km", "ខ្មែរ", "romanised", "simple romanisation"), "my": ("Burmese", "my", "မြန်မာ", "romanised", "simple romanisation"),
    "ar": ("Arabic", "ar", "العربية", "romanised", "simple romanisation"), "he": ("Hebrew", "he", "עברית", "romanised", "simple romanisation"),
    "fa": ("Persian", "fa", "فارسی", "romanised", "simple romanisation"), "ur": ("Urdu", "ur", "اردو", "romanised", "simple romanisation"),
    "hi": ("Hindi", "hi", "हिन्दी", "romanised", "simple romanisation"), "bn": ("Bengali", "bn", "বাংলা", "romanised", "simple romanisation"),
    "ta": ("Tamil", "ta", "தமிழ்", "romanised", "simple romanisation"), "te": ("Telugu", "te", "తెలుగు", "romanised", "simple romanisation"),
    "ne": ("Nepali", "ne", "नेपाली", "romanised", "simple romanisation"), "si": ("Sinhala", "si", "සිංහල", "romanised", "simple romanisation"),
    "ru": ("Russian", "ru", "Русский", "romanised", "simple romanisation"), "uk": ("Ukrainian", "uk", "Українська", "romanised", "simple romanisation"),
    "bg": ("Bulgarian", "bg", "Български", "romanised", "simple romanisation"), "sr": ("Serbian", "sr", "Srpski", "say it", _SAY),
    "mk": ("Macedonian", "mk", "Македонски", "romanised", "simple romanisation"), "mn": ("Mongolian", "mn", "Монгол", "romanised", "simple romanisation"),
    "el": ("Greek", "el", "Ελληνικά", "romanised", "simple romanisation"), "ka": ("Georgian", "ka", "ქართული", "romanised", "simple romanisation"),
    "hy": ("Armenian", "hy", "Հայերեն", "romanised", "simple romanisation"), "am": ("Amharic", "am", "አማርኛ", "romanised", "simple romanisation"),
    **{k: (name, k, label, "say it", _SAY) for k, name, label in (
        ("es", "Spanish", "Español"), ("fr", "French", "Français"), ("pt", "Portuguese", "Português"), ("it", "Italian", "Italiano"),
        ("de", "German", "Deutsch"), ("nl", "Dutch", "Nederlands"), ("da", "Danish", "Dansk"), ("sv", "Swedish", "Svenska"),
        ("no", "Norwegian", "Norsk"), ("fi", "Finnish", "Suomi"), ("is", "Icelandic", "Íslenska"), ("pl", "Polish", "Polski"),
        ("cs", "Czech", "Čeština"), ("sk", "Slovak", "Slovenčina"), ("hu", "Hungarian", "Magyar"), ("ro", "Romanian", "Română"),
        ("hr", "Croatian", "Hrvatski"), ("bs", "Bosnian", "Bosanski"), ("sl", "Slovenian", "Slovenščina"), ("sq", "Albanian", "Shqip"),
        ("et", "Estonian", "Eesti"), ("lv", "Latvian", "Latviešu"), ("lt", "Lithuanian", "Lietuvių"), ("tr", "Turkish", "Türkçe"),
        ("az", "Azerbaijani", "Azərbaycanca"), ("uz", "Uzbek", "Oʻzbekcha"), ("vi", "Vietnamese", "Tiếng Việt"),
        ("id", "Indonesian", "Bahasa Indonesia"), ("ms", "Malay", "Bahasa Melayu"), ("tl", "Filipino (Tagalog)", "Filipino"),
        ("sw", "Swahili", "Kiswahili"), ("ca", "Catalan", "Català"), ("mt", "Maltese", "Malti"))},
}
# the everyday language by country (ISO code); a country not listed uses English
COUNTRY_LANGUAGE = {cc: lang for lang, ccs in {
    "es": "es mx ar co pe cl ec ve uy py bo cr pa gt hn sv ni do cu pr gq", "fr": "fr mc sn ci ml bf ne tg bj cm ga cg cd mg ht re gp mq gf pf nc",
    "pt": "pt br ao mz cv gw st", "it": "it sm va", "de": "de at li", "nl": "nl sr aw cw", "da": "dk gl fo", "sv": "se ax", "no": "no sj",
    "fi": "fi", "is": "is", "pl": "pl", "cs": "cz", "sk": "sk", "hu": "hu", "ro": "ro md", "hr": "hr", "bs": "ba", "sl": "si", "sq": "al xk",
    "et": "ee", "lv": "lv", "lt": "lt", "tr": "tr", "az": "az", "uz": "uz", "vi": "vn", "id": "id", "ms": "my bn", "tl": "ph", "sw": "tz ke ug",
    "ca": "ad", "mt": "mt", "zh": "cn", "tw": "tw", "yue": "hk mo", "ja": "jp", "ko": "kr kp", "th": "th", "lo": "la", "km": "kh", "my": "mm",
    "ar": "ae sa qa kw bh om ye jo lb sy iq ps eg ly tn dz ma mr sd dj", "he": "il", "fa": "ir af", "ur": "pk", "hi": "in", "bn": "bd",
    "ne": "np", "si": "lk", "ru": "ru by kz kg tj tm", "uk": "ua", "bg": "bg", "sr": "rs me", "mk": "mk", "mn": "mn", "el": "gr cy",
    "ka": "ge", "hy": "am", "am": "et",
}.items() for cc in ccs.split()}
COUNTRY_LANGUAGE["et"] = "am"  # Ethiopia ("et" is also the code of the Estonian language)
COUNTRY_LANGUAGE["be"] = "nl"
COUNTRY_LANGUAGE["ch"] = "de"
COUNTRY_LANGUAGE["lu"] = "fr"
# regions that speak another language than the rest of the country: (country, words of the region's or city's name)
REGION_LANGUAGE = [("ca", ("quebec", "québec"), "fr"), ("be", ("brussels", "wallonia", "liège", "liege", "namur", "hainaut"), "fr"),
                   ("ch", ("geneva", "vaud", "neuchâtel", "neuchatel", "jura", "fribourg", "valais"), "fr"), ("ch", ("ticino",), "it"),
                   ("cn", ("hong kong", "macau", "macao"), "yue"), ("in", ("tamil nadu", "puducherry"), "ta"),
                   ("in", ("telangana", "andhra pradesh"), "te"), ("in", ("west bengal",), "bn")]


def language_for(countrycode: str, *places: str) -> dict:
    """The language block of the city file. `places` = the region's and the city's names."""
    cc, where = countrycode.lower(), " ".join(p for p in places if p).lower()
    code = next((lang for c, words, lang in REGION_LANGUAGE if c == cc and any(w in where for w in words)), COUNTRY_LANGUAGE.get(cc, "en"))
    name, tag, script, romanisation, hint = LANGUAGES[code]
    return {"name": name, "tag": tag, "script_label": script, "romanisation": romanisation, "romanisation_hint": hint}


def _zone_table() -> list[tuple[str, float, float, str]]:
    """(country, lat, lng, zone) rows of the time zone database: one row per zone and country."""
    def deg(s: str, n: int) -> float:  # +DDMM[SS] / +DDDMM[SS]
        body = s[1:]
        v = int(body[:n]) + int(body[n:n + 2]) / 60 + (int(body[n + 2:]) / 3600 if len(body) > n + 2 else 0)
        return -v if s[0] == "-" else v
    rows = []
    for line in resources.files("tzdata.zoneinfo").joinpath("zone.tab").read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        cc, coords, zone = line.split("\t")[:3]
        m = re.match(r"([+-]\d+)([+-]\d+)", coords)
        rows.append((cc.lower(), deg(m[1], 2), deg(m[2], 3), zone))
    return rows


def timezone_for(countrycode: str, lat: float, lng: float) -> str:
    """The country's time zone whose main city is nearest: exact for one-zone countries, a good guess near a border."""
    try:
        rows = _zone_table()
    except (OSError, ModuleNotFoundError):
        return "UTC"
    rows = [r for r in rows if r[0] == countrycode.lower()] or rows

    def far(r) -> float:
        return (r[1] - lat) ** 2 + (((r[2] - lng + 180) % 360 - 180) * math.cos(math.radians(lat))) ** 2
    return min(rows, key=far)[3]


# ---- search -------------------------------------------------------------------------------------------------
class CityMatch(BaseModel):
    """One answer of the city search, sent back by the app to add it."""

    name: str = Field(min_length=1, max_length=80)
    state: str = Field("", max_length=80)
    country: str = Field("", max_length=80)
    countrycode: str = Field("", max_length=3)
    lat: float = Field(ge=-85, le=85)
    lng: float = Field(ge=-180, le=180)
    extent: list[float] | None = Field(None, max_length=4)  # west, north, east, south
    osm_id: int = 0


class CitySearchError(RuntimeError):
    """The map service did not answer."""


def _client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(transport=transport, timeout=TIMEOUT_S, headers={"User-Agent": config.get_settings().nominatim_user_agent})


def _matches(j: dict) -> list[CityMatch]:
    out, seen = [], set()
    for f in j.get("features", []):
        p, (lng, lat) = f.get("properties", {}), f["geometry"]["coordinates"][:2]
        key = (p.get("name"), p.get("state"), p.get("countrycode"))
        if not p.get("name") or key in seen:
            continue
        seen.add(key)
        ext = p.get("extent")
        out.append(CityMatch(name=p["name"][:80], state=(p.get("state") or "")[:80], country=(p.get("country") or "")[:80],
                             countrycode=(p.get("countrycode") or "").lower(), lat=lat, lng=lng,
                             extent=ext if isinstance(ext, list) and len(ext) == 4 else None, osm_id=p.get("osm_id") or 0))
    return out


def search(query: str, transport: httpx.BaseTransport | None = None, limit: int = 6) -> list[CityMatch]:
    """Cities and towns with this name, the best known first. Villages and islands are asked for only when no city or town
    really has the name (the map also answers with names that merely look alike)."""
    q = " ".join(query.split())[:80]
    if len(q) < 2:
        return []
    url = f"{config.get_settings().photon_url.rstrip('/')}/api/"
    try:
        with _client(transport) as c:
            alike: list[CityMatch] = []
            for kinds in (("place:city", "place:town"), ("place:village", "place:municipality", "place:island")):
                r = c.get(url, params=[("q", q), ("limit", str(limit)), ("lang", "en"), *[("osm_tag", k) for k in kinds]])
                r.raise_for_status()
                found = _matches(r.json())
                named = [m for m in found if similar(q.split(",")[0], m.name)]
                if named:
                    return named + [m for m in found if m not in named][:limit - len(named)]
                alike += found
            return alike[:limit]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        raise CitySearchError("The map search did not answer. Please try again in a moment.") from e


# ---- the city file ------------------------------------------------------------------------------------------
def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _ascii(text).lower()).strip("_")


def similar(a: str, b: str) -> bool:
    """The same name, allowing for spelling ("Marrakesh" / "Marrakech", "Sevilla" / "Seville") and longer official names."""
    x, y = _slug(a).replace("_", ""), _slug(b).replace("_", "")
    return bool(x and y) and (x == y or (min(len(x), len(y)) >= 4 and (x.startswith(y) or y.startswith(x)))
                              or SequenceMatcher(None, x, y).ratio() >= 0.8)


def curated_match(m: CityMatch) -> str | None:
    """A curated city at the same place (Taipei, Tokyo): use the hand-made file."""
    for key in config.list_cities():
        c = config.load_city(key)
        if not c.get("custom") and _slug(c.get("label", key)) == _slug(m.name) and in_box(m.lat, m.lng, c["viewbox"]):
            return key
    return None


def radius_km(m: CityMatch) -> float:
    """Half the size of the city on the map, between 6 and 15 km (borders can be far larger than the city itself)."""
    if not m.extent:
        return 8.0
    w, n, e, s = m.extent
    h = abs(n - s) * KM_PER_DEG_LAT / 2
    v = abs(e - w) * KM_PER_DEG_LAT * math.cos(math.radians(m.lat)) / 2
    return round(min(RADIUS_MAX_KM, max(RADIUS_MIN_KM, h, v)), 1)


def city_file(m: CityMatch, key: str) -> dict:
    """Everything a board needs, from the search answer alone."""
    where = [m.name, *([m.state] if m.countrycode in ("us", "ca") and m.state and m.state != m.name else []), m.country]
    return {"key": key, "custom": True, "ready": False, "city": m.name, "label": m.name, "country": m.country,
            "prompt_name": ", ".join(dict.fromkeys(w for w in where if w)), "region": "Your cities", "state": m.state,
            "timezone": timezone_for(m.countrycode, m.lat, m.lng), "language": language_for(m.countrycode, m.state, m.name), "guide": [],
            "center": {"lat": round(m.lat, 5), "lng": round(m.lng, 5)}, "viewbox": box_from_center(m.lat, m.lng, radius_km(m)),
            "note": "Built by the app from OpenStreetMap, Wikipedia and Wikivoyage; not checked by hand.", "landmarks": []}


def _write(key: str, data: dict) -> None:
    d = config.custom_cities_dir()
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f"{key}.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, d / f"{key}.json")


def create(m: CityMatch) -> str:
    """Add the city (or find it when it is there already) and return its key."""
    known = curated_match(m)
    if known:
        return known
    key = "_".join(x for x in (_slug(m.name) or "city", _slug(m.countrycode), str(m.osm_id) if m.osm_id else
                               f"{round(m.lat * 100)}_{round(m.lng * 100)}".replace("-", "m")) if x)
    if key not in config.list_cities():
        _write(key, city_file(m, key))
    start_enrich(key)
    return key


# ---- enrichment: places, photos, guide ------------------------------------------------------------------------
def popular_places(c: httpx.Client, city: dict) -> list[dict]:
    """Landmark rows: the articles near the centre that Wikipedia links to most, kept when they are a place to visit."""
    ctr, lang = city["center"], city["language"]["tag"].split("-")[0]
    r = c.get(WIKI_API, params={"action": "query", "list": "search", "srsearch": f"nearcoord:{POPULAR_KM}km,{ctr['lat']},{ctr['lng']}",
                                "srsort": "incoming_links_desc", "srlimit": 250, "srprop": "", "format": "json", "formatversion": 2})
    r.raise_for_status()
    ids = [x["pageid"] for x in r.json().get("query", {}).get("search", [])]
    order, pages = {pid: i for i, pid in enumerate(ids)}, []
    for i in range(0, len(ids), 50):
        r = c.get(WIKI_API, params={"action": "query", "pageids": "|".join(map(str, ids[i:i + 50])), "prop": "coordinates|description|langlinks",
                                    "colimit": "max", "lllang": lang, "lllimit": "max", "format": "json", "formatversion": 2})
        r.raise_for_status()
        for p in r.json().get("query", {}).get("pages", []):
            co = (p.get("coordinates") or [{}])[0]
            if co.get("lat") is not None:
                pages.append({"pageid": p["pageid"], "title": p["title"], "lat": co["lat"], "lng": co["lon"], "description": p.get("description", ""),
                              "length": len(ids) - order.get(p["pageid"], len(ids)), "local": (p.get("langlinks") or [{}])[0].get("title", "")})
    return [landmark_row(p, "") for p in pick_landmarks(pages, city["viewbox"], city["label"], N_LANDMARKS, more_words=MORE_PLACES)]


def sections(extract: str) -> dict[str, str]:
    """A Wikivoyage article's text by top-level heading; '' = its introduction."""
    parts = re.split(r"^== ([^=\n]+?) ==[ \t]*$", extract, flags=re.M)
    return {"": parts[0], **{h.strip(): b for h, b in zip(parts[1::2], parts[2::2])}}


def prose(text: str, limit: int = GUIDE_LINE) -> str:
    """The first full sentences of a section, up to `limit` characters: no headings, listings, phone numbers or prices."""
    kept, size = [], 0
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if len(line) < 60 or line.startswith("=") or re.search(r"☏|https?:|www\.|@|\(updated|^\d+ ", line):
            continue
        for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý\"'“])", line):
            if size + len(s) > limit:
                return " ".join(kept)
            if re.search(r"[€$£¥₩₹]|\d{1,2}[:.]\d{2}|\b(?:19|20)\d{2}\b.*\b(?:19|20)\d{2}\b", s) or not re.search(r"[.!?…\"”')]$", s):
                continue
            kept.append(s)
            size += len(s) + 1
    return " ".join(kept)


def guide_lines(city: str, city_text: str, country: str, country_text: str) -> list[str]:
    """The city's guide for the prompts: a few sentences per topic, quoted from Wikivoyage."""
    a, b = sections(city_text) if city_text else {}, sections(country_text) if country_text else {}
    rows = [(f"About {city}", a.get("", "")), ("Districts", a.get("Districts", "")), ("Background", a.get("Understand", "")),
            ("Food", a.get("Eat") or b.get("Eat", "")), ("Drinks and nights out", a.get("Drink") or b.get("Drink", "")),
            ("Shopping", a.get("Buy", "")), ("Getting around", a.get("Get around", "")), ("Language", a.get("Talk") or b.get("Talk", "")),
            ("Etiquette", a.get("Respect") or b.get("Respect", "")), ("Safety", a.get("Stay safe", ""))]
    out = []
    for topic, text in rows:
        p = prose(text)
        if len(p) >= 60:
            out.append(f"{topic}: {p}")
    return out


def _voyage_text(c: httpx.Client, title: str) -> str:
    r = c.get(VOYAGE_API, params={"action": "query", "prop": "extracts", "explaintext": 1, "exsectionformat": "wiki", "titles": title,
                                  "redirects": 1, "format": "json", "formatversion": 2})
    r.raise_for_status()
    pages = r.json().get("query", {}).get("pages", [])
    return pages[0].get("extract", "") if pages and not pages[0].get("missing") else ""


def local_guide(c: httpx.Client, city: dict) -> tuple[list[str], list[dict]]:
    """(guide lines, sources). The article is the one AT the city's coordinates, so a namesake is never used."""
    ctr = city["center"]
    r = c.get(VOYAGE_API, params={"action": "query", "list": "geosearch", "gscoord": f"{ctr['lat']}|{ctr['lng']}", "gsradius": 10000,
                                  "gslimit": 30, "format": "json", "formatversion": 2})
    r.raise_for_status()
    titles = [g["title"] for g in r.json().get("query", {}).get("geosearch", [])]
    names = [n for n in (city["label"], city.get("local_name", "")) if n]
    title = next((t for t in titles if "/" not in t and any(similar(clean_name(t), n) for n in names)), None)  # "/": a district's page
    texts = [(_t, _voyage_text(c, _t)) if _t else ("", "") for _t in (title, city.get("country"))]
    lines = guide_lines(city["label"], texts[0][1], city.get("country", ""), texts[1][1])
    return lines, [{"title": t, "url": f"https://en.wikivoyage.org/wiki/{t.replace(' ', '_')}", "license": "CC BY-SA 4.0"} for t, x in texts if x]


def local_name(c: httpx.Client, city: dict) -> str:
    """The city's own name ("Sevilla"), so that "Catedral de Sevilla" is read as the city's cathedral."""
    lang = city["language"]["tag"].split("-")[0]
    if lang == "en":
        return ""
    r = c.get(WIKI_API, params={"action": "query", "titles": city["label"], "prop": "langlinks|coordinates", "lllang": lang, "redirects": 1,
                                "format": "json", "formatversion": 2})
    r.raise_for_status()
    p = (r.json().get("query", {}).get("pages") or [{}])[0]
    co = (p.get("coordinates") or [{}])[0]
    if co.get("lat") is None or not in_box(co["lat"], co["lon"], city["viewbox"]):
        return ""  # a namesake's article
    return clean_name((p.get("langlinks") or [{}])[0].get("title", ""))


def enrich(key: str, transport: httpx.BaseTransport | None = None) -> bool:
    """Fill in the places, photos and guide. Each part may fail on its own; `ready` only when all of them answered."""
    data, ok = config.load_city(key), True
    with _client(transport) as c:
        for part in ("local_name", "landmarks", "guide", "photos"):
            try:
                if part == "local_name":
                    data["local_name"] = local_name(c, data)
                elif part == "landmarks":
                    data["landmarks"] = popular_places(c, data)
                elif part == "guide":
                    data["guide"], data["guide_sources"] = local_guide(c, data)
                elif data["landmarks"]:
                    add_photos(data, c, pause=0.02)
            except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as e:
                ok = False
                log.warning("city %s: %s not available (%s)", key, part, type(e).__name__)
    data["ready"] = ok
    _write(key, data)
    log.info("city %s: %d places, %d guide lines%s", key, len(data["landmarks"]), len(data["guide"]), "" if ok else " (incomplete)")
    return ok


_JOBS: dict[str, threading.Thread] = {}
_JOBS_LOCK = threading.Lock()


def start_enrich(key: str) -> threading.Thread | None:
    """Run `enrich` in the background, once at a time per city. None: nothing to do (curated, ready, or offline mode)."""
    if config.get_settings().geo_mock:
        return None
    with _JOBS_LOCK:
        job = _JOBS.get(key)
        if job and job.is_alive():
            return job
        try:
            c = config.load_city(key)
        except (OSError, ValueError):
            return None
        if not c.get("custom") or c.get("ready"):
            return None
        job = _JOBS[key] = threading.Thread(target=_safely, args=(key,), name=f"city-{key}", daemon=True)
        job.start()
        return job


def _safely(key: str) -> None:
    try:
        enrich(key)
    except Exception:  # a background task must never take the app down
        log.warning("city %s could not be completed", key, exc_info=True)


def wait_ready(key: str, seconds: float = 20.0) -> None:
    """Before a board is written: give the background work a moment, so the first board already knows the city."""
    job = start_enrich(key)
    if job:
        job.join(seconds)
