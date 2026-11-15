"""Small pure helpers shared by several modules."""
from __future__ import annotations

import re
import unicodedata


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def _strip_accents(s: str) -> str:
    """Remove accents but keep other scripts (Chinese, Japanese, ...): 'Cafés' -> 'Cafes', '夜市' stays '夜市'."""
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def slugify(name: str) -> str:
    """'Quiet Cafés' -> 'quiet_cafes', '夜市' -> '夜市'. Never empty. Unicode letters are kept so that tags in other
    languages do not all collapse into the same id."""
    s = re.sub(r"[^\w]+", "_", _strip_accents(name).lower()).strip("_")
    return s or "x"


def bubble_id(name: str) -> str:
    return f"b_{slugify(name)}"


def normalise_place(q: str) -> str:
    """Normalised place_query used for seen_places and geocoding cache keys."""
    s = re.sub(r"[^a-z0-9 ]+", " ", _ascii(q).lower())
    return re.sub(r"\s+", " ", s).strip()


def make_quest_id(title: str, place_query: str) -> str:
    """Deterministic quest id from title + place."""
    import hashlib

    h = hashlib.sha1(f"{normalise_place(title)}|{normalise_place(place_query)}".encode()).hexdigest()[:10]
    return f"q_{h}"
