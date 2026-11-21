""""How far will you go?" (Phase 2 fixes, DECISIONS #82): a per-trip range in plain levels, not kilometres.

The level does three things, all in code:
1. it tells the quest writer where to look (`sentence`, the `{mobility}` prompt variable);
2. it sets the search area of the place lookup (`search_box`): the city's box, or a wider box for a day trip;
3. with "I'm near…" set, it drops quests beyond the level's radius (`radius_km`, used by `verifier.distance_filter`).
Tired / too far still cap the radius at 1 km. Without an anchor only (1) and (2) apply.
"""
from __future__ import annotations

import math

from . import config
from .models import Trip

LEVELS = ("neighbourhood", "nearby", "city", "region")  # DECISIONS #103: "street" (0.5 km) removed, "nearby" (5 km) added
LABELS = {  # shown in the UI and in drop reasons
    "neighbourhood": "My neighbourhood",
    "nearby": "Nearby areas",
    "city": "Anywhere in the city",
    "region": "Day trip",
}
LEGACY = {"street": "neighbourhood"}  # old saved levels (events, state caches) -> today's level


def legacy_level(v):
    """Map a level saved before DECISIONS #103 to today's levels; anything else is returned unchanged."""
    return LEGACY.get(v, v) if isinstance(v, str) else v


def radius_km(trip: Trip) -> tuple[float | None, str]:
    """(limit in km or None, why). The level's radius, capped at TIRED_MAX_KM when tired / too far is on."""
    km = config.MOBILITY_KM.get(trip.mobility)
    why = f"your “{LABELS[trip.mobility]}” range"
    if any(c.kind in ("tired", "too_far") for c in trip.session_constraints):
        if km is None or km > config.TIRED_MAX_KM:
            km, why = config.TIRED_MAX_KM, "tired / too far"
    return km, why


def sentence(trip: Trip, city_label: str) -> str:
    """The `{mobility}` prompt variable."""
    near = trip.anchor.label if trip.anchor else None
    km, _ = radius_km(trip)
    if km is not None and km <= config.TIRED_MAX_KM and trip.mobility != "region":  # tired / too far caps every level
        where = f"near {near}" if near else "where they are now"
        return f"Stay within a short walk (about {km:g} km) of {where}; places in the same street or block are ideal."
    if trip.mobility == "neighbourhood":
        where = f"around {near}" if near else "in the neighbourhood they are in"
        return f"Stay {where}: within about {km:g} km, walkable."
    if trip.mobility == "nearby":
        where = f"of {near}" if near else "of where they are now"
        return f"Stay within about {km:g} km {where}: nearby districts are fine, a short metro or bus ride away."
    if trip.mobility == "region":
        base = near or city_label
        return (f"A day trip is fine: anywhere within about {km:g} km of {base}, including nearby towns, mountains and the "
                f"coast outside {city_label}.")
    return f"Anywhere in {city_label}."


def _box_around(lat: float, lng: float, km: float) -> dict:
    dlat = km / 111.0
    dlng = km / (111.0 * max(0.1, math.cos(math.radians(lat))))
    return {"west": lng - dlng, "east": lng + dlng, "south": lat - dlat, "north": lat + dlat}


def search_box(trip: Trip, city: dict) -> tuple[str, dict]:
    """(name, box) for the place lookup. A day trip searches ~40 km around the anchor (or the city centre); every other
    level searches the city's own box and lets the distance filter do the rest. The name keys the geocode cache."""
    if trip.mobility == "region":
        c = trip.anchor or None
        lat, lng = (c.lat, c.lng) if c else (city["center"]["lat"], city["center"]["lng"])
        return f"region:{lat:.2f},{lng:.2f}", _box_around(lat, lng, config.MOBILITY_KM["region"])
    return "city", dict(city["viewbox"])
