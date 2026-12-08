"""The simulated traveller (docs/LEARNER_TRIALS.md §2.3): a hidden taste θ* the learner never sees, and an answer model
that produces the same answer kinds as the app's buttons, turned into y by the app's own `feedback_signal`.

    p*(quest) = σ(β · mean θ*[its themes] + b)            (+ conj_bonus inside the mean when a liked-together pair is present)
    per card, four seeded uniforms (u_sit, u_miss, u_acc, u_flip):
        u_sit < s   → situational decline (tired / raining / too far): y = None
        u_miss < m  → no answer
        else        → accept if u_acc < p*, else "not interested" (y = 0); flipped when u_flip < ε
    drift: θ* becomes θ*₂ from round `drift_round` on.
The uniforms are keyed by (traveller, seed, round, quest id), so two learners showing the same card in the same round
get the same draw (common random numbers).
"""
from __future__ import annotations

import math
import zlib
from dataclasses import dataclass, field

import numpy as np

from app.signals import feedback_signal

SITUATIONAL = ("tired", "raining", "too_far")


@dataclass
class Traveller:
    id: str
    stratum: str  # archetype letter A-E or mc_typical / mc_drift / mc_conj
    theta: dict[str, float]  # hidden taste θ* over every catalogue interest
    typed: list[str]  # what they typed (active bubbles, θ 0.8)
    suggested: list[str]  # suggested bubbles (θ 0): secret loves, decoys, others
    secret: list[str] = field(default_factory=list)  # loves they never typed (among `suggested`)
    b: float = -0.5  # pickiness (lower = accepts less)
    beta: float = 2.0
    s: float = 0.1  # situational decline probability
    m: float = 0.1  # no-answer probability
    eps: float = 0.0  # taste-answer flip probability
    drift_round: int | None = None
    theta2: dict[str, float] | None = None
    conj: list[list[str]] = field(default_factory=list)  # pairs liked only together
    conj_bonus: float = 0.0

    def taste(self, rnd: int) -> dict[str, float]:
        if self.drift_round is not None and self.theta2 is not None and rnd >= self.drift_round:
            return self.theta2
        return self.theta

    def bubble_ids(self) -> list[str]:
        return list(dict.fromkeys(self.typed + self.suggested))

    def p_star(self, themes, rnd: int = 1) -> float:
        th = self.taste(rnd)
        themes = list(themes)
        if not themes:
            return 1.0 / (1.0 + math.exp(-self.b))
        mean = sum(th.get(t, 0.0) for t in themes) / len(themes)
        if any(a in themes and b in themes for a, b in self.conj):
            mean += self.conj_bonus
        return 1.0 / (1.0 + math.exp(-(self.beta * mean + self.b)))

    def with_(self, **kw) -> "Traveller":
        d = dict(self.__dict__)
        d.update(kw)
        return Traveller(**d)

    def to_dict(self) -> dict:
        return dict(self.__dict__)

    @staticmethod
    def from_dict(d: dict) -> "Traveller":
        return Traveller(**d)


def draws(traveller_id: str, seed: int, rnd: int, quest_id: str) -> np.ndarray:
    """The four uniforms for one card (common random numbers across learners)."""
    key = [zlib.crc32(traveller_id.encode()), int(seed), int(rnd), zlib.crc32(quest_id.encode())]
    return np.random.default_rng(key).random(4)


def answer(t: Traveller, themes, rnd: int, seed: int, quest_id: str) -> tuple[str, str | None] | None:
    """(kind, reason) or None for no answer."""
    u_sit, u_miss, u_acc, u_flip = draws(t.id, seed, rnd, quest_id)
    if u_sit < t.s:
        return "decline", SITUATIONAL[int(u_sit / t.s * len(SITUATIONAL)) % len(SITUATIONAL)]
    if u_miss < t.m:
        return None
    accept = u_acc < t.p_star(themes, rnd)
    if u_flip < t.eps:
        accept = not accept
    return ("accept", None) if accept else ("decline", "not_interested")


def signal_y(kind: str, reason: str | None) -> float | None:
    """y exactly as the app computes it (app/signals.py)."""
    return feedback_signal(kind, reason).y
