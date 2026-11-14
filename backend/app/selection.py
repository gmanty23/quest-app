"""Bubble selection for the prompt (Plan A) and the shared board helper (SKELETON_SPEC §7)."""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Callable

import numpy as np

from . import config
from .models import Bubble, Candidate, Card, Profile, Trip


@dataclass
class PromptBubbles:
    favourites: list[Bubble]
    probes: list[Bubble]
    avoid_themes: list[str]
    wildcard_allowed: bool


def _rotate(bubble_id: str, counter: int) -> int:
    """Stable pseudo-random order for exact ties, changing with the board counter (PROVISIONAL, DECISIONS #49)."""
    return int(hashlib.sha1(f"{bubble_id}:{counter}".encode()).hexdigest()[:8], 16)


def select_prompt_bubbles(profile: Profile, trip: Trip, board_counter: int = 0) -> PromptBubbles:
    """favourites = top-3 active+enabled by theta; probes = top-2 of the rest (enabled, not avoided) by 1/sqrt(v).

    Ties: theta/v first, then a rotation by board counter (so repeated boards do not always use the same
    bubbles while nothing learns), then name. Avoided bubbles go to avoid_themes.
    """
    enabled = [b for b in profile.bubbles.values() if b.id in trip.enabled_bubble_ids]
    active = [b for b in enabled if b.status == "active"]
    favs = sorted(active, key=lambda b: (-b.theta, -b.v, _rotate(b.id, board_counter), b.name))[: config.K_FAV]
    fav_ids = {b.id for b in favs}
    rest = [b for b in enabled if b.status != "avoided" and b.id not in fav_ids]
    probes = sorted(rest, key=lambda b: (-1 / math.sqrt(b.v), -b.theta, _rotate(b.id, board_counter), b.name))[: config.K_PROBE]
    avoid = [b.name for b in profile.bubbles.values() if b.status == "avoided"]
    pending = sum(1 for b in profile.bubbles.values() if b.status == "suggested")
    return PromptBubbles(favs, probes, avoid, wildcard_allowed=pending < config.MAX_SUGGESTED_BUBBLES)


def select_exploit_probe(
    cands: list[Candidate],
    scores: dict[str, float] | None,
    probe_fn: Callable[[list[Candidate], np.random.Generator, int], list[Candidate]] | None,
    rng: np.random.Generator,
    ctx,  # learners.base.BoardContext
) -> list[Card]:
    """Shared board helper: 3 exploit + 2 probe cards (roles stay honest when a pool is short).

    exploit pool = candidates whose bubbles are all favourites; probe pool = candidates using exactly 1 probe
    bubble. scores=None (passthrough) keeps the LLM order. probe_fn(remaining, rng, n) may reorder the probe pool.
    """
    fav, probe = ctx.favourite_ids, ctx.probe_ids
    exploit_pool = [c for c in cands if c.bubble_ids and all(b in fav for b in c.bubble_ids)]
    probe_pool = [c for c in cands if len(c.bubble_ids) == 1 and c.bubble_ids[0] in probe]

    if scores:
        exploit_pool = sorted(exploit_pool, key=lambda c: -scores.get(c.quest_id, 0.0))  # stable: LLM order on ties
    exploit = exploit_pool[: config.BOARD_EXPLOIT]

    ordered = probe_fn(list(probe_pool), rng, config.BOARD_PROBE) if probe_fn else list(probe_pool)
    probes: list[Candidate] = []
    for c in ordered:  # prefer 2 different bubbles
        if len(probes) < config.BOARD_PROBE and (not probes or c.bubble_ids[0] != probes[0].bubble_ids[0]):
            probes.append(c)
    for c in ordered:
        if len(probes) < config.BOARD_PROBE and c not in probes:
            probes.append(c)

    chosen = exploit + probes
    if len(chosen) < config.BOARD_SIZE:  # a pool is short: fill from what is left (role labels stay honest)
        left = [c for c in cands if c not in chosen and c.bubble_ids and all(b in fav | probe for b in c.bubble_ids)]
        chosen += left[: config.BOARD_SIZE - len(chosen)]
    return [_card(c, ctx, scores) for c in chosen[: config.BOARD_SIZE]]


def _card(c: Candidate, ctx, scores: dict[str, float] | None) -> Card:
    role = "exploit" if all(b in ctx.favourite_ids for b in c.bubble_ids) else "probe"
    names = [ctx.names.get(b, b) for b in c.bubble_ids]
    why = ("Because: " + " + ".join(names)) if role == "exploit" else ("Testing: " + names[0])
    p = scores.get(c.quest_id) if scores else None
    return Card(candidate=c, role=role, p=p, u=None, why=why)
