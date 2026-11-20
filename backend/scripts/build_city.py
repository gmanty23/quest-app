"""Team tool (needs network, NOT run in CI): build data/cities/<key>.json for a curated city (DECISIONS #96).

    python backend/scripts/build_city.py tokyo             # cities listed in backend/scripts/cities.json
    python backend/scripts/build_city.py --all
    python backend/scripts/build_city.py tokyo --dry-run   # print the landmarks, write nothing
    python backend/scripts/build_city.py taipei tokyo --photos   # only add / refresh the landmark photos (DECISIONS #101)

For each city: the centre from a map lookup (Photon, or the manifest's `center`); the map box = centre ± radius_km.
Landmarks come from two sources (DECISIONS #99):
  - `include` (hand-picked, kept first, in order): a Wikipedia title, or an object {wiki?, name?, query?, local?,
    aliases?, indoor?, lat?, lng?}. Coordinates: hand-checked `lat`/`lng`, else Wikipedia (primary or secondary), else
    a map search of `query`/`name` inside the box; the local-language title (Wikipedia langlinks) or `local` becomes an alias.
  - `auto_picks` (default 30 without `include`, 0 with it): Wikipedia's nearby search over a grid covering the box,
    only real places inside the box (stations, streets, districts, schools... are filtered out by their description),
    ranked by article length (a proxy for how notable a place is), minus the titles in `exclude`.
Each landmark gets an `indoor` flag (keyword rule unless given), a neighbourhood (reverse map lookup), aliases, and a
`photo`: the free lead image of its Wikipedia article with its Commons credit, kept only when the article is in the city
(DECISIONS #101). Facts, coordinates and photos come from code and open data, never from the AI.

Wikipedia and Photon need a User-Agent with contact details: it is read from NOMINATIM_USER_AGENT (backend/.env),
the same setting the app's research uses. Check the result by hand (scripts/check_landmarks.py) before committing.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from datetime import date
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app import photos  # noqa: E402  (pure helpers shared with the app's research)

MANIFEST = Path(__file__).resolve().parent / "cities.json"
WIKI_API = "https://en.wikipedia.org/w/api.php"
PHOTON = "https://photon.komoot.io"
N_LANDMARKS = 30
GRID_STEP_KM = 5.0  # query points every 5 km...
QUERY_RADIUS_M = 4000  # ...each covering 4 km (> half the cell diagonal, 3.5 km), so the whole box is covered
KM_PER_DEG_LAT = 111.32

# a description with one of these words is a place a traveller would visit...
PLACE_WORDS = ("museum", "temple", "shrine", "park", "market", "castle", "palace", "tower", "garden", "gallery",
               "monument", "memorial", "fort", "church", "cathedral", "mosque", "landmark", "historic", "heritage",
               "theatre", "theater", "observatory", "mountain", "hill", "lake", "river", "beach", "zoo", "aquarium",
               "square", "plaza", "bridge", "pagoda", "gate", "library", "concert hall", "stadium", "night market",
               "old street", "harbour", "harbor", "pier", "island", "tomb", "mausoleum", "ruins", "art")
# ...and is none of these. Title only: descriptions often say where a place is ("temple in Wan Chai District")
NOT_PLACE_TITLE = ("station", "metro", "mrt", "subway", "railway", "line", "street", "road", "avenue", "boulevard",
                   "expressway", "highway", "interchange", "district", "ward", "borough", "village", "township",
                   "school", "university", "college", "academy", "hospital", "company", "airport", "office",
                   "crossing", "tunnel", "downtown")
# Title or description: what the thing IS
NOT_PLACE_ANY = ("railway station", "metro station", "subway station", "rail line", "special ward", "ward of",
                 "administrative", "constituency", "electoral", "school", "university", "college", "hospital", "clinic",
                 "company", "corporation", "airport", "apartment", "residential", "office building", "embassy",
                 "consulate", "police", "prison", "court", "television", "radio", "newspaper", "politician", "film",
                 "album", "neighbourhood", "neighborhood", "area of", "suburb", "tunnel", "immigration", "home for the aged",
                 "elderly", "nursing home", "care home", "orphanage")
# never a place to visit, even when the title has a place word ("Siege of Fort Zeelandia", "Diocese of Tainan")
NEVER_WORDS = ("siege", "battle", "war", "rebellion", "uprising", "incident", "massacre", "treaty", "earthquake",
               "typhoon", "diocese", "archdiocese", "county", "prefecture", "province", "plain", "basin", "destroyer",
               "ship", "frigate", "submarine", "-class", "uss", "festival", "election", "dynasty", "kingdom", "timeline",
               "history of", "list of", "restoration", "revolt", "agency", "ministry", "government", "greater",
               "metropolitan area", "capital of", "former capital", "robot", "android", "era", "period", "disaster",
               "explosion", "fire", "collapse", "crush", "assassination", "versus", "ceremony", "olympics", "rivalry",
               "faculty", "association", "council", "union", "confederation", "broadcasting", "garrison", "empire",
               "hotel", "chain", "network", "team", "club", "league", "championship", "tournament")
INDOOR_WORDS = ("museum", "gallery", "library", "theatre", "theater", "concert hall", "hall", "mall", "department store",
                "aquarium", "cinema", "exhibition", "arena", "dome", "indoor")


# ---- pure helpers (unit-tested) ---------------------------------------------------------------------
def box_from_center(lat: float, lng: float, radius_km: float) -> dict:
    """The city's map box: centre ± radius_km (rounded to 4 decimals, ~10 m)."""
    dlat = radius_km / KM_PER_DEG_LAT
    dlng = radius_km / (KM_PER_DEG_LAT * math.cos(math.radians(lat)))
    return {"west": round(lng - dlng, 4), "south": round(lat - dlat, 4), "east": round(lng + dlng, 4),
            "north": round(lat + dlat, 4)}


