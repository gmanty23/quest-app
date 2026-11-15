"""Are two bubbles the SAME (synonyms) or RELATED ("because you like X you may like Y")? Deterministic fallback.

This is what mock mode uses and what runs when the LLM `bubble_relate` call fails. Precision comes first: it must never
call different things SAME (that would silently swallow a new interest). It is also the seam for a later embedding
pre-filter (DECISIONS #62): anything that returns `Verdict`s from `(tags, existing)` can replace `relate`.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .badges import theme_for

STOP = {"the", "and", "of", "a", "an", "in", "for", "to", "local", "shop", "shops", "spot", "spots", "place", "places",
        "avoid", "visit", "visits", "day", "days", "tour", "tours", "with", "my", "street"}
PHRASES = {"hot springs": "onsen", "hot spring": "onsen", "thermal baths": "onsen", "thermal bath": "onsen"}
CANON = {"coffee": "cafe", "coffeehouse": "cafe", "evening": "night", "nightly": "night", "calm": "quiet", "peaceful": "quiet",
         "tranquil": "quiet", "hiking": "hike", "trek": "hike", "trekking": "hike", "walking": "walk", "stroll": "walk",
         "strolling": "walk", "shrine": "temple", "bazaar": "market", "eat": "food", "eatery": "food", "snack": "food",
         "dumpling": "food", "historic": "history", "historical": "history", "heritage": "history", "viewpoint": "view",
         "gallery": "museum"}
SAME_JACCARD = 0.67


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def _stem(w: str) -> str:
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        w = w[:-1]
    return CANON.get(w, w)


def tokens(text: str) -> frozenset[str]:
    """Content tokens of a tag: lowercase ascii, phrase synonyms, plural stems, canonical words, no filler words."""
    low = " " + re.sub(r"[^a-z0-9 ]+", " ", _ascii(text).lower()) + " "
    for k, v in PHRASES.items():
        low = low.replace(f" {k} ", f" {v} ")
    out = {_stem(w) for w in low.split()}
    return frozenset(w for w in out if w and w not in STOP)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def is_same(a: str, b: str) -> bool:
    """Synonym / rewording of each other (conservative)."""
    ta, tb = tokens(a), tokens(b)
    return bool(ta) and (ta == tb or jaccard(ta, tb) >= SAME_JACCARD)


@dataclass
class Verdict:
    tag: str
    relation: str = "different"  # same | related | different
    same_as: str | None = None
    related_to: list[str] = field(default_factory=list)
    theme: str = "other"
    reason: str = ""

    def as_item(self) -> dict:
        return {"tag": self.tag, "relation": self.relation, "same_as": self.same_as, "related_to": list(self.related_to),
                "theme": self.theme, "reason": self.reason}


def relate(tags: list[str], existing: list[dict]) -> list[Verdict]:
    """existing = [{"id", "name", "theme"?, "aliases"?}]. One Verdict per tag, in order."""
    out: list[Verdict] = []
    for tag in tags:
        theme = theme_for(tag)
        v = Verdict(tag=tag, theme=theme)
        for e in existing:  # SAME?
            if any(is_same(tag, n) for n in [e["name"], *e.get("aliases", [])]):
                v.relation, v.same_as = "same", e["id"]
                break
        if v.relation != "same":  # RELATED? share a content word, else same (non-"other") theme
            t = tokens(tag)
            scored = []
            for e in existing:
                shared = len(t & tokens(e["name"]))
                same_theme = theme != "other" and e.get("theme", theme_for(e["name"])) == theme
                if shared or same_theme:
                    scored.append((-shared, not same_theme, e["name"], e))
            scored.sort(key=lambda x: x[:3])
            top = [x[3] for x in scored[:2]]
            if top:
                v.relation, v.related_to = "related", [e["id"] for e in top]
                v.reason = "Because you like " + " and ".join(e["name"] for e in top)
        out.append(v)
    return out
