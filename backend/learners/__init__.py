"""Learner plug-ins. Adding a learner = one file + one line in LEARNERS (docs/HOW_TO_ADD_A_LEARNER.md)."""
from .base import Feedback, History, Learner
from .fewshot import FewShot
from .passthrough import Passthrough

LEARNERS: dict[str, type] = {"passthrough": Passthrough, "fewshot": FewShot}


def make_learner(name: str) -> Learner:
    try:
        return LEARNERS[name]()
    except KeyError:
        raise KeyError(f"unknown learner '{name}' (available: {sorted(LEARNERS)})") from None


__all__ = ["LEARNERS", "make_learner", "Feedback", "History", "Learner", "Passthrough", "FewShot"]
