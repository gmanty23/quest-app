"""S5 routes: Trip DNA text, mission complete/abandon, stamp pinning, Field Notes, archetype."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from . import controls
from .bubbles import add_suggested
from .flows import record_feedback
from .llm import LLMConfigError, LLMService
from .models import (
    ArchetypeUpdatedEvent, Archetype, BubbleExtractedEvent, FieldNote, FieldNoteAnsweredEvent, HelpfulClickEvent,
    MissionAbandonedEvent, MissionCompletedEvent, NoteType, Stamp, StampPinChangeEvent,
)
from .routes_core import StateView, build_state_view
from .state import get_store, now_iso
from .pregen import pregenerate
from .suggest import maybe_suggest
from .util import bubble_id

router = APIRouter()


def _llm_guard(fn):
    try:
        return fn()
    except LLMConfigError as e:
        raise HTTPException(503, str(e)) from None


# ---- Trip DNA text -------------------------------------------------------------------------------
class DnaTextRequest(BaseModel):
    text: str


class DnaTextResult(BaseModel):
    state: StateView
    added: list[str]  # new bubble names (active, typed by the user)
    merged: list[str]  # existing bubbles the text re-stated
    avoided: list[str]  # negative interests ('Avoid ...')


@router.post("/dna/text", response_model=DnaTextResult)
def post_dna_text(req: DnaTextRequest) -> DnaTextResult:
    if not req.text.strip():
        raise HTTPException(422, "text is empty")
    store = get_store()
    added: list[str] = []
    merged: list[str] = []
    avoided: list[str] = []
    with store.lock:
        trip = store.state.trip
        existing = [{"id": b.id, "name": b.name} for b in trip.bubbles.values()]
        # TODO(prompt-review): DRAFT template prompts/bubble_extract.v1.txt
        res = _llm_guard(lambda: LLMService().call("bubble_extract", {
            "source": "trip_dna", "existing": "\n".join(f"    {b['id']}: {b['name']}" for b in existing),
            "message": req.text,
        }, {"existing": existing, "message": req.text, "source": "trip_dna"}))
        for it in res.output.bubbles:  # type: ignore[attr-defined]
            if it.merge_id and it.merge_id in trip.bubbles and not it.avoid:
                store.emit(BubbleExtractedEvent(source="trip_dna", merge_id=it.merge_id))
                merged.append(trip.bubbles[it.merge_id].name)
            elif it.new_tag:
                name = it.new_tag.strip()
                bid = bubble_id(name)
                if bid in trip.bubbles and not it.avoid:  # same name typed again: treat as a re-type
                    store.emit(BubbleExtractedEvent(source="trip_dna", merge_id=bid))
                    merged.append(trip.bubbles[bid].name)
                elif bid not in trip.bubbles:  # (a bubble dropped earlier is re-added when the user types it)
                    b = controls.new_user_avoided(name, store._clock()) if it.avoid else controls.new_typed(name, store._clock())
                    store.emit(BubbleExtractedEvent(source="trip_dna", bubble=b))
                    (avoided if it.avoid else added).append(b.name)
    return DnaTextResult(state=build_state_view(), added=added, merged=merged, avoided=avoided)


# ---- missions ----------------------------------------------------------------------------------------
def _active(store, quest_id: str):
    if quest_id not in store.state.trip.active_missions:
        raise HTTPException(409, "quest is not an active mission")
    return store.state.candidates[quest_id]


class CompleteRequest(BaseModel):
    stars: int | None = None
    note: str = ""
    save_pref: bool = False
    pin: bool = False


@router.post("/missions/{quest_id}/complete", response_model=StateView)
def post_complete(quest_id: str, req: CompleteRequest, bg: BackgroundTasks) -> StateView:
    if req.stars is not None and not 1 <= req.stars <= 5:
        raise HTTPException(422, "stars must be 1-5")
    store = get_store()
    with store.lock:
        cand = _active(store, quest_id)
        llm = LLMService()
        _llm_guard(lambda: record_feedback(store, quest_id, "rate", stars=req.stars, save_pref=req.save_pref, llm=llm))
        note = req.note.strip()
        if note:  # the note is always mined for suggested bubbles (DECISIONS #33)
            existing = [{"id": b.id, "name": b.name} for b in store.state.trip.bubbles.values()]
            res = _llm_guard(lambda: llm.call("bubble_extract", {
                "source": "passport_note", "existing": "\n".join(f"    {b['id']}: {b['name']}" for b in existing),
                "message": note,
            }, {"existing": existing, "message": note, "source": "passport_note"}))
            for it in res.output.bubbles:  # type: ignore[attr-defined]
                if it.new_tag and not it.avoid and not it.merge_id:
                    add_suggested(store, it.new_tag, source="passport_note")
        stamp = Stamp(
            quest_id=quest_id, title=cand.title, city=store.state.trip.city, stars=req.stars, note=note, pinned=req.pin,
            badge_motto=cand.badge_motto, primary_bubble_id=cand.bubble_ids[0] if cand.bubble_ids else None,
            neighborhood=cand.neighborhood, osm_name=cand.osm_name, completed_at=now_iso(),
        )
        store.emit(MissionCompletedEvent(quest_id=quest_id, stamp=stamp))  # not undoable: the stamp stays
    bg.add_task(maybe_suggest, store)
    bg.add_task(pregenerate, store)
    return build_state_view()


class AbandonRequest(BaseModel):
    reason: str | None = None  # not_interested | too_far | too_expensive | raining | tired | battery | custom
    custom_text: str | None = None


@router.post("/missions/{quest_id}/abandon", response_model=StateView)
def post_abandon(quest_id: str, req: AbandonRequest, bg: BackgroundTasks) -> StateView:
    store = get_store()
    with store.lock:
        _active(store, quest_id)
        reason = req.reason or ("custom" if req.custom_text else None)
        _llm_guard(lambda: record_feedback(store, quest_id, "abandon", reason=reason, custom_text=req.custom_text))
        store.emit(MissionAbandonedEvent(quest_id=quest_id))
    bg.add_task(maybe_suggest, store)
    bg.add_task(pregenerate, store)
    return build_state_view()


@router.post("/stamps/{quest_id}/{action}", response_model=StateView)
def post_stamp_pin(quest_id: str, action: str) -> StateView:
    if action not in ("pin", "unpin"):
        raise HTTPException(422, "action must be pin or unpin")
    store = get_store()
    with store.lock:
        if quest_id not in {s.quest_id for s in store.state.profile.stamps}:
            raise HTTPException(404, "unknown stamp")
        store.emit(StampPinChangeEvent(quest_id=quest_id, pinned=(action == "pin")))
    return build_state_view()


# ---- Field Notes -------------------------------------------------------------------------------------
class AskRequest(BaseModel):
    quest_id: str
    question: str


@router.post("/field-notes/ask", response_model=StateView)
def post_ask(req: AskRequest) -> StateView:
    if not req.question.strip():
        raise HTTPException(422, "question is empty")
    store = get_store()
    with store.lock:
        st = store.state
        cand = st.candidates.get(req.quest_id)
        if cand is None:
            raise HTTPException(404, "unknown quest")
        # TODO(prompt-review): DRAFT template prompts/field_note_answer.v1.txt
        res = _llm_guard(lambda: LLMService().call("field_note_answer", {
            "quest_title": cand.title, "quest_place": cand.place_query, "quest_city": st.trip.city.title(),
            "quest_mission": cand.main_mission,
            "helpful_counts": ", ".join(f"{k} {v}" for k, v in st.profile.helpful_counts.items()),
            "question": req.question,
        }, {"question": req.question, "quest": cand.model_dump(), "helpful_counts": dict(st.profile.helpful_counts),
            "existing_names": [b.name for b in st.trip.bubbles.values()]}))
        if not res.ok:
            raise HTTPException(503, "The guide couldn't answer right now. Please try again.")
        out = res.output
        store.emit(FieldNoteAnsweredEvent(
            quest_id=req.quest_id, question=req.question,
            note=FieldNote(type=out.category, title=out.title, text=out.answer),  # type: ignore[attr-defined]
        ))
        if out.extracted_bubble:  # type: ignore[attr-defined]
            add_suggested(store, out.extracted_bubble, source="field_notes")  # type: ignore[attr-defined]
    return build_state_view()


class HelpfulRequest(BaseModel):
    category: NoteType
    quest_id: str | None = None


@router.post("/field-notes/helpful", response_model=StateView)
def post_helpful(req: HelpfulRequest) -> StateView:
    store = get_store()
    store.emit(HelpfulClickEvent(category=req.category, quest_id=req.quest_id))
    return build_state_view()


# ---- archetype (only from its own button, DECISIONS #44) ------------------------------------------------
@router.post("/archetype", response_model=StateView)
def post_archetype() -> StateView:
    store = get_store()
    with store.lock:
        trip = store.state.trip
        prof = store.state.profile
        act = sorted((b for b in trip.bubbles.values() if b.status == "active"), key=lambda b: (-b.theta, -b.v, b.name))[:5]
        names = [b.name for b in act]
        stamps = [s.title for s in prof.stamps if s.city == trip.city]  # this trip's memories
        # TODO(prompt-review): DRAFT template prompts/archetype.v1.txt
        res = _llm_guard(lambda: LLMService().call("archetype", {
            "top_bubbles": "\n".join(f"    {n}" for n in names) or "    (none yet)",
            "stamps": "\n".join(f"    {t}" for t in stamps) or "    (none yet)",
        }, {"top_bubbles": names, "stamps": stamps,
            "current": trip.archetype.model_dump() if trip.archetype else None}))
        if not res.ok:
            raise HTTPException(503, "Couldn't update the archetype right now.")
        store.emit(ArchetypeUpdatedEvent(archetype=Archetype(title=res.output.title, bio=res.output.bio)))  # type: ignore[attr-defined]
    return build_state_view()
