"""Explicit user controls (deterministic, NOT learning). SKELETON_SPEC §5 + DECISIONS #41/#42/#56.

Bubbles live on the Trip (each trip owns its set). All functions mutate the given Trip in place.
"""
from __future__ import annotations

from . import config
from .models import Bubble, Trip
from .util import bubble_id


def keep(trip: Trip, bid: str) -> None:
    """Keep a suggested bubble: active, theta >= KEEP_FLOOR."""
    b = trip.bubbles[bid]
    b.status = "active"
    b.theta = max(b.theta, config.KEEP_FLOOR)


def restore(trip: Trip, bid: str) -> None:
    """Restore an avoided bubble: active, theta = RESTORE_THETA, d = 0."""
    b = trip.bubbles[bid]
    b.status = "active"
    b.theta = config.RESTORE_THETA
    b.d = 0


def retype(trip: Trip, bid: str) -> None:
    """The user typed an existing bubble again: theta = max(theta, 0.80); avoided -> active, d = 0."""
    b = trip.bubbles[bid]
    was_avoided = b.status == "avoided"
    b.theta = max(b.theta, config.RETYPED_FLOOR)
    b.status = "active"  # typing a suggested bubble is an explicit statement too
    if was_avoided:
        b.d = 0


def add_alias(trip: Trip, bid: str, alias: str | None) -> None:
    """Remember another name for a bubble (a merged synonym). The original name stays."""
    b = trip.bubbles.get(bid)
    if b is None or not alias:
        return
    a = alias.strip()
    if a and bubble_id(a) != b.id and a.lower() not in (x.lower() for x in b.aliases):
        b.aliases.append(a)


def drop(trip: Trip, bid: str) -> Bubble | None:
    """Remove a bubble from THIS trip. No negative meaning: it is not 'avoided', not a signal, just forgotten here.
    The slug is remembered in trip.dropped so nothing re-suggests it in this trip. Returns the removed bubble."""
    b = trip.bubbles.pop(bid, None)
    if b is not None and bid not in trip.dropped:
        trip.dropped.append(bid)
    return b


def undrop(trip: Trip, bubble: Bubble) -> None:
    """Inverse of drop (used by tests / tooling; the app undoes a drop by replay)."""
    trip.bubbles[bubble.id] = bubble
    if bubble.id in trip.dropped:
        trip.dropped.remove(bubble.id)


def copy_bubbles(src: Trip) -> dict[str, Bubble]:
    """'Load interests from another trip': keep status, theta, origin, theme and aliases (what you liked),
    reset v = 1 and d = 0 (a prior with fresh uncertainty, not proof). DECISIONS #57."""
    out: dict[str, Bubble] = {}
    for b in src.bubbles.values():
        c = b.model_copy(deep=True)
        c.v, c.d, c.created_at = 1.0, 0, ""
        out[c.id] = c
    return out


def new_typed(name: str, now: str = "") -> Bubble:
    """A bubble typed by the user in Trip DNA: active, theta 0.8."""
    return Bubble(id=bubble_id(name), name=name.strip(), theta=config.INIT_THETA_USER, status="active",
                  origin="user_explicit", created_at=now)


def new_user_avoided(name: str, now: str = "") -> Bubble:
    """A negative interest typed by the user ('Avoid Tourist Traps'): avoided, user_explicit (#42)."""
    return Bubble(id=bubble_id(name), name=name.strip(), theta=-1.0, status="avoided",
                  origin="user_explicit", created_at=now)


def new_suggested(name: str, origin: str = "ai_inferred", now: str = "") -> Bubble:
    """A bubble from a passport note, Field Notes, the suggester or a wildcard: suggested, theta 0."""
    return Bubble(id=bubble_id(name), name=name.strip(), theta=config.INIT_THETA_AI, status="suggested",
                  origin=origin, created_at=now)  # type: ignore[arg-type]


def top3_ids(trip: Trip) -> list[str]:
    """Top-3 ACTIVE bubbles by theta (ties: higher v, then name). Used for archetype drift."""
    act = [b for b in trip.bubbles.values() if b.status == "active"]
    act.sort(key=lambda b: (-b.theta, -b.v, b.name))
    return [b.id for b in act[: config.K_FAV]]


def archetype_drift(before: list[str], after: list[str]) -> bool:
    """True when the SET of top-3 active bubbles changed."""
    return set(before) != set(after)