def grid_points(box: dict, step_km: float = GRID_STEP_KM) -> list[tuple[float, float]]:
    """Centres of step_km cells covering the box (row by row, south to north)."""
    mid_lat = (box["south"] + box["north"]) / 2
    h_km = (box["north"] - box["south"]) * KM_PER_DEG_LAT
    w_km = (box["east"] - box["west"]) * KM_PER_DEG_LAT * math.cos(math.radians(mid_lat))
    rows, cols = max(1, math.ceil(h_km / step_km)), max(1, math.ceil(w_km / step_km))
    return [(round(box["south"] + (r + 0.5) * (box["north"] - box["south"]) / rows, 5),
             round(box["west"] + (c + 0.5) * (box["east"] - box["west"]) / cols, 5))
            for r in range(rows) for c in range(cols)]


def in_box(lat: float, lng: float, box: dict) -> bool:
    return box["south"] <= lat <= box["north"] and box["west"] <= lng <= box["east"]


def _has(text: str, words) -> bool:
    """Whole words (a plural 's' allowed): 'art' matches 'art' and 'arts' but not 'artillery' or 'Martial'."""
    return any(re.search(rf"\b{re.escape(w)}s?\b", text) for w in words)


def is_place(title: str, description: str, city: str) -> bool:
    """A sightseeing place? Not the city itself, not a station / street / district / school / company..."""
    t, d = title.lower(), (description or "").lower()
    if t == city.lower() or t.startswith(f"{city.lower()} (") or _has(t, NEVER_WORDS) or _has(d, NEVER_WORDS):
        return False
    if not (_has(d, PLACE_WORDS) or _has(t, PLACE_WORDS)):  # positive filter: it must say it is a place to visit
        return False
    return not (_has(t, NOT_PLACE_TITLE) or _has(t, NOT_PLACE_ANY) or _has(d, NOT_PLACE_ANY))


def is_indoor(title: str, description: str) -> bool:
    return _has(f"{title} {description or ''}".lower(), INDOOR_WORDS)


