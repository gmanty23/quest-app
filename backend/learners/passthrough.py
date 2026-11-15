"""PLACEHOLDER learner for the skeleton: NO learning, NO estimates (SKELETON_SPEC §7).

score -> {} (cards show p = None), select -> shared helper in the LLM's own order, update -> no-op.
This is not a baseline to compare against; baselines are plug-ins built later (docs/LEARNING_METHODS.md).
"""
from __future__ import annotations

from app.models import Candidate, Card
from app.selection import select_exploit_probe

from .base import Feedback, History


class Passthrough:
    """Placeholder learner: it does NOT learn and gives NO fit estimates; it keeps the LLM's own order of quests.

    Interests only change when the traveller Keeps, Restores, types or drops them. Real learning methods are plug-ins
    (see docs/LEARNING_METHODS.md).
    """

    name = "passthrough"

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        return {}

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        return select_exploit_probe(cands, None, None, hist.rng, hist.board_context())

    def update(self, fb: Feedback, hist: History) -> None:
        return None
