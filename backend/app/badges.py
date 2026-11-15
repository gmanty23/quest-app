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


# ---- themes: a fixed list owned by code (colours are a lookup). The LLM may only pick from it (DECISIONS #61) ----
THEMES: list[dict] = [
    {"id": "food", "label": "Food & Drink", "color": "#b45309"},
    {"id": "culture", "label": "Culture & History", "color": "#7c2d12"},
    {"id": "nature", "label": "Nature & Outdoors", "color": "#166534"},
    {"id": "nightlife", "label": "Nightlife & Social", "color": "#4c3a8a"},
    {"id": "shopping", "label": "Shopping & Crafts", "color": "#be185d"},
    {"id": "wellness", "label": "Wellness & Relax", "color": "#0e7490"},
    {"id": "city", "label": "City & Architecture", "color": "#1d4ed8"},
    {"id": "other", "label": "Other", "color": "#78716c"},
]
THEME_IDS = tuple(t["id"] for t in THEMES)
THEME_COLOR = {t["id"]: t["color"] for t in THEMES}

# keyword fallback (mock mode, LLM failure, seed bubbles); the first matching rule wins, whole words only
THEME_RULES: list[tuple[str, str]] = [
    ("nightlife", r"\b(night|nightlife|bars?|clubs?|karaoke|pubs?|live music|music|jazz|concerts?|beers?|wines?|cocktails?|sake|arcades?|games?|gaming|social)\b"),
    ("food", r"\b(food|foods|snacks?|dumplings?|noodles?|eats?|desserts?|gelato|ramen|dining|cafes?|café|cafés|coffee|tea|bubble tea|boba|bakery|bakeries|baking|restaurants?|brunch|street food|cooking|culinary|hotpot|bbq|seafood|vegetarian|vegan)\b"),
    ("wellness", r"\b(hot springs?|onsen|spa|baths?|relax\w*|yoga|massage|wellness|quiet|meditation|tai chi|retreats?|sauna|medicine|herbal|acupuncture)\b"),
    ("shopping", r"\b(markets?|crafts?|vendors?|shop\w*|fashion|souvenirs?|boutiques?|artisans?|leather|vintage|thrift|antiques?|flea)\b"),
    ("culture", r"\b(temples?|shrines?|museums?|arts?|galler(y|ies)|histor\w*|heritage|memorials?|colonial|religio\w*|spiritual|theat\w*|renaissance|culture|cultural|traditions?|folk|festivals?|photograph\w*|calligraph\w*|books?|bookstores?|bookshops?|librar\w*|anime|manga|comics?|movies?|films?|cinemas?|opera|dance|poetry|languages?)\b"),
    ("nature", r"\b(hik\w*|trails?|mountains?|outdoors?|nature|parks?|gardens?|walks?|walking|strolls?|scenic|zoo|animals?|wildlife|beach\w*|sports?|soccer|football|baseball|basketball|cycling|biking|running|swimming|sunrises?|sunsets?|lakes?|rivers?|caves?)\b"),
    ("city", r"\b(architecture|skyline|views?|rooftops?|bridges?|squares?|streets?|neighbou?rhoods?|urban|towers?)\b"),
]


def theme_for(name: str) -> str:
    """Deterministic theme id for a bubble name (keyword lookup). Anything unmatched is 'other'."""
    low = re.sub(r"^b_", "", name.lower()).replace("_", " ")
    for theme, pattern in THEME_RULES:
        if re.search(pattern, low):
            return theme
    return "other"


def style_for(name: str) -> dict:
    """{'icon', 'color'} for a bubble name (also accepts an id like 'b_night_markets')."""
    low = re.sub(r"^b_", "", name.lower()).replace("_", " ")
    for icon, color, pattern in RULES:
        if re.search(pattern, low):
            return {"icon": icon, "color": color}
    return dict(DEFAULT)
