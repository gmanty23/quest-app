"""Pair-feature bandit (`bandit_pairs`, LEARNING_METHODS "F1 Pair features", DECISIONS #139).

The bandit learns one liking θ_i per interest, so it cannot learn "loves hiking + hot springs together, neither alone".
This learner adds one liking θ_ij per PAIR of interests, used only by quests about exactly two interests:
    fit          p(m) = σ((1/k) Σ θ_i + [k = 2]·θ_ij)
    uncertainty  u(m) = sqrt(Σ (1/k)² / v_i + [k = 2] / v_ij),   v_ij = 1 + answers with a signal on that pair
    pair update  θ_ij ← clip(θ_ij + η_pair (y − p) − λ θ_ij, ±2),  η_pair = η / 2
    singles      the bandit's update, but with the p above, so a pair that explains an answer moves the singles less
Probes (UCB), exploit cards, promotions and avoids are the bandit's.

Where θ_ij lives: a learner is created fresh on every call and bubbles hold only per-interest θ / v, so θ_ij is
recomputed on every call by replaying the pair's past answers (`hist.past`, oldest first) with the update above, where
p uses the CURRENT single likings. That keeps Undo and replay free and needs no data-model change; it differs from a
truly online update (the singles at the time of each answer are not kept), a documented approximation.
"""
from __future__ import annotations

import math

from app import config
from app.models import Bubble, Candidate

from .bandit_ucb import BanditUCB, known, sigmoid, update_deltas
from .base import Feedback, History

PAIR_ETA_SHARE = 0.5  # η_pair = η / 2 (LEARNING_METHODS F1)


def pair_key(bs: list[Bubble]) -> tuple[str, str] | None:
    """The pair of a quest about exactly two known interests (sorted ids), else None."""
    return tuple(sorted(b.id for b in bs)) if len(bs) == 2 else None  # type: ignore[return-value]


def pair_fit(thetas: list[float], theta_pair: float) -> float:
    """p = σ(mean θ + θ_pair); with no interests 0.5."""
    if not thetas:
        return 0.5
    return sigmoid(sum(thetas) / len(thetas) + (theta_pair if len(thetas) == 2 else 0.0))


def pair_uncertainty(vs: list[float], v_pair: float | None) -> float:
    k = len(vs)
    if not k:
        return 1.0
    extra = 1.0 / v_pair if (k == 2 and v_pair) else 0.0
    return math.sqrt(sum((1.0 / k) ** 2 / v for v in vs) + extra)


def pair_step(theta_pair: float, y: float, p: float, eta_pair: float) -> float:
    t = theta_pair + eta_pair * (y - p) - config.LAMBDA * theta_pair
    return max(-config.THETA_CLIP, min(config.THETA_CLIP, t))


def replay_pairs(past: list[tuple[Candidate, Feedback]], bubbles: dict[str, Bubble], eta: float,
                 exclude_last: Feedback | None = None) -> dict[tuple[str, str], tuple[float, float]]:
    """{pair: (θ_ij, v_ij)} from the past answers with a signal, oldest first. `exclude_last` drops a trailing entry
    equal to the answer being learned now (the app's history already contains it; the eval harness's does not)."""
    items = list(past)
    if exclude_last is not None and items:
        _, fb = items[-1]
        if fb.quest_id == exclude_last.quest_id and fb.kind == exclude_last.kind and fb.y == exclude_last.y:
            items = items[:-1]
    out: dict[tuple[str, str], tuple[float, float]] = {}
    for cand, fb in items:
        if fb.y is None:
            continue
        bs = known(cand.bubble_ids, bubbles)
        key = pair_key(bs)
        if key is None:
            continue
        th, v = out.get(key, (0.0, 1.0))
        p = pair_fit([b.theta for b in bs], th)
        out[key] = (pair_step(th, float(fb.y), p, eta * PAIR_ETA_SHARE), v + 1.0)
    return out


class BanditPairs(BanditUCB):
    """Bandit with pair likings: besides a liking per interest, it learns a liking for each pair of interests that
    appear together on a quest, so it can find tastes like "hiking + hot springs, but neither alone".

    Everything else is the bandit's: the 3 safe cards have the highest fit, the 2 test cards the best fit + exploration
    bonus (UCB), and answers move the interest likings (tired, too far or rain teach nothing). Pair likings are
    recomputed from your past answers on every board, so Undo just works.
    """

    name = "bandit_pairs"
    strategy = "ucb"
    strategy_text = ("Quests to test have the best fit + an exploration bonus for little evidence (UCB); quests about "
                     "two interests also use what was learned about that pair.")

    def __init__(self) -> None:
        super().__init__()
        self._pairs: dict[tuple[str, str], tuple[float, float]] = {}
        self._tp: dict[str, float | None] = {}

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        self._nu = config.NU[hist.trip.adaptability]
        self._pairs = replay_pairs(hist.past, hist.bubbles, config.ETA[hist.trip.adaptability])
        self._p, self._u, self._tp, self._probe_pool = {}, {}, {}, []
        for c in cands:
            bs = known(c.bubble_ids, hist.bubbles)
            key = pair_key(bs)
            th, v = self._pairs.get(key, (0.0, 1.0)) if key else (0.0, None)
            self._p[c.quest_id] = pair_fit([b.theta for b in bs], th)
            self._u[c.quest_id] = pair_uncertainty([b.v for b in bs], v)
            self._tp[c.quest_id] = round(th, 4) if key else None
        return dict(self._p)

    def _row(self, c: Candidate, role: str | None = None) -> dict:
        return {**super()._row(c, role), "theta_pair": self._tp.get(c.quest_id)}

    def update(self, fb: Feedback, hist: History) -> None:
        if fb.y is None:
            return
        eta = config.ETA[hist.trip.adaptability]
        bs = known(fb.bubble_ids, hist.bubbles)
        key = pair_key(bs)
        th = replay_pairs(hist.past, hist.bubbles, eta, exclude_last=fb).get(key, (0.0, 1.0))[0] if key else 0.0
        deltas = update_deltas(bs, fb.y, fb.kind, eta, p=pair_fit([b.theta for b in bs], th))
        if deltas:
            hist.apply_bubble_deltas(self.name, deltas)
