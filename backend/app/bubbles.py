"""Creating suggested bubbles from the many sources (DECISIONS #41): passport notes, Field Notes, the background
suggester, decline text. One place enforces 'never duplicate' and the cap of pending suggested bubbles."""
from __future__ import annotations

from . import config
from .controls import new_suggested
from .models import BubbleExtractedEvent, BubbleStatusChangeEvent
from .state import Store
from .util import bubble_id


def add_suggested(store: Store, name: str, source: str, origin: str = "ai_inferred") -> str | None:
    """Add a `suggested` bubble (theta 0) unless one with the same slug exists. At the cap, the OLDEST pending
    suggested bubble is dropped first (logged as BUBBLE_STATUS_CHANGE drop). Returns the new bubble id."""
    name = " ".join(name.split()[:4]).strip()
    if len(name) < 3:
        return None
    with store.lock:
        prof = store.state.profile
        if bubble_id(name) in prof.bubbles:
            return None
        pending = [b for b in prof.bubbles.values() if b.status == "suggested"]  # insertion order = oldest first
        while len(pending) >= config.MAX_SUGGESTED_BUBBLES:
            store.emit(BubbleStatusChangeEvent(bubble_id=pending.pop(0).id, action="drop"))
        b = new_suggested(name, origin=origin, now=store._clock())
        store.emit(BubbleExtractedEvent(source=source, bubble=b))
        return b.id
