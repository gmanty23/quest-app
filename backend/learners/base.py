"""THE LEARNER INTERFACE: a team contract (SKELETON_SPEC §11). Do not change these signatures without asking
and recording it in docs/DECISIONS.md.

A learner reads the bubble state and past feedback through `History`, scores candidates, picks the 5 cards
(3 exploit + 2 probe) and updates itself on feedback. The board shows a 6th card, the "Something new" wildcard: the
skeleton adds it AFTER `select`, the same for every learner, and learners never see wildcard candidates (DECISIONS
#74). A learner DOES receive the feedback on a wildcard: `fb.bubble_ids` is then the bubble created from the
wildcard's new interest (a suggested bubble, origin `wildcard_probe`; DECISIONS #75). Learners that change bubble state do it ONLY through
`hist.apply_bubble_deltas(...)`, which writes a LEARNER_UPDATE event (so Undo and replay work for every learner).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Protocol

import numpy as np

from app.models import Bubble, BubbleDelta, Candidate, Card, Trip


@dataclass
class Feedback:
    """One user action on a quest. y is the signal in [0, 1], or None when there is nothing to learn."""

    quest_id: str
    bubble_ids: list[str]
    kind: str  # accept | decline | rate | save | abandon
    y: float | None
    shown_with: list[str] = field(default_factory=list)  # quest ids on the board when answered


@dataclass
class BoardContext:
    """What the shared board helper needs to build honest roles and the Because/Testing text."""

    favourite_ids: set[str]
    probe_ids: set[str]
    names: dict[str, str]  # bubble id -> name


@dataclass
class History:
    """the CURRENT TRIP's bubbles (each trip owns its set, DECISIONS #56) + trip + past (candidate, feedback) pairs from the
    event log (+ rng and board context)."""

    bubbles: dict[str, Bubble]
    trip: Trip
    past: list[tuple[Candidate, Feedback]] = field(default_factory=list)
    rng: np.random.Generator = field(default_factory=lambda: np.random.default_rng(0))
    favourite_ids: set[str] = field(default_factory=set)
    probe_ids: set[str] = field(default_factory=set)
    # live app: writes a LEARNER_UPDATE event (the reducer then changes the bubbles). None in offline use/eval.
    sink: Callable[[str, list[BubbleDelta]], None] | None = None

    def board_context(self) -> BoardContext:
        return BoardContext(set(self.favourite_ids), set(self.probe_ids), {b.id: b.name for b in self.bubbles.values()})

    def apply_bubble_deltas(self, learner: str, deltas: list[BubbleDelta]) -> None:
        if self.sink is not None:  # live: the event log is the source of truth, the reducer applies it
            self.sink(learner, deltas)
            return
        for d in deltas:  # offline (eval harness, unit tests): apply in memory, same arithmetic as the reducer
            b = self.bubbles.get(d.bubble_id)
            if b is None:
                continue
            b.theta = max(-2.0, min(2.0, b.theta + d.dtheta))
            b.v += d.dv
            b.d = 0 if d.reset_d else max(0, b.d + d.dd)
            if d.status:
                b.status = d.status


class Learner(Protocol):
    name: str

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]: ...  # quest_id -> p ({} allowed)

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]: ...  # 5 cards (+ the skeleton's wildcard)

    def update(self, fb: Feedback, hist: History) -> None: ...
