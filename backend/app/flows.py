"""Shared feedback flow: classify -> signal -> FEEDBACK event -> caused events -> learner.update.

Used by /feedback (accept, decline) and, in S5, by abandon and complete (rating).
"""
from __future__ import annotations

import numpy as np

from .board import build_history
from .llm import LLMService
from .models import (
    BubbleDelta, ConstraintAddedEvent, Constraint, FeedbackEvent, LearnerUpdateEvent, ReasonPart, SettingChangeEvent,
)
from .selection import select_prompt_bubbles
from .signals import Signal, feedback_signal
from .state import Store


def classify_custom(llm: LLMService, cand, text: str) -> list[ReasonPart] | None:
    """LLM decline_reason for free text. None when the LLM failed (the signal then falls back to a soft hint)."""
    # TODO(prompt-review): DRAFT template prompts/decline_reason.v1.txt
    res = llm.call("decline_reason", {
        "quest_title": cand.title, "quest_place": cand.place_query,
        "quest_bubbles": ", ".join(cand.bubble_ids), "text": text,
    }, {"text": text})
    if not res.ok:
        return None
    return [ReasonPart(kind=p.kind, text=p.text, constraint=p.constraint, avoid_theme=p.avoid_theme)
            for p in res.output.parts]  # type: ignore[attr-defined]


UNSET = object()  # "not classified yet" (None means "the LLM failed")


def needs_classification(kind: str, reason: str | None, custom_text: str | None) -> bool:
    return kind in ("decline", "abandon") and reason == "custom" and bool(custom_text)


def pre_classify(store: Store, quest_id: str, kind: str, reason: str | None, custom_text: str | None,
                 llm: LLMService | None = None):
    """Run the decline_reason LLM call BEFORE taking the store lock (Phase 2 P2: no LLM call under the lock).
    Returns the classification to pass to record_feedback, or UNSET when none is needed."""
    if not needs_classification(kind, reason, custom_text):
        return UNSET
    with store.lock:
        cand = store.state.candidates[quest_id].model_copy()
    return classify_custom(llm or LLMService(), cand, custom_text or "")


def record_feedback(store: Store, quest_id: str, kind: str, *, reason: str | None = None, custom_text: str | None = None,
                    stars: int | None = None, save_pref: bool = False, llm: LLMService | None = None,
                    classification=UNSET):
    """Returns (FEEDBACK event | None, Signal). None when there is nothing to record (rating with no stars/save).
    Routes pass `classification` from `pre_classify` so no LLM call runs under the lock; without it (tests, scripts)
    the classification is made here."""
    from learners import make_learner
    from learners.base import Feedback

    if classification is UNSET and needs_classification(kind, reason, custom_text):
        classification = pre_classify(store, quest_id, kind, reason, custom_text, llm)
    if classification is UNSET:
        classification = None
    with store.lock:
        st = store.state
        cand = st.candidates[quest_id]
        sig: Signal = feedback_signal(kind, reason, stars=stars, save_pref=save_pref, custom_text=custom_text,
                                      classification=classification)
        if kind in ("rate", "save") and sig.y is None:
            return None, sig
        trip = st.trip
        fb_kind = "save" if (kind == "rate" and save_pref) else kind
        fb = store.emit(FeedbackEvent(
            quest_id=quest_id, bubble_ids=list(cand.bubble_ids), kind=fb_kind, y=sig.y, reason=reason,
            custom_text=custom_text, stars=stars, learner=trip.learner,
            shown_with=[c.candidate.quest_id for c in st.visible_board()],
        ))
        for c in sig.constraints:
            store.emit(ConstraintAddedEvent(constraint=c), caused_by=fb.id)
        for theme in sig.avoid_themes:  # taste dislike: kept as a soft hint, undoable (OPEN_QUESTIONS)
            store.emit(ConstraintAddedEvent(constraint=Constraint(text=f"Avoid {theme}", kind="soft")), caused_by=fb.id)
        if sig.battery_delta:
            new = max(1, min(3, trip.social_battery + sig.battery_delta))
            if new != trip.social_battery:
                store.emit(SettingChangeEvent(setting="battery", value=new), caused_by=fb.id)
        learner = make_learner(trip.learner)
        pb = select_prompt_bubbles(trip, st.board_counter)

        def sink(name: str, deltas: list[BubbleDelta]) -> None:
            if deltas:
                store.emit(LearnerUpdateEvent(learner=name, deltas=deltas), caused_by=fb.id)

        hist = build_history(store, np.random.default_rng([int(st.seed), st.board_counter, st.feedback_count]),
                             {b.id for b in pb.favourites}, {b.id for b in pb.probes}, sink)
        learner.update(Feedback(quest_id, list(cand.bubble_ids), fb_kind, sig.y, list(fb.shown_with)), hist)
        return fb, sig
