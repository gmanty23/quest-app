"""How long a mission should take: a deterministic estimate in code (DECISIONS #119), never asked of the AI.

minutes = time at the place (15) + 12 per step (4 steps assumed before the full mission is written) + travel from the
traveller's "I'm near..." point (walking at 4.5 km/h up to 2 km, then transit at 20 km/h + 10 min of waiting and walking;
nothing when no point is set). Shown as a range lo-hi (hi = lo x 1.3), rounded to 5 min. A rough guide, not a promise.
"""
from __future__ import annotations

PLACE_MIN = 15
STEP_MIN = 12
DEFAULT_STEPS = 4
WALK_KMH, WALK_MAX_KM = 4.5, 2.0
TRANSIT_KMH, TRANSIT_OVERHEAD_MIN = 20.0, 10
SPREAD = 1.3


def _round5(x: float) -> int:
    return max(5, int(5 * round(x / 5)))


def travel_minutes(distance_km: float | None) -> float:
    if distance_km is None or distance_km <= 0:
        return 0.0
    if distance_km <= WALK_MAX_KM:
        return distance_km / WALK_KMH * 60
    return distance_km / TRANSIT_KMH * 60 + TRANSIT_OVERHEAD_MIN


def estimate_minutes(n_steps: int, distance_km: float | None) -> tuple[int, int]:
    """(lo, hi) minutes for a mission with `n_steps` steps (0 = not written yet) at `distance_km` from the traveller."""
    steps = n_steps if n_steps > 0 else DEFAULT_STEPS
    base = PLACE_MIN + STEP_MIN * steps + travel_minutes(distance_km)
    lo = _round5(base)
    return lo, max(lo + 5, _round5(base * SPREAD))
