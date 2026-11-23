"""Trophies: YouVersion-style badges with bronze / silver / gold tiers (DECISIONS #124).

Pure code, derived from the state (stamps and step photos), so replay rebuilds them and no event is needed. Trophies
belong to the traveller: every trip and city counts. `earned_at[k]` is the time of the item that crossed tier k.
Not a learning signal: no learner reads them.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Callable
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from . import config
from .util import normalise_place

TIER_NAMES = ("Bronze", "Silver", "Gold")
SPEED_MINUTES = 30


class Trophy(BaseModel):
    id: str
    name: str
    icon: str  # a lucide icon name, chosen here (never by the AI)
    description: str
    unit: str  # "missions", "photos", ...
    tiers: list[int]  # bronze, silver, gold thresholds
    value: int
    level: int  # 0 = locked, 1 bronze, 2 silver, 3 gold
    next_target: int | None  # None at gold
    earned_at: list[str | None]  # per tier


# id, name, icon, description, unit, tiers
DEFS: list[tuple[str, str, str, str, str, list[int]]] = [
    ("missions", "Quest Hunter", "trophy", "Complete missions.", "missions", [1, 5, 15]),
    ("speed", "Speedrunner", "zap", f"Finish a mission in under {SPEED_MINUTES} minutes, from accept to complete.", "fast missions", [1, 3, 10]),
    ("photos", "Shutterbug", "camera", "Prove mission steps with a BeReal photo.", "photos", [5, 20, 50]),
    ("talk", "Local Tongue", "messages-square", "Complete “Speak local” missions in the city's language.", "conversations", [1, 3, 8]),
    ("explorer", "Explorer", "map", "Complete missions in different neighbourhoods.", "neighbourhoods", [3, 6, 10]),
    ("streak", "On a Roll", "flame", "Complete a mission on consecutive days.", "days in a row", [2, 3, 5]),
    ("variety", "Renaissance", "palette", "Complete missions across different kinds of interests.", "interest themes", [3, 5, 7]),
    ("stars", "Five-Star Day", "star", "Rate a mission five stars.", "five-star missions", [1, 3, 10]),
]


def _parse(t: str) -> datetime | None:
    try:
        return datetime.fromisoformat(t) if t else None
    except ValueError:
        return None


@lru_cache(maxsize=16)
def _zone(city: str) -> ZoneInfo | None:
    try:
        return ZoneInfo(config.load_city(city).get("timezone") or "UTC")
    except Exception:  # an unknown city or zone: dates in UTC
        return None


def local_day(t: datetime, city: str) -> date:
    z = _zone(city)
    return t.astimezone(z).date() if z and t.tzinfo else t.date()


def longest_run(days: set[date]) -> int:
    best = 0
    for d in days:
        if d - timedelta(days=1) not in days:  # the start of a run
            n = 1
            while d + timedelta(days=n) in days:
                n += 1
            best = max(best, n)
    return best


def compute(stamps: list, proofs: list, theme_of: Callable[[str | None], str]) -> list[Trophy]:
    """stamps: Stamp list; proofs: SubquestProof list (all trips); theme_of(bubble_id) -> theme id."""
    items: list[tuple[datetime, str, object]] = []
    for s in stamps:
        t = _parse(s.completed_at)
        if t:
            items.append((t, "stamp", s))
    for p in proofs:
        t = _parse(p.taken_at)
        if t:
            items.append((t, "proof", p))
    items.sort(key=lambda x: (x[0].timestamp() if x[0].tzinfo else x[0].replace(tzinfo=None).timestamp(), x[1]))

    counts = {k: 0 for k, *_ in DEFS}
    hoods: set[str] = set()
    themes: set[str] = set()
    days: set[date] = set()
    earned: dict[str, list[str | None]] = {k: [None, None, None] for k, *_ in DEFS}
    tiers = {k: tr for k, _, _, _, _, tr in DEFS}

    for t, kind, x in items:
        if kind == "proof":
            counts["photos"] += 1
        else:
            counts["missions"] += 1
            st = _parse(x.started_at)  # type: ignore[attr-defined]
            if st and 0 <= (t - st).total_seconds() < SPEED_MINUTES * 60:
                counts["speed"] += 1
            if x.talk:  # type: ignore[attr-defined]
                counts["talk"] += 1
            if x.stars == 5:  # type: ignore[attr-defined]
                counts["stars"] += 1
            hood = normalise_place(x.neighborhood or "")  # type: ignore[attr-defined]
            if hood:
                hoods.add(hood)
            th = theme_of(x.primary_bubble_id)  # type: ignore[attr-defined]
            if th:
                themes.add(th)
            days.add(local_day(t, x.city))  # type: ignore[attr-defined]
            counts["explorer"], counts["variety"], counts["streak"] = len(hoods), len(themes), longest_run(days)
        for k, tr in tiers.items():
            for i, need in enumerate(tr):
                if earned[k][i] is None and counts[k] >= need:
                    earned[k][i] = t.isoformat()

    out = []
    for k, name, icon, desc, unit, tr in DEFS:
        v = counts[k]
        level = sum(1 for need in tr if v >= need)
        out.append(Trophy(id=k, name=name, icon=icon, description=desc, unit=unit, tiers=list(tr), value=v, level=level,
                          next_target=tr[level] if level < 3 else None, earned_at=earned[k]))
    return out


def for_state(state) -> list[Trophy]:
    bubbles = state.trip.bubbles  # one interest set per traveller (DECISIONS #95)

    def theme_of(bid: str | None) -> str:
        b = bubbles.get(bid) if bid else None
        return b.theme if b and b.theme else ""

    proofs = [p for t in state.trips.values() for p in t.proofs]
    return compute(state.profile.stamps, proofs, theme_of)
