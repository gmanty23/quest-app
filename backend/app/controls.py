"""Explicit user controls (deterministic, NOT learning). SKELETON_SPEC §5 + DECISIONS #41/#42.

All functions mutate the given Profile/Trip in place and return nothing unless stated.
"""
from __future__ import annotations

from . import config
from .models import Bubble, Profile, Trip
from .util import bubble_id


def keep(profile: Profile, bid: str) -> None:
    """Keep a suggested bubble: active, theta >= KEEP_FLOOR."""
    b = profile.bubbles[bid]
    b.status = "active"
    b.theta = max(b.theta, config.KEEP_FLOOR)


def restore(profile: Profile, bid: str) -> None:
    """Restore an avoided bubble: active, theta = RESTORE_THETA, d = 0."""
    b = profile.bubbles[bid]
    b.status = "active"
    b.theta = config.RESTORE_THETA
    b.d = 0


def mute(trip: Trip, bid: str) -> None:
    """Mute for this trip only."""
    if bid in trip.enabled_bubble_ids:
        trip.enabled_bubble_ids.remove(bid)


def unmute(trip: Trip, bid: str) -> None:
    if bid not in trip.enabled_bubble_ids:
        trip.enabled_bubble_ids.append(bid)


def retype(profile: Profile, bid: str) -> None:
    """The user typed an existing bubble again: theta = max(theta, 0.80); avoided -> active, d = 0."""
    b = profile.bubbles[bid]
    was_avoided = b.status == "avoided"
    b.theta = max(b.theta, config.RETYPED_FLOOR)
    b.status = "active"  # typing a suggested bubble is an explicit statement too
    if was_avoided:
        b.d = 0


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


def top3_ids(profile: Profile) -> list[str]:
    """Top-3 ACTIVE bubbles by theta (ties: higher v, then name). Used for archetype drift."""
    act = [b for b in profile.bubbles.values() if b.status == "active"]
    act.sort(key=lambda b: (-b.theta, -b.v, b.name))
    return [b.id for b in act[: config.K_FAV]]


def archetype_drift(before: list[str], after: list[str]) -> bool:
    """True when the SET of top-3 active bubbles changed."""
    return set(before) != set(after)
