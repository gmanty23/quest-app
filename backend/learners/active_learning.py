"""Plug-in B (task T4): active-learning probe strategies on top of the bandit (LEARNING_METHODS §B, DECISIONS #106).

Active learning = the learner chooses which examples to ask about. Here: which 2 of the (up to 5, DECISIONS #105) probe
candidates become probe cards. Everything else is the bandit's: θ/v per interest, fit p = σ(mean θ), uncertainty u,
the 3 exploit cards (highest p) and the update rule. Each strategy overrides only `probe_score` (or `probe_fn`).

    al_none      p                                  (no exploration; control)
    al_random    a seeded random order               (exploration without a model; control)
    bandit       p + ν·u                            (UCB, in bandit_ucb.py)
    al_entropy   4·p·(1−p)·u                        (uncertainty sampling: coin-flip quests with thin evidence)
    al_thompson  σ((1/k) Σ θ′_i),  θ′_i = θ_i + s·z_i/√v_i,  z_i ~ N(0, 1) once per interest per board (seeded)
"""
from __future__ import annotations

import math

import numpy as np

from app import config
from app.models import Candidate

from .bandit_ucb import BanditUCB, fit, known
from .base import History


def entropy_score(p: float, u: float) -> float:
    """Uncertainty sampling: 4·p·(1−p) is 1 at p = 0.5 and 0 at p = 0 or 1; times u (thin evidence counts more)."""
    return 4.0 * p * (1.0 - p) * u


def thompson_theta(theta: float, v: float, z: float, s: float) -> float:
    """One plausible liking: θ + s·z/√v (the spread shrinks as evidence v grows)."""
    return theta + s * z / math.sqrt(v)


class ALNone(BanditUCB):
    """Active learning, control "none": the bandit's fit and learning, but no exploration. The 2 cards to test are simply
    the next-best fits, so the app only asks about what it already expects you to like.

    Same liking scores, evidence, exploit cards and update as the bandit; only the choice of the 2 test cards differs.
    """

    name = "al_none"
    strategy = "none"
    strategy_text = "Quests to test are just the next-best fits: no exploration (a control for the comparison)."

    def probe_score(self, c: Candidate) -> float | None:
        return self._p.get(c.quest_id, 0.5)


class ALRandom(BanditUCB):
    """Active learning, control "random": the bandit's fit and learning, but the 2 cards to test are picked at random
    (seeded, so a run can be repeated). Explores without using what it knows.

    Same liking scores, evidence, exploit cards and update as the bandit; only the choice of the 2 test cards differs.
    """

    name = "al_random"
    strategy = "random"
    strategy_text = "Quests to test are picked at random (seeded): exploration without a model (a control for the comparison)."

    def probe_score(self, c: Candidate) -> float | None:
        return None  # no score: the order is a random permutation

    def probe_fn(self, remaining: list[Candidate], rng: np.random.Generator, n: int) -> list[Candidate]:
        self._probe_pool = list(remaining)
        return [remaining[i] for i in rng.permutation(len(remaining))]


class ALEntropy(BanditUCB):
    """Active learning, "uncertainty sampling": the 2 cards to test are the ones the app can predict least, a fit near
    50% on interests with little evidence. It asks where your answer teaches it the most, even if you may well say no.

    Same liking scores, evidence, exploit cards and update as the bandit; only the choice of the 2 test cards differs.
    """

    name = "al_entropy"
    strategy = "entropy"
    strategy_text = ("Quests to test are the ones the app can predict least: a fit near 50% on interests with little "
                     "evidence (uncertainty sampling, 4·p·(1−p)·u).")

    def probe_score(self, c: Candidate) -> float | None:
        return entropy_score(self._p.get(c.quest_id, 0.5), self._u.get(c.quest_id, 1.0))


class ALThompson(BanditUCB):
    """Active learning, "Thompson sampling": for each board the app imagines one plausible version of your taste
    (wider guesses for interests with little evidence) and tests the quests that look best under it. Exploration is
    random but proportional to how unsure it is.

    Same liking scores, evidence, exploit cards and update as the bandit; only the choice of the 2 test cards differs.
    """

    name = "al_thompson"
    strategy = "thompson"
    strategy_text = ("Quests to test look best under one sampled guess of your taste: liking + random noise that is "
                     "larger for interests with little evidence (Thompson sampling).")

    def __init__(self) -> None:
        super().__init__()
        self._bubbles_of: dict[str, list[str]] = {}
        self._theta_sample: dict[str, float] = {}

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        p = super().score(cands, hist)
        self._bubbles_of, self._theta_sample = {}, {}
        for c in cands:
            self._bubbles_of[c.quest_id] = [b.id for b in known(c.bubble_ids, hist.bubbles)]
        ids = sorted({b for bs in self._bubbles_of.values() for b in bs})  # one draw per interest, fixed order: reproducible
        z = hist.rng.standard_normal(len(ids)) if ids else []
        for bid, zi in zip(ids, z):
            b = hist.bubbles[bid]
            self._theta_sample[bid] = thompson_theta(b.theta, b.v, float(zi), config.AL_THOMPSON_S)
        return p

    def probe_score(self, c: Candidate) -> float | None:
        return fit([self._theta_sample[b] for b in self._bubbles_of.get(c.quest_id, [])])
