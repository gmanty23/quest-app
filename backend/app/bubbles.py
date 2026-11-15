"""Creating suggested bubbles from the many sources (DECISIONS #41): passport notes, Field Notes, the background
suggester. One place enforces 'never duplicate' and 'never re-suggest what was dropped from this trip'.
There is NO cap: a suggestion never disappears before the user has read it (DECISIONS #56). B2 replaces this with
`register_bubbles` (synonym / related judgement + themes)."""
from __future__ import annotations

from .controls import new_suggested
from .models import BubbleExtractedEvent
from .state import Store
from .util import bubble_id


def add_suggested(store: Store, name: str, source: str, origin: str = "ai_inferred") -> str | None:
    """Add a `suggested` bubble (theta 0) to the CURRENT trip unless it already exists there or was dropped from it.
    Returns the new bubble id."""
    name = " ".join(name.split()[:4]).strip()
    if len(name) < 3:
        return None
    with store.lock:
        trip = store.state.trip
        bid = bubble_id(name)
        if bid in trip.bubbles or bid in trip.dropped:
            return None
        b = new_suggested(name, origin=origin, now=store._clock())
        store.emit(BubbleExtractedEvent(source=source, bubble=b))
        return b.id