def clean_name(title: str) -> str:
    """'Chihkan Tower (Tainan)' -> 'Chihkan Tower'."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()


def pick_landmarks(pages: list[dict], box: dict, city: str, n: int = N_LANDMARKS, skip: set[str] | frozenset = frozenset()) -> list[dict]:
    """pages: {pageid, title, lat, lng, description, length, local}. Keep real places inside the box, one per
    name, the n longest articles. `skip`: lower-case names and titles left out (the manifest's `exclude`, the includes)."""
    seen: set[str] = {x.lower() for x in skip}
    out = []
    if n <= 0:
        return out
    for p in sorted(pages, key=lambda p: (-p.get("length", 0), p["title"])):
        name = clean_name(p["title"])
        if (name.lower() in seen or p["title"].lower() in seen or not in_box(p["lat"], p["lng"], box)
                or not is_place(p["title"], p.get("description", ""), city)):
            continue
        seen.add(name.lower())
        out.append(p)
        if len(out) >= n:
            break
    return out


def landmark_row(p: dict, neighborhood: str) -> dict:
    aliases = [a for a in dict.fromkeys([p["title"] if clean_name(p["title"]) != p["title"] else "", p.get("local", "")]) if a]
    return {"name": clean_name(p["title"]), "lat": round(p["lat"], 5), "lng": round(p["lng"], 5),
            "neighborhood": neighborhood, "indoor": is_indoor(p["title"], p.get("description", "")), "aliases": aliases}


def include_entries(entry: dict) -> list[dict]:
    """The manifest's `include`, normalised: a string is a Wikipedia title; an object needs `wiki`, `query` or `name`."""
    out = []
    for x in entry.get("include", []):
        d = {"wiki": x} if isinstance(x, str) else dict(x)
        if not (d.get("wiki") or d.get("query") or d.get("name")):
            raise ValueError(f"include entry needs wiki, query or name: {x!r}")
        out.append(d)
    return out


def include_row(d: dict, wiki: dict, lat: float, lng: float, neighborhood: str) -> dict:
    """One hand-picked landmark. `wiki`: what Wikipedia knows about d['wiki'] ({} when there is no article)."""
    title = wiki.get("title") or d.get("wiki") or ""
    name = d.get("name") or (clean_name(title) if title else d.get("query", ""))
    local = d.get("local") or clean_name(wiki.get("local", ""))  # '日枝神社 (千代田区)' -> '日枝神社'
    aliases = [a for a in dict.fromkeys([title if title and title != name else "", *d.get("aliases", []), local])
               if a and a != name]
    indoor = d["indoor"] if "indoor" in d else is_indoor(title or name, wiki.get("description", ""))
    return {"name": name, "lat": round(lat, 5), "lng": round(lng, 5), "neighborhood": neighborhood, "indoor": bool(indoor),
            "aliases": aliases}


def city_json(entry: dict, center: dict, box: dict, landmarks: list[dict], today: str) -> dict:
    extra = {k: entry[k] for k in ("language", "guide") if entry.get(k)}  # phrase help + local notes (DECISIONS #100)
    return {"city": entry["name"], "country": entry["country"], "timezone": entry["timezone"], "label": entry["name"],
            "region": entry["region"], **extra, "center": center, "viewbox": box,
            "note": (f"Generated by scripts/build_city.py on {today} from the manifest "
                     f"({'hand-picked places' if entry.get('include') else 'Wikipedia nearby search'}, map lookup); check by hand."),
            "landmarks": landmarks}


# ---- network (one httpx.Client, so tests can pass a fake transport) -----------------------------------
def _get_json(c: httpx.Client, url: str, params: dict, pause: float, tries: int = 3) -> dict | None:
    """GET with a polite retry: Photon answers a burst with an error page, not JSON."""
    for i in range(tries):
        r = c.get(url, params=params)
        if r.status_code == 200:
            try:
                return r.json()
            except ValueError:
                pass
        time.sleep(pause * 50 * (i + 1))
    return None


def fetch_titles(c: httpx.Client, titles: list[str], lang: str, pause: float = 0.1) -> dict[str, dict]:
    """Wikipedia facts for hand-picked titles: {asked title: {title, lat, lng, description, length, local}}.
    Redirects are followed; coordinates may be the article's secondary ones; a missing article maps to {}."""
    out: dict[str, dict] = {}
    for i in range(0, len(titles), 50):
        batch = titles[i:i + 50]
        r = c.get(WIKI_API, params={"action": "query", "titles": "|".join(batch), "redirects": 1, "coprimary": "all", "colimit": "max",
                                    "prop": "coordinates|info|description|langlinks", "lllang": lang, "lllimit": "max",
                                    "format": "json", "formatversion": 2})
        r.raise_for_status()
        q = r.json()["query"]
        moved = {x["from"]: x["to"] for x in q.get("normalized", [])}
        moved.update({x["from"]: x["to"] for x in q.get("redirects", [])})
        pages = {p["title"]: p for p in q.get("pages", []) if not p.get("missing")}
        for t in batch:
            target = moved.get(moved.get(t, t), moved.get(t, t))
            p = pages.get(target)
            if not p:
                out[t] = {}
                continue
            co = (p.get("coordinates") or [{}])[0]
            out[t] = {"title": p["title"], "lat": co.get("lat"), "lng": co.get("lon"), "description": p.get("description", ""),
                      "length": p.get("length", 0), "local": (p.get("langlinks") or [{}])[0].get("title", "")}
        time.sleep(pause)
    return out


def fetch_place(c: httpx.Client, query: str, box: dict, pause: float = 0.1) -> tuple[float, float] | None:
    """A map search for a hand-picked place that Wikipedia has no coordinates for, limited to the city's box."""
    j = _get_json(c, f"{PHOTON}/api/", {"q": query, "limit": 3, "lang": "en",
                                        "bbox": f"{box['west']},{box['south']},{box['east']},{box['north']}"}, pause)
    for f in (j or {}).get("features", []):
        lng, lat = f["geometry"]["coordinates"]
        if in_box(lat, lng, box):
            return lat, lng
    return None


def fetch_center(c: httpx.Client, entry: dict) -> dict:
    if entry.get("center"):
        return dict(entry["center"])
    r = c.get(f"{PHOTON}/api/", params={"q": f"{entry['name']}, {entry['country']}", "limit": 1, "osm_tag": "place",
                                         "lang": "en"})
    r.raise_for_status()
    lng, lat = r.json()["features"][0]["geometry"]["coordinates"]
    return {"lat": round(lat, 4), "lng": round(lng, 4)}


def fetch_nearby(c: httpx.Client, points: list[tuple[float, float]], pause: float = 0.1) -> dict[int, dict]:
    pages: dict[int, dict] = {}
    for lat, lng in points:
        r = c.get(WIKI_API, params={"action": "query", "list": "geosearch", "gscoord": f"{lat}|{lng}",
                                    "gsradius": QUERY_RADIUS_M, "gslimit": 500, "format": "json"})
        r.raise_for_status()
        for g in r.json()["query"]["geosearch"]:
            pages.setdefault(g["pageid"], {"pageid": g["pageid"], "title": g["title"], "lat": g["lat"], "lng": g["lon"]})
        time.sleep(pause)
    return pages


def fetch_details(c: httpx.Client, pages: dict[int, dict], lang: str, pause: float = 0.1) -> None:
    """Article length, short description and the local-language title, 50 pages per request."""
    ids = list(pages)
    for i in range(0, len(ids), 50):
        batch = ids[i:i + 50]
        r = c.get(WIKI_API, params={"action": "query", "pageids": "|".join(map(str, batch)), "prop": "info|description|langlinks",
                                    "lllang": lang, "lllimit": "max", "format": "json", "formatversion": 2})
        r.raise_for_status()
        for p in r.json()["query"]["pages"]:
            d = pages.get(p["pageid"])
            if d is not None:
                d["length"] = p.get("length", 0)
                d["description"] = p.get("description", "")
                d["local"] = (p.get("langlinks") or [{}])[0].get("title", "")
        time.sleep(pause)


def fetch_neighborhood(c: httpx.Client, lat: float, lng: float, pause: float = 0.1) -> str:
    j = _get_json(c, f"{PHOTON}/reverse", {"lat": lat, "lon": lng, "lang": "en"}, pause)
    if not j or not j.get("features"):
        return ""
    props = j["features"][0]["properties"]
    return props.get("district") or props.get("locality") or props.get("county") or ""


def landmark_titles(lm: dict) -> list[str]:
    """Wikipedia titles to try for a landmark's photo: its name, then its Latin-script aliases (a hand-picked place
    keeps its article title as an alias when the shown name differs, e.g. Ameyoko -> Ameya-Yokochō)."""
    return list(dict.fromkeys([lm["name"], *[a for a in lm.get("aliases", []) if re.search(r"[A-Za-z]", a)]]))


def fetch_photos(c: httpx.Client, titles: list[str], box: dict, city_label: str, pause: float = 0.1) -> dict[str, dict]:
    """{title: photo} for the titles whose article is in the city and has a free lead image with a known licence."""
    pages: dict[str, dict] = {}
    for i in range(0, len(titles), photos.BATCH):
        batch = titles[i:i + photos.BATCH]
        j = _get_json(c, WIKI_API, {**photos.pageimages_params(batch), "format": "json", "formatversion": 2}, pause)
        pages.update(photos.parse_pageimages(j or {}, batch))
        time.sleep(pause)
    pages = {t: p for t, p in pages.items() if photos.in_city(p, box, city_label)}
    files = list(dict.fromkeys(p["file"] for p in pages.values()))
    info: dict[str, dict] = {}
    for i in range(0, len(files), photos.BATCH):
        j = _get_json(c, WIKI_API, {**photos.imageinfo_params(files[i:i + photos.BATCH]), "format": "json",
                                    "formatversion": 2}, pause)
        info.update(photos.parse_imageinfo(j or {}))
        time.sleep(pause)
    out = {}
    for t, p in pages.items():
        ph = photos.make_photo(p, info.get(p["file"]))
        if ph:
            out[t] = ph
    return out


def add_photos(data: dict, c: httpx.Client, pause: float = 0.1) -> int:
    """Give every landmark of a city file the photo of its Wikipedia article, in place (a landmark without one loses
    an old photo). Returns how many landmarks have a photo."""
    lms = data["landmarks"]
    titles = list(dict.fromkeys(t for lm in lms for t in landmark_titles(lm)))
    found = fetch_photos(c, titles, data["viewbox"], data.get("label") or data.get("city", ""), pause)
    n = 0
    for lm in lms:
        ph = next((found[t] for t in landmark_titles(lm) if t in found), None)
        if ph:
            lm["photo"] = ph
            n += 1
        else:
            lm.pop("photo", None)
    return n


def build_includes(entry: dict, c: httpx.Client, box: dict, pause: float = 0.1) -> list[dict]:
    """The hand-picked landmarks, in manifest order. A place found nowhere inside the box is reported and skipped."""
    includes = include_entries(entry)
    wiki = fetch_titles(c, [d["wiki"] for d in includes if d.get("wiki")], entry["lang"], pause)
    rows = []
    for d in includes:
        w = wiki.get(d.get("wiki", ""), {})
        lat, lng = (d["lat"], d["lng"]) if "lat" in d and "lng" in d else (w.get("lat"), w.get("lng"))  # hand-checked wins
        if lat is None or lng is None or not in_box(lat, lng, box):
            found = fetch_place(c, d.get("query") or d.get("name") or clean_name(w.get("title") or d.get("wiki", "")), box, pause)
            time.sleep(pause * 12)  # Photon: about one request a second
            if not found:
                print(f"  ! not found inside the box, skipped: {d}", file=sys.stderr)
                continue
            lat, lng = found
        rows.append(include_row(d, w, lat, lng, fetch_neighborhood(c, lat, lng, pause)))
        time.sleep(pause * 12)
    return rows


def build(entry: dict, c: httpx.Client, today: str, pause: float = 0.1) -> dict:
    center = fetch_center(c, entry)
    box = box_from_center(center["lat"], center["lng"], entry["radius_km"])
    rows = build_includes(entry, c, box, pause) if entry.get("include") else []
    n_auto = entry.get("auto_picks", 0 if entry.get("include") else N_LANDMARKS)
    if n_auto > 0:
        pages = fetch_nearby(c, grid_points(box), pause)
        fetch_details(c, pages, entry["lang"], pause)
        skip = {r["name"] for r in rows} | {a for r in rows for a in r["aliases"]} | set(entry.get("exclude", []))
        for p in pick_landmarks(list(pages.values()), box, entry["name"], n_auto, skip):
            rows.append(landmark_row(p, fetch_neighborhood(c, p["lat"], p["lng"], pause)))
            time.sleep(pause * 3)
    data = city_json(entry, center, box, rows, today)
    add_photos(data, c, pause)
    return data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("keys", nargs="*", help="city keys from backend/scripts/cities.json")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="print the landmarks, write nothing")
    ap.add_argument("--photos", action="store_true",
                    help="only add or refresh the landmark photos of existing city files (any city file, hand-written too)")
    args = ap.parse_args(argv)
    from app import config  # the User-Agent with contact details lives in backend/.env

    headers = {"User-Agent": config.get_settings().nominatim_user_agent}
    out_dir = config.REPO_DIR / "data" / "cities"
    if args.photos:
        existing = config.list_cities(config.REPO_DIR / "data")
        keys = existing if args.all else args.keys
        if not keys or [k for k in keys if k not in existing]:
            ap.error(f"unknown or no city files {keys}; known: {existing}")
        with httpx.Client(headers=headers, timeout=30.0) as c:
            for k in keys:
                path = out_dir / f"{k}.json"
                data = json.loads(path.read_text(encoding="utf-8"))
                n = add_photos(data, c)
                missing = [lm["name"] for lm in data["landmarks"] if "photo" not in lm]
                print(f"{k}: {n}/{len(data['landmarks'])} landmarks have a photo; none for: {', '.join(missing)}")
                if not args.dry_run:
                    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return 0

    manifest = {e["key"]: e for e in json.loads(MANIFEST.read_text(encoding="utf-8"))["cities"]}
    keys = list(manifest) if args.all else args.keys
    unknown = [k for k in keys if k not in manifest]
    if not keys or unknown:
        ap.error(f"unknown or no city keys {unknown}; known: {sorted(manifest)}")
    with httpx.Client(headers=headers, timeout=30.0) as c:
        for k in keys:
            data = build(manifest[k], c, date.today().isoformat())
            names = [lm["name"] for lm in data["landmarks"]]
            print(f"{k}: centre {data['center']}, {len(names)} landmarks: {', '.join(names)}")
            if not args.dry_run:
                (out_dir / f"{k}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
