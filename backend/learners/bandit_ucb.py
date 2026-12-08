"""Plug-in A (task T1): logistic bandit over interest bubbles with a UCB probe rule (SKELETON_SPEC §6).

Per interest i: θ_i (liking) and v_i (evidence) live on the bubble; this file only reads them and writes changes as
`BubbleDelta`s through `hist.apply_bubble_deltas` (a LEARNER_UPDATE event, so Undo and replay work).
A quest m about k known interests S_m (k = 1..3, DECISIONS #81 / #104):
    fit          p(m) = σ((1/k) Σ θ_i)
    uncertainty  u(m) = sqrt(Σ (1/k)² / v_i)
    probe score  p(m) + ν·u(m)                                   (ν from the trip's adaptability)
    update       θ_i ← clip(θ_i + η(y − p)/k − λθ_i/k, ±2),  v_i ← v_i + 1/k²   (p before the update; y None → nothing)
    decline      accept → d_i = 0;  "not interested" (decline / abandon with y = 0) with k = 1 → d_i += 1
    status       suggested and θ ≥ PROMOTE_AT → active;  θ < AVOID_THETA or (d ≥ AVOID_D and θ < 0) → avoided
Constants: `app/config.py` (ETA, NU, LAMBDA, THETA_CLIP, PROMOTE_AT, AVOID_THETA, AVOID_D).
"""
from __future__ import annotations

import math

import numpy as np

from app import config
from app.models import Bubble, BubbleDelta, Candidate, Card
from app.selection import select_exploit_probe

from .base import Feedback, History


# ---- pure maths (unit-tested against the SKELETON_SPEC §6 vectors) ----------------------------------------------------
def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def fit(thetas: list[float]) -> float:
    """p = σ(mean θ). No interests → 0.5 (nothing known)."""
    return sigmoid(sum(thetas) / len(thetas)) if thetas else 0.5


def uncertainty(vs: list[float]) -> float:
    """u = sqrt(Σ (1/k)² / v_i). No interests → 1.0 (as unknown as a fresh interest)."""
    k = len(vs)
    return math.sqrt(sum((1.0 / k) ** 2 / v for v in vs)) if k else 1.0


def ucb(p: float, u: float, nu: float) -> float:
    return p + nu * u


def known(bubble_ids: list[str], bubbles: dict[str, Bubble]) -> list[Bubble]:
    """The quest's interests that still exist on the trip (a dropped one is skipped; k counts only these)."""
    seen: set[str] = set()
    out = []
    for b in bubble_ids:
        if b in bubbles and b not in seen:
            seen.add(b)
            out.append(bubbles[b])
    return out


def new_status(b: Bubble, theta: float, d: int) -> str | None:
    """The status after an update, or None when it does not change."""
    if theta < config.AVOID_THETA or (d >= config.AVOID_D and theta < 0):
        return "avoided" if b.status != "avoided" else None
    if b.status == "suggested" and theta >= config.PROMOTE_AT:
        return "active"
    return None


def update_deltas(bs: list[Bubble], y: float, kind: str, eta: float, p: float | None = None) -> list[BubbleDelta]:
    """The bandit update for one answer with signal y on a quest about the interests `bs` (p computed before; a
    subclass with extra terms in its fit, such as the pair bandit, passes its own p)."""
    k = len(bs)
    if k == 0:
        return []
    if p is None:
        p = fit([b.theta for b in bs])
    out = []
    for b in bs:
        theta = max(-config.THETA_CLIP, min(config.THETA_CLIP, b.theta + eta * (y - p) / k - config.LAMBDA * b.theta / k))
        reset_d = kind == "accept"
        dd = 1 if (kind in ("decline", "abandon") and y == 0.0 and k == 1) else 0  # "not interested" on one interest
        d_after = 0 if reset_d else b.d + dd
        out.append(BubbleDelta(bubble_id=b.id, dtheta=theta - b.theta, dv=1.0 / k ** 2, dd=dd, reset_d=reset_d,
                               status=new_status(b, theta, d_after)))
    return out


# ---- the learner ------------------------------------------------------------------------------------------------------
class BanditUCB:
    """Bandit: every answer moves a liking score per interest (θ) and the evidence behind it (v). The fit estimate is
    σ(average liking); the 2 probe cards are the ones with the best fit + exploration bonus for little evidence (UCB).

    Accepting raises the liking of the quest's interests, "not interested" lowers it, ratings count by stars; tired, too
    far or rain teach nothing. Interests that climb are promoted (suggested → active), ones that sink are avoided, and
    the next board is written about the interests with the highest liking. Adaptability sets how fast it learns (η)
    and how much it explores (ν). Every change is a LEARNER_UPDATE event (visible in Activity, undoable).
    """

    name = "bandit"
    strategy = "ucb"  # the probe rule; the active-learning variants (T4, learners/active_learning.py) change only this
    strategy_text = "Quests to test have the best fit + an exploration bonus for interests with little evidence (UCB)."

    def __init__(self) -> None:
        self._p: dict[str, float] = {}
        self._u: dict[str, float] = {}
        self._nu = config.NU["balanced"]
        self._probe_pool: list[Candidate] = []
        self.notes: dict = {}

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        self._nu = config.NU[hist.trip.adaptability]
        self._p, self._u, self._probe_pool = {}, {}, []
        for c in cands:
            bs = known(c.bubble_ids, hist.bubbles)
            self._p[c.quest_id] = fit([b.theta for b in bs])
            self._u[c.quest_id] = uncertainty([b.v for b in bs])
        return dict(self._p)

    def probe_score(self, c: Candidate) -> float | None:
        """How much this probe candidate is worth asking about (higher first). UCB: p + ν·u. T4 variants override this."""
        return ucb(self._p.get(c.quest_id, 0.5), self._u.get(c.quest_id, 1.0), self._nu)

    def probe_fn(self, remaining: list[Candidate], rng: np.random.Generator, n: int) -> list[Candidate]:
        """Highest probe_score first (stable sort: the LLM's order on ties)."""
        self._probe_pool = list(remaining)
        return sorted(remaining, key=lambda c: -(self.probe_score(c) or 0.0))

    def _row(self, c: Candidate, role: str | None = None) -> dict:
        q = c.quest_id
        score = self.probe_score(c)
        return {"quest_id": q, "title": c.title, **({"role": role} if role else {}),
                "p": round(self._p.get(q, 0.5), 4), "u": round(self._u.get(q, 1.0), 4),
                "ucb": round(ucb(self._p.get(q, 0.5), self._u.get(q, 1.0), self._nu), 4),
                "probe_score": None if score is None else round(score, 4)}

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        cards = select_exploit_probe(cands, scores, self.probe_fn, hist.rng, hist.board_context())
        for card in cards:
            card.u = self._u.get(card.candidate.quest_id)
        shown = {c.candidate.quest_id for c in cards}
        self.notes = {
            "eta": config.ETA[hist.trip.adaptability], "nu": self._nu,
            "strategy": self.strategy, "strategy_text": self.strategy_text,
            "cards": [self._row(c.candidate, c.role) for c in cards],
            # every probe candidate the strategy chose from (DECISIONS #105: up to 5), so Developer Mode shows the choice
            "probe_pool": [{**self._row(c), "chosen": c.quest_id in shown} for c in self._probe_pool],
        }
        return cards

    def update(self, fb: Feedback, hist: History) -> None:
        if fb.y is None:
            return
        deltas = update_deltas(known(fb.bubble_ids, hist.bubbles), fb.y, fb.kind, config.ETA[hist.trip.adaptability])
        if deltas:
            hist.apply_bubble_deltas(self.name, deltas)
