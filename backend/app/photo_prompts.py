"""BeReal photo prompts for mission steps: the code fallback (DECISIONS #120).

The AI writes one photo idea per step with the mission (quest_details v5). When it did not (mock mode, missions written
before v5, a length mismatch) the reducer fills the gap here, from the step's wording, so replay stays pure.
Each prompt asks for the scene (back camera) and a reaction (the automatic selfie). First matching rule wins.
"""
from __future__ import annotations

import re
import unicodedata

RULES: list[tuple[tuple[str, ...], str]] = [
    (("photo", "photograph", "picture", "selfie", "shot"), "Frame the exact shot this step asks for, then your proudest photographer face"),
    (("bath", "bathe", "soak", "sento", "onsen", "hot spring"), "The entrance curtain or sign (never inside the bath!), then your relaxed face"),
    (("incense", "smoke"), "The smoke curling up, then your face mid-wish"),
    (("pray", "prayer", "bow", "clap", "omikuji", "fortune", "charm", "offering", "wish", "ema", "blessing"),
     "The charm, fortune or offering in your hand, then your hopeful face"),
    (("coffee", "tea", "matcha", "cafe", "kissaten", "latte"), "Your cup from above, then your first-sip verdict"),
    (("drink", "bar", "sake", "beer", "cocktail", "toast"), "The glass held up to the light, then your cheers face"),
    (("buy", "shop", "souvenir", "purchase", "capsule", "gachapon", "toy"), "Your find in your hand, then your I-couldn't-resist face"),
    (("eat", "try", "taste", "order", "snack", "food", "breakfast", "lunch", "dinner", "dumpling", "noodle", "bun", "cake",
      "sweet", "skewer", "sushi"), "The first bite up close, then your honest verdict face"),
    (("climb", "summit", "hike", "stairs", "hill", "trail", "peak", "mountain"), "The view from the top, then your out-of-breath grin"),
    (("boat", "ferry", "cruise", "row"), "The water from the deck, then your wind-in-the-hair face"),
    (("ride", "train", "tram", "gondola", "ropeway", "metro", "mrt"), "The view out of the window, then your commuter face"),
    (("read", "book", "browse", "plaque", "story"), "The line or sign that caught your eye, then your thinking face"),
    (("ask", "say", "talk", "chat", "greet", "tell"), "Where the chat happened (ask before photographing anyone), then your brave face"),
    (("view", "sunset", "deck", "skyline", "observation", "panorama"), "The widest view you can fit, then your wow face"),
    (("find", "spot", "look", "search", "count", "notice", "discover", "compare", "check", "choose", "pick", "see"),
     "The detail you found, up close, then your detective face"),
]
DEFAULT = "What this step looks like right now, then your reaction"


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


_COMPILED = [(re.compile(r"\b(?:" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in words) + r")(?:s|es)?\b"), text)
             for words, text in RULES]


def fallback_prompt(step: str) -> str:
    t = _norm(step)
    return next((text for rx, text in _COMPILED if rx.search(t)), DEFAULT)


def prompts_for(steps: list[str], written: list[str] | None) -> list[str]:
    """The AI's prompts when there is exactly one per step; otherwise the rule-based prompt for every step."""
    if written and len(written) == len(steps) and all(p.strip() for p in written):
        return [p.strip() for p in written]
    return [fallback_prompt(s) for s in steps]
