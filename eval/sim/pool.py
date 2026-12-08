"""Candidate generator (DECISIONS #137, replaces the single frozen pool of LEARNER_TRIALS §2.2).

The app writes candidates from the PROMPT bubbles (`app.selection.select_prompt_bubbles`: 3 favourites + 2 probes), which
depend on what the learner has learned, so no single pool fits every learner. This generator follows the mock writer's
rules (`app/mock_llm.py: MockLLM._quest_batch`) over the experimental catalogue:
    5 exploit: favourite i % 3 (pair quests with the next favourite at positions 2 and 5, when the catalogue has one)
    5 probe:   probe i % 2 (combined with a favourite at positions 3 and 4, when the catalogue has such a pair)
Seeded by (traveller, seed, round): two learners in the same state get the same cards (paired design).
The catalogue is finite, so a quest can come back after COOLDOWN rounds once answered (the app never repeats an answered
place; a stated limitation of the simulation). Wildcards are not generated: learners never see them (DECISIONS #74).
"""
from __future__ import annotations

import zlib

import numpy as np

from app import config
from app.models import Candidate

from .catalogue import Catalogue, Quest

COOLDOWN = 4  # rounds before an answered quest may come back; a quest shown last round is skipped too


def instance_id(q: Quest, rnd: int) -> str:
    return f"{q.id}@{rnd}"


def base_id(quest_id: str) -> str:
    return quest_id.split("@", 1)[0]


def to_candidate(q: Quest, rnd: int, role: str, bubble_ids: list[str]) -> Candidate:
    return Candidate(quest_id=instance_id(q, rnd), title=q.title, place_query=q.place, neighborhood=q.neighborhood,
                     bubble_ids=list(bubble_ids), llm_role=role, hook=q.hook, indoor=q.indoor,  # type: ignore[arg-type]
                     social_level=q.social_level, cost_tier=q.cost_tier, osm_name=q.place)  # type: ignore[arg-type]


def generate(cat: Catalogue, favs: list[str], probes: list[str], traveller_id: str, seed: int, rnd: int,
             blocked: set[str]) -> list[Candidate]:
    """10 candidates (5 exploit + 5 probe) for this round. `blocked` = base quest ids that may not appear."""
    rng = np.random.default_rng([zlib.crc32(traveller_id.encode()), int(seed), int(rnd), 99])
    used: set[str] = set()
    out: list[Candidate] = []

    def take(themes: list[str]) -> Quest | None:
        pool = [q for q in cat.with_exact(themes) if q.id not in used and q.id not in blocked]
        if not pool:
            return None
        q = pool[int(rng.integers(len(pool)))]
        used.add(q.id)
        return q

    if favs:
        for i in range(config.N_CANDIDATES_EXPLOIT):
            a = favs[i % len(favs)]
            q = None
            if i in (1, 4) and len(favs) > 1:
                q = take([a, favs[(i + 1) % len(favs)]])
            q = q or take([a])
            if q is None:  # this favourite is exhausted for now: any unused quest inside the favourites
                pool = [x for x in cat.within(set(favs)) if x.id not in used and x.id not in blocked]
                if pool:
                    q = pool[int(rng.integers(len(pool)))]
                    used.add(q.id)
            if q is not None:
                out.append(to_candidate(q, rnd, "exploit", list(q.themes)))
    if probes:
        for i in range(config.N_CANDIDATES_PROBE):
            p = probes[i % len(probes)]
            q = None
            if i in (2, 3) and favs:
                q = take([p, favs[i % len(favs)]])
            q = q or take([p])
            if q is not None:
                out.append(to_candidate(q, rnd, "probe", list(q.themes)))
    return out
