"""Bubble selection for the prompt (Plan A) and the shared board helper (SKELETON_SPEC §7)."""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Callable

import numpy as np

from . import config
from .models import Bubble, Candidate, Card, Trip


@dataclass
class PromptBubbles:
    favourites: list[Bubble]
    probes: list[Bubble]
    avoid_themes: list[str]


def _rotate(bubble_id: str, counter: int) -> int:
    """Stable pseudo-random order for exact ties, changing with the board counter (PROVISIONAL, DECISIONS #49)."""
    return int(hashlib.sha1(f"{bubble_id}:{counter}".encode()).hexdigest()[:8], 16)


def select_prompt_bubbles(trip: Trip, board_counter: int = 0) -> PromptBubbles:
    """favourites = top-3 active bubbles of THIS trip by theta; probes = top-2 of the rest (not avoided) by 1/sqrt(v).

    Ties: theta/v first, then a rotation by board counter (so repeated boards do not always use the same
    bubbles while nothing learns), then name. Avoided bubbles go to avoid_themes. Bubbles on `probe_hold` (a declined
    wildcard, DECISIONS #76) are never probes. New interests are tested only by the wildcard card (Phase 2 P3).
    """
    enabled = list(trip.bubbles.values())
    active = [b for b in enabled if b.status == "active"]
    favs = sorted(active, key=lambda b: (-b.theta, -b.v, _rotate(b.id, board_counter), b.name))[: config.K_FAV]
    fav_ids = {b.id for b in favs}
    rest = [b for b in enabled if b.status != "avoided" and b.id not in fav_ids and not b.probe_hold]
    probes = sorted(rest, key=lambda b: (-1 / math.sqrt(b.v), -b.theta, _rotate(b.id, board_counter), b.name))[: config.K_PROBE]
    avoid = [b.name for b in enabled if b.status == "avoided"]
    return PromptBubbles(favs, probes, avoid)


def spread_exploit(ranked: list[Candidate], n: int) -> list[Candidate]:
    """One exploit card per favourite (DECISIONS #108): walk the ranked pool and take a quest only if it brings a favourite
    no chosen quest covers yet (a pair quest covers both); then fill what is left in rank order. Without it the top
    interest's single-interest quests always win and the whole board is about one interest."""
    chosen: list[Candidate] = []
    covered: set[str] = set()
    for c in ranked:
        if len(chosen) < n and not set(c.bubble_ids) <= covered:
            chosen.append(c)
            covered |= set(c.bubble_ids)
    chosen += [c for c in ranked if c not in chosen][: n - len(chosen)]
    return chosen


def select_exploit_probe(
    cands: list[Candidate],
    scores: dict[str, float] | None,
    probe_fn: Callable[[list[Candidate], np.random.Generator, int], list[Candidate]] | None,
    rng: np.random.Generator,
    ctx,  # learners.base.BoardContext
) -> list[Card]:
    """Shared board helper: 3 exploit + 2 probe cards (roles stay honest when a pool is short).

    exploit pool = candidates whose bubbles are all favourites; probe pool = candidates with exactly 1 probe bubble
    (the others, if any, favourites; DECISIONS #81). scores=None (passthrough) keeps the LLM order.
    probe_fn(remaining, rng, n) may reorder the probe pool.
    """
    fav, probe = ctx.favourite_ids, ctx.probe_ids
    exploit_pool = [c for c in cands if c.bubble_ids and all(b in fav for b in c.bubble_ids)]
    probe_pool = [c for c in cands if sum(b in probe for b in c.bubble_ids) == 1
                  and all(b in fav | probe for b in c.bubble_ids)]

    def tested(c: Candidate) -> str:
        return next(b for b in c.bubble_ids if b in probe)

    if scores:
        exploit_pool = sorted(exploit_pool, key=lambda c: -scores.get(c.quest_id, 0.0))  # stable: LLM order on ties
    exploit = spread_exploit(exploit_pool, config.BOARD_EXPLOIT)

    ordered = probe_fn(list(probe_pool), rng, config.BOARD_PROBE) if probe_fn else list(probe_pool)
    probes: list[Candidate] = []
    for c in ordered:  # prefer 2 different bubbles
        if len(probes) < config.BOARD_PROBE and (not probes or tested(c) != tested(probes[0])):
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
    if role == "exploit":
        why = "Because: " + " + ".join(names)
    else:  # the tested interest first; favourites it is combined with after it
        test = next((b for b in c.bubble_ids if b not in ctx.favourite_ids), c.bubble_ids[0])
        others = [ctx.names.get(b, b) for b in c.bubble_ids if b != test]
        why = "Testing: " + ctx.names.get(test, test) + (f" (with {' + '.join(others)})" if others else "")
    p = scores.get(c.quest_id) if scores else None
    return Card(candidate=c, role=role, p=p, u=None, why=why)
