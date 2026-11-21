"""A free photo of a place, with its credit, from Wikipedia + Wikimedia Commons (DECISIONS #101).

Two requests per batch of titles, both to the Wikipedia API:
  1. `prop=pageimages`: the article's lead image (free images only, the API default) and a ~640 px thumbnail;
  2. `prop=imageinfo` + `extmetadata` on those files: the Commons file page, the author and the licence.
Only photographs are kept (no logos, maps or drawings), and only from an article about a place in the city.
Code chooses the photo; the AI never does. Used by `scripts/build_city.py` (photos stored in the city files) and by
`research.Research.photo` (real mode, a place that is not a landmark). Pure helpers here; the callers do the HTTP.
"""
from __future__ import annotations

import html
import re

THUMB_PX = 640
BATCH = 50


def pageimages_params(titles: list[str]) -> dict:
    """Lead image + where the article is (to reject a namesake in another city, e.g. Kyoto's Atago Shrine)."""
    return {"action": "query", "titles": "|".join(titles), "redirects": "1", "prop": "pageimages|coordinates|description",
            "piprop": "thumbnail|name", "pithumbsize": str(THUMB_PX), "pilicense": "free", "coprimary": "all",
            "colimit": "max"}


NOT_PHOTO = re.compile(r"(logo|map|locator|location|flag|seal|emblem|coat[_ ]of[_ ]arms|diagram|plan|sign)", re.I)


def is_photo(file: str) -> bool:
    """A lead image that is a photograph, not a logo, a map or a drawing (Taipei 101's lead image is its logo)."""
    stem, _, ext = file.rpartition(".")
    return ext.lower() in ("jpg", "jpeg", "webp", "tif", "tiff") and not NOT_PHOTO.search(stem)  # PNGs are mostly logos


def _moved(q: dict) -> dict[str, str]:
    moved = {x["from"]: x["to"] for x in q.get("normalized", [])}
    for x in q.get("redirects", []):
        moved[x["from"]] = x["to"]
    return moved


def parse_pageimages(j: dict, asked: list[str]) -> dict[str, dict]:
    """{asked title: {"article", "thumb", "file", "lat", "lng", "description"}} for articles with a free lead image."""
    q = j.get("query", {})
    moved = _moved(q)
    pages = {p["title"]: p for p in q.get("pages", []) if not p.get("missing")}
    out = {}
    for t in asked:
        target = moved.get(moved.get(t, t), moved.get(t, t))
        p = pages.get(target)
        if p and p.get("thumbnail", {}).get("source") and p.get("pageimage") and is_photo(p["pageimage"]):
            co = (p.get("coordinates") or [{}])[0]
            out[t] = {"article": p["title"], "thumb": p["thumbnail"]["source"], "file": p["pageimage"],
                      "lat": co.get("lat"), "lng": co.get("lon"), "description": p.get("description", "")}
    return out


def in_city(page: dict, box: dict | None, city_label: str) -> bool:
    """Is this article about a place in the city? Its coordinates inside the city's box; with no coordinates, a
    description that names the city ("Art museum in Tokyo, Japan")."""
    if page.get("lat") is not None and page.get("lng") is not None and box:
        return box["south"] <= page["lat"] <= box["north"] and box["west"] <= page["lng"] <= box["east"]
    return bool(city_label) and city_label.lower() in f"{page.get('description', '')} {page.get('article', '')}".lower()


def imageinfo_params(files: list[str]) -> dict:
    return {"action": "query", "titles": "|".join(f"File:{f}" for f in files), "prop": "imageinfo",
            "iiprop": "extmetadata|url", "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl"}


def strip_html(s: str) -> str:
    """Commons' Artist field is HTML ('<a href=...>Name</a>'): keep the plain text."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse_imageinfo(j: dict) -> dict[str, dict]:
    """{file name as in pageimages (underscores): {"page_url", "artist", "license", "license_url"}}."""
    q = j.get("query", {})
    out = {}
    for p in q.get("pages", []):
        info = (p.get("imageinfo") or [{}])[0]
        if not info.get("descriptionurl"):
            continue
        meta = info.get("extmetadata", {})
        name = p["title"].split(":", 1)[1].replace(" ", "_")
        out[name] = {"page_url": info["descriptionurl"], "artist": strip_html(meta.get("Artist", {}).get("value", "")),
                     "license": strip_html(meta.get("LicenseShortName", {}).get("value", "")),
                     "license_url": meta.get("LicenseUrl", {}).get("value", "")}
    return out


def make_photo(page: dict, info: dict | None) -> dict | None:
    """The stored photo (models.PlacePhoto fields), or None when the credit could not be found: no credit, no photo."""
    if not info or not info.get("license"):
        return None
    return {"url": page["thumb"].split("?", 1)[0],  # without tracking parameters
            "page_url": info["page_url"], "artist": info["artist"] or "unknown author",
            "license": info["license"], "license_url": info["license_url"], "article": page["article"]}
