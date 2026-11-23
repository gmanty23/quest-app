"""Control baselines T2 / T3 (LEARNING_METHODS §0a / §0b, DECISIONS #114). Neither learns about interests.

Both build the same board as every learner (3 exploit + 2 probe through the shared helper); only the choosing rule differs:
    random  (0a)  exploit and probe pools shuffled (seeded `hist.rng`), then the shared helper picks as for every learner,
                  including its coverage rule (one exploit card per favourite first, DECISIONS #108); fit estimate p = ā, the mean answer y of the
                  trip's past answers (50% before any), the same for every card. A calibration baseline, not a ranking.
    static  (0b)  p(m) = σ((1/k) Σ θ⁰_i) with θ⁰ = 0.8 for an interest the traveller typed, else 0, forever. It reads the
                  bubble's origin, never its current θ, so it does not profit from another learner's updates on the shared
                  interest set (DECISIONS #95). Exploit = highest p, probes = highest p (greedy, no exploration bonus).
`update` is a no-op for both; ā is recomputed from `hist.past` (a new learner object is made per call).
"""
from __future__ import annotations

import numpy as np

from app import config
from app.models import Bubble, Candidate, Card
from app.selection import select_exploit_probe

from .bandit_ucb import fit, known
from .base import Feedback, History

RANDOM_WHY = "Random pick (control)"


def mean_answer(hist: History) -> float:
    """ā: the mean y over the trip's past answers that carry a signal; 0.5 before any (nothing known)."""
    ys = [fb.y for _, fb in hist.past if fb.y is not None]
    return sum(ys) / len(ys) if ys else 0.5


class RandomBoard:
    """0a: a random board. Learns nothing about interests; its fit estimate is the share accepted so far."""

    name = "random"

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        a = mean_answer(hist)
        return {c.quest_id: a for c in cands}

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        order = hist.rng.permutation(len(cands))
        shuffled = [cands[i] for i in order]
        cards = select_exploit_probe(shuffled, None, None, hist.rng, hist.board_context())  # None: keeps the given order
        a = mean_answer(hist)
        return [c.model_copy(update={"p": scores.get(c.candidate.quest_id, a), "why": f"{RANDOM_WHY} · {c.why}"})
                for c in cards]

    def update(self, fb: Feedback, hist: History) -> None:
        return None


def prior_theta(b: Bubble) -> float:
    """θ⁰: a typed interest starts at INIT_THETA_USER (0.8), anything else at 0."""
    return config.INIT_THETA_USER if b.origin == "user_explicit" else 0.0


class StaticPrior:
    """0b: ranks by the typed interests only and never updates."""

    name = "static"

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        return {c.quest_id: fit([prior_theta(b) for b in known(c.bubble_ids, hist.bubbles)]) for c in cands}

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        def by_fit(pool: list[Candidate], rng: np.random.Generator, n: int) -> list[Candidate]:
            return sorted(pool, key=lambda c: -scores.get(c.quest_id, 0.5))  # stable: LLM order on ties

        return select_exploit_probe(cands, scores, by_fit, hist.rng, hist.board_context())

    def update(self, fb: Feedback, hist: History) -> None:
        return None
