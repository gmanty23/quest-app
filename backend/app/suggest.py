"""Background bubble suggester (DECISIONS #44): every Nth feedback, at most once per `bubble_suggest_min_minutes`,
the `bubble_suggest` LLM call adds up to 2 `suggested` bubbles. The Trip DNA tab shows them on return.

# TODO(prompt-review): DRAFT template prompts/bubble_suggest.v1.txt
"""
from __future__ import annotations

import threading

from datetime import datetime, timezone

from . import config
from .bubbles import Proposal, register_bubbles
from .llm import LLMConfigError, LLMService
from .state import Store, skipped_ids


def _minutes_since(iso: str | None, now: datetime) -> float:
    if not iso:
        return float("inf")
    try:
        return (now - datetime.fromisoformat(iso)).total_seconds() / 60
    except ValueError:
        return float("inf")


def should_suggest(store: Store, now: datetime | None = None) -> bool:
    s = config.get_settings()
    st = store.state
    n = st.feedback_count
    if n == 0 or n % s.bubble_suggest_every != 0:
        return False
    return _minutes_since(st.last_suggest_t, now or datetime.now(timezone.utc)) >= s.bubble_suggest_min_minutes


def recent_activity(store: Store, limit: int = 6) -> list[str]:
    st = store.state
    skipped = skipped_ids(store.events)
    rows: list[str] = []
    for e in store.events:
        if e.id in skipped:
            continue
        if e.type == "FEEDBACK" and e.quest_id in st.candidates:
            what = {"accept": "accepted", "decline": "declined", "abandon": "abandoned", "rate": "rated", "save": "saved"}[e.kind]
            extra = f" ({e.reason})" if e.reason else (f" ({e.stars} stars)" if e.stars else "")
            rows.append(f"{what}: {st.candidates[e.quest_id].title}{extra}")
        elif e.type == "FIELD_NOTE_ANSWERED":
            rows.append(f"asked a guide: {e.question}")
    return rows[-limit:]


_RUNNING = threading.Lock()  # one suggester at a time (it runs as a background task after every answer)


def maybe_suggest(store: Store, llm: LLMService | None = None, now: datetime | None = None) -> list[str]:
    """Run the suggester if due. Never raises (it is a background task). Returns the ids of the new bubbles.
    The LLM call runs without the store lock (Phase 2 P2)."""
    if not _RUNNING.acquire(blocking=False):
        return []
    try:
        with store.lock:
            if not should_suggest(store, now):
                return []
            st = store.state
            names = [b.name for b in st.trip.bubbles.values()]
            activity = recent_activity(store)
            city = st.trip.city
            seed = int(st.seed) + st.feedback_count
        llm = llm or LLMService()
        res = llm.call("bubble_suggest", {
            "city": city.title(),
            "existing": "\n".join(f"    {n}" for n in names),
            "activity": "\n".join(f"    {a}" for a in activity) or "    (nothing yet)",
        }, {"existing_names": names, "recent_titles": [a.split(": ", 1)[-1] for a in activity], "seed": seed})
        if not res.ok:
            return []
        made = register_bubbles(store, [Proposal(sb.tag) for sb in res.output.bubbles[:2]],  # type: ignore[attr-defined]
                                "bubble_suggest")
        return [b.id for b in made.created]
    except LLMConfigError:  # includes LLMBudgetError: skip silently
        return []
    except Exception:  # a background task must never take the app down
        return []
    finally:
        _RUNNING.release()
