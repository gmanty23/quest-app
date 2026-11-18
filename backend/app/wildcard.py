"""The wildcard card (Phase 2 P3): one card per board that tests a BRAND-NEW interest, the same for every learner.

Everything here is deterministic code. The LLM only writes the two wildcard quests (`quest_batch` asks for them);
code picks the target themes, rejects tags the traveller already has / avoids / dropped, and picks the card.

EXTENSION POINT for teammates: `wildcard_ideas()` returns starting ideas that are injected into the prompt. Today it
returns [] (the model uses its own knowledge). A discovery list or a web search plugs in there, nowhere else.
"""
from __future__ import annotations

import numpy as np

from . import badges
from .models import Candidate, Card, Trip
from .similarity import is_same
from .util import bubble_id

WILDCARD_THEMES_PER_BOARD = 2
RECENT_WILDCARDS = 6  # themes of the last N wildcard cards shown are avoided when rotating


def wildcard_ideas(trip: Trip, city: str, rng: np.random.Generator) -> list[str]:
    """EXTENSION POINT: short idea strings (e.g. "Puppet theatre at Lin Liu-Hsin Museum") to inspire the 2 wildcards.

    Return [] to let the model use its own knowledge (the default). A teammate can plug a curated discovery list or a
    web search in here; keep it deterministic given `rng` so boards stay reproducible."""
    return []


def known_names(trip: Trip) -> list[str]:
    """Every interest name a wildcard must not repeat: active, suggested, avoided (with aliases) and dropped slugs."""
    names = [n for b in trip.bubbles.values() for n in [b.name, *b.aliases]]
    names += [s[2:].replace("_", " ").title() for s in trip.dropped]  # "b_tea_houses" -> "Tea Houses"
    return list(dict.fromkeys(names))


def tag_conflict(tag: str | None, trip: Trip) -> str | None:
    """Why a wildcard tag is not new for this trip (None = it is new). Slug match first, then the lexical synonym test."""
    if not tag or not tag.strip():
        return "wildcard needs a new_tag"
    slug = bubble_id(tag)
    if slug in trip.bubbles or slug in trip.dropped:
        return "new_tag is not new"
    for b in trip.bubbles.values():
        if any(is_same(tag, n) for n in [b.name, *b.aliases]):
            return f"new_tag is a synonym of {b.name}"
    for s in trip.dropped:
        if is_same(tag, s[2:].replace("_", " ")):
            return "new_tag was dropped from this trip"
    return None


def target_themes(trip: Trip, recent_tags: list[str], counter: int) -> list[str]:
    """2 theme ids to aim the wildcards at: themes the trip has few bubbles in and recent wildcards did not use,
    rotated by the board counter so consecutive boards differ."""
    ids = [t for t in badges.THEME_IDS if t != "other"]
    have = {t: 0 for t in ids}
    for b in trip.bubbles.values():
        th = b.theme or badges.theme_for(b.name)
        if th in have:
            have[th] += 1
    recent = {badges.theme_for(t) for t in recent_tags[-RECENT_WILDCARDS:]}
    rot = counter % len(ids)
    order = ids[rot:] + ids[:rot]
    ranked = sorted(order, key=lambda t: (t in recent, have[t], order.index(t)))
    return ranked[:WILDCARD_THEMES_PER_BOARD]


def theme_labels(theme_ids: list[str]) -> str:
    labels = {t["id"]: t["label"] for t in badges.THEMES}
    return ", ".join(labels.get(t, t) for t in theme_ids)


def pick(survivors: list[Candidate], rng: np.random.Generator) -> Candidate | None:
    """The wildcard card's candidate: one verified wildcard chosen with the board's seeded rng (None if none survived)."""
    pool = [c for c in survivors if c.llm_role == "wildcard"]
    if not pool:
        return None
    return pool[int(rng.integers(len(pool)))]


def card(c: Candidate) -> Card:
    return Card(candidate=c, role="wildcard", p=None, u=None, why=f"Something new: {c.new_tag}")
