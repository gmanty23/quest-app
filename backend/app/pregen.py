"""Background pre-generation of the next board (SKELETON_SPEC §2): after every accept / decline / abandon / complete
the next board is prepared in a background task and served instantly on Refresh.

A prepared board is only served if nothing it depends on changed (state fingerprint); otherwise it is dropped and
Refresh generates a fresh board. It costs one extra LLM call per answer (README: set PREGEN=0 to turn it off).
"""
from __future__ import annotations

from . import config
from .board import commit_board, prepare_board, state_fingerprint
from .llm import LLMService
from .state import Store


def pregenerate(store: Store, llm: LLMService | None = None) -> bool:
    """Prepare the next board and park it on the store. Never raises (it is a background task)."""
    if not config.get_settings().pregen:
        return False
    with store.lock:
        fp0 = state_fingerprint(store.state, store.state.trip.learner)
    with store.board_lock:  # one generation at a time; a user Refresh waits here and then takes this board
        with store.lock:
            if state_fingerprint(store.state, store.state.trip.learner) != fp0:
                return False  # a newer answer arrived while we waited: its own pre-generation prepares the board
        try:
            prepared = prepare_board(store, None, llm)
        except Exception:  # includes NoInterestsError and LLMBudgetError: nothing to prepare
            return False
        with store.lock:
            store.pregen = prepared
    return True


def take_pregenerated(store: Store, learner: str | None = None):
    """Commit the waiting board if it is still valid for this learner; returns the BOARD_SHOWN event or None."""
    with store.lock:
        p, store.pregen = store.pregen, None
        if p is None:
            return None
        if p.learner != (learner or store.state.trip.learner):
            return None
        return commit_board(store, p)  # None when the state changed since it was prepared
