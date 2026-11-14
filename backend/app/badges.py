"""Stamp / chip design lookup (code, never the LLM; DECISIONS #31): bubble name -> (icon name, colour).

The frontend maps `icon` to a lucide component (frontend/src/lib/icons.ts); the test suite checks both lists agree.
"""
from __future__ import annotations

import re

ICONS = ("moon", "utensils", "store", "landmark", "coffee", "footprints", "palette", "mountain", "binoculars",
         "bath", "shopping-bag", "paw-print", "book-open", "history", "compass")
DEFAULT = {"icon": "compass", "color": "#c2410c"}

# ordered: the first matching rule wins. Regexes match WHOLE words (so "teams" never matches "tea").
RULES: list[tuple[str, str, str]] = [
    ("moon", "#4c3a8a", r"\bnight\b"),
    ("utensils", "#b45309", r"\b(food|snacks?|dumplings?|noodles?|eats?|desserts?|gelato|ramen|dining)\b"),
    ("store", "#a16207", r"\b(markets?|crafts?|vendors?)\b"),
    ("landmark", "#9a3412", r"\b(temples?|shrines?|religio\w*|spiritual)\b"),
    ("coffee", "#78350f", r"\b(cafes?|café|cafés|coffee|tea)\b"),
    ("bath", "#0e7490", r"\b(hot springs?|onsen|spa|baths?)\b"),
    ("mountain", "#166534", r"\b(hik\w*|trails?|mountains?|outdoors?|nature)\b"),
    ("footprints", "#15803d", r"\b(walks?|walking|strolls?|scenic|parks?|gardens?)\b"),
    ("palette", "#a21caf", r"\b(museums?|arts?|galler(y|ies))\b"),
    ("history", "#7c2d12", r"\b(histor\w*|heritage|memorials?|architecture|colonial)\b"),
    ("binoculars", "#1d4ed8", r"\b(views?|skyline|rooftops?)\b"),
    ("shopping-bag", "#be185d", r"\b(shop\w*|fashion|youth|street style)\b"),
    ("paw-print", "#4d7c0f", r"\b(zoo|animals?|wildlife|pandas?)\b"),
    ("book-open", "#0f766e", r"\b(books?|librar\w*|literature)\b"),
]


def style_for(name: str) -> dict:
    """{'icon', 'color'} for a bubble name (also accepts an id like 'b_night_markets')."""
    low = re.sub(r"^b_", "", name.lower()).replace("_", " ")
    for icon, color, pattern in RULES:
        if re.search(pattern, low):
            return {"icon": icon, "color": color}
    return dict(DEFAULT)
