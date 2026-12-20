"""Control learner with NO learning and NO estimates: the board in the AI's own order.

score -> {} (cards show p = None), select -> shared helper in the LLM's own order, update -> no-op.
"""
from __future__ import annotations

from app.models import Candidate, Card
from app.selection import select_exploit_probe

from .base import Feedback, History


class Passthrough:
    """No learning: it keeps the AI's own order of quests and gives no fit estimates.

    Interests only change when the traveller Keeps, Restores, types or drops them.
    """

    name = "passthrough"

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        return {}

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        return select_exploit_probe(cands, None, None, hist.rng, hist.board_context())

    def update(self, fb: Feedback, hist: History) -> None:
        return None
