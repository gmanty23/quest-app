"""S5 routes: Trip DNA text, mission complete/abandon, stamp pinning, Field Notes, archetype."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import controls
from .bubbles import Proposal, register_bubbles
from .details import DetailsUnavailable, ensure_details
from .flows import UNSET, pre_classify, record_feedback, resolve_wildcard
from .llm import LLMConfigError, LLMService
from .models import (
    ArchetypeUpdatedEvent, Archetype, BubbleExtractedEvent, BubbleStatusChangeEvent, FieldNote, FieldNoteAnsweredEvent, HelpfulClickEvent,
    MissionAbandonedEvent, MissionCompletedEvent, NoteType, Stamp, StampPinChangeEvent, SubquestProof,
    SubquestProofEvent, SubquestProofRemovedEvent,
)
from .proofs import BadPhoto, decode_photo, photo_path, save_photo
from .routes_core import StateView, build_state_view, llm_http_error
from .stamp_art import ART_MODES, active_modes, generate_stamp_art
from .state import get_store, now_iso
from .pregen import pregenerate
from .suggest import maybe_suggest
from .util import bubble_id

router = APIRouter()


def _llm_guard(fn):
    try:
        return fn()
    except LLMConfigError as e:
        raise llm_http_error(e) from None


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
    with store.lock:  # snapshot only: the LLM call below runs without the lock (Phase 2 P2)
        existing = [{"id": b.id, "name": b.name} for b in store.state.trip.bubbles.values()]
    # TODO(prompt-review): DRAFT template prompts/bubble_extract.v1.txt
    res = _llm_guard(lambda: LLMService().call("bubble_extract", {
        "source": "trip_dna", "existing": "\n".join(f"    {b['id']}: {b['name']}" for b in existing),
        "message": req.text,
    }, {"existing": existing, "message": req.text, "source": "trip_dna"}))
    proposals: list[Proposal] = []
    with store.lock:
        trip = store.state.trip
        for it in res.output.bubbles:  # type: ignore[attr-defined]
            if it.merge_id and it.merge_id in trip.bubbles and not it.avoid:  # the LLM already matched an existing bubble
                store.emit(BubbleExtractedEvent(source="trip_dna", merge_id=it.merge_id))
                merged.append(trip.bubbles[it.merge_id].name)
            elif it.merge_id and it.merge_id in trip.bubbles and it.avoid:  # "I don't like hiking": that interest (#147)
                if trip.bubbles[it.merge_id].status != "avoided":
                    store.emit(BubbleStatusChangeEvent(bubble_id=it.merge_id, action="avoid"))
                    avoided.append(trip.bubbles[it.merge_id].name)
            elif it.new_tag:
                proposals.append(Proposal(it.new_tag, typed=True, avoid=it.avoid))
    # new tags: synonyms of existing bubbles merge into them (the original name stays), the rest become typed bubbles
    # with a theme (a bubble dropped earlier comes back when typed again). register_bubbles locks only around its writes.
    r = _llm_guard(lambda: register_bubbles(store, proposals, "trip_dna"))
    for b in r.created:
        (avoided if b.status == "avoided" else added).append(b.name)
    avoided += r.avoided
    merged += [original for _, original in r.merged]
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
    llm = LLMService()
    note = req.note.strip()
    with store.lock:  # validate + snapshot; the LLM calls run without the lock (Phase 2 P2)
        _active(store, quest_id)
        existing = [{"id": b.id, "name": b.name} for b in store.state.trip.bubbles.values()]
    wild = _llm_guard(lambda: resolve_wildcard(store, quest_id, "rate", None, None, UNSET, req.stars, req.save_pref, llm))
    proposals: list[Proposal] = []
    if note:  # the note is always mined for suggested bubbles (DECISIONS #33)
        res = _llm_guard(lambda: llm.call("bubble_extract", {
            "source": "passport_note", "existing": "\n".join(f"    {b['id']}: {b['name']}" for b in existing),
            "message": note,
        }, {"existing": existing, "message": note, "source": "passport_note"}))
        proposals = [Proposal(it.new_tag) for it in res.output.bubbles  # type: ignore[attr-defined]
                     if it.new_tag and not it.avoid and not it.merge_id]
    with store.lock:
        cand = _active(store, quest_id)  # re-check: completed twice by a double click?
        record_feedback(store, quest_id, "rate", stars=req.stars, save_pref=req.save_pref, llm=llm,  # no LLM call
                        wildcard=wild)
        stamp = Stamp(
            quest_id=quest_id, title=cand.title, city=store.state.trip.city, stars=req.stars, note=note, pinned=req.pin,
            badge_motto=cand.badge_motto, primary_bubble_id=cand.bubble_ids[0] if cand.bubble_ids else None,
            neighborhood=cand.neighborhood, osm_name=cand.osm_name, completed_at=now_iso(),
            started_at=store.state.trip.mission_started.get(quest_id, ""),  # time taken (DECISIONS #119)
            talk=cand.talk,  # the Local Tongue trophy (#124)
            trip_id=store.state.trip.trip_id,  # its trip's stamp style (#126)
        )
        store.emit(MissionCompletedEvent(quest_id=quest_id, stamp=stamp))  # not undoable: the stamp stays
    if proposals:
        _llm_guard(lambda: register_bubbles(store, proposals, "passport_note", llm))
    with store.lock:
        modes = active_modes(store.state)
    for mode in modes:  # the stamp's AI pictures, drawn after the reply (#126); the code stamp shows meanwhile
        bg.add_task(generate_stamp_art, store, quest_id, mode)
    bg.add_task(maybe_suggest, store)
    bg.add_task(pregenerate, store)
    return build_state_view()


class AbandonRequest(BaseModel):
    reason: str | None = None  # not_interested | too_far | too_expensive | raining | tired | battery | custom
    custom_text: str | None = None


@router.post("/missions/{quest_id}/abandon", response_model=StateView)
def post_abandon(quest_id: str, req: AbandonRequest, bg: BackgroundTasks) -> StateView:
    store = get_store()
    reason = req.reason or ("custom" if req.custom_text else None)
    with store.lock:
        _active(store, quest_id)
    cls = _llm_guard(lambda: pre_classify(store, quest_id, "abandon", reason, req.custom_text))  # without the lock
    wild = _llm_guard(lambda: resolve_wildcard(store, quest_id, "abandon", reason, req.custom_text, cls))
    with store.lock:
        _active(store, quest_id)
        record_feedback(store, quest_id, "abandon", reason=reason, custom_text=req.custom_text, classification=cls,
                        wildcard=wild)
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


@router.post("/stamps/{quest_id}/art/{mode}", response_model=StateView)
def post_stamp_art(quest_id: str, mode: str) -> StateView:
    """Draw (or draw again) a stamp's AI picture; mode is `full` (DECISIONS #126, #131). Waits for the image model;
    one real call (~$0.034). Works on stamps earned before #126 too."""
    if mode not in ART_MODES:
        raise HTTPException(422, "mode must be full")
    store = get_store()
    with store.lock:
        if quest_id not in {s.quest_id for s in store.state.profile.stamps}:
            raise HTTPException(404, "unknown stamp")
        if not store.state.profile.ai_stamps:
            raise HTTPException(409, "AI stamp pictures are off: turn them on in Developer Mode → System")
    if not _llm_guard(lambda: generate_stamp_art(store, quest_id, mode, redraw=True)):
        raise HTTPException(502, "the image model returned no picture; the code-drawn stamp stays")
    return build_state_view()


# ---- BeReal step proofs (a photo is required to tick a subquest) ------------------------------------
class ProofRequest(BaseModel):
    back: str  # data URL of the back-camera photo (required)
    front: str | None = None  # data URL of the front-camera selfie (optional: one-camera devices, file fallback)


def _step_of(store, quest_id: str, step: int):
    cand = _active(store, quest_id)
    if not 0 <= step < len(cand.subquests or []):
        raise HTTPException(404, "unknown step of this mission")
    return cand


@router.post("/missions/{quest_id}/subquests/{step}/proof", response_model=StateView)
def post_proof(quest_id: str, step: int, req: ProofRequest) -> StateView:
    """Tick one step of an active mission with a BeReal photo (back + optional selfie). A retake replaces the proof.
    Not a learning signal: nothing is sent to the learner or the LLM."""
    try:
        back = decode_photo(req.back)
        front = decode_photo(req.front) if req.front else None
    except BadPhoto as e:
        raise HTTPException(422, str(e)) from None
    store = get_store()
    with store.lock:
        cand = _step_of(store, quest_id, step)
        trip_id = store.state.trip.trip_id
        try:
            back_name = save_photo(trip_id, quest_id, step, "back", *back)
            front_name = save_photo(trip_id, quest_id, step, "front", *front) if front else None
        except BadPhoto as e:
            raise HTTPException(422, str(e)) from None
        store.emit(SubquestProofEvent(trip_id=trip_id, proof=SubquestProof(
            quest_id=quest_id, step=step, step_text=cand.subquests[step], quest_title=cand.title,
            place=cand.osm_name or cand.place_query, back=back_name, front=front_name, taken_at=now_iso(),
            prompt=cand.photo_prompts[step] if step < len(cand.photo_prompts) else "",
        )))
    return build_state_view()


@router.delete("/missions/{quest_id}/subquests/{step}/proof", response_model=StateView)
def delete_proof(quest_id: str, step: int) -> StateView:
    """Untick a proved step (its photo leaves the trip gallery)."""
    store = get_store()
    with store.lock:
        _step_of(store, quest_id, step)
        trip = store.state.trip
        if not any((p.quest_id, p.step) == (quest_id, step) for p in trip.proofs):
            raise HTTPException(404, "this step has no photo")
        store.emit(SubquestProofRemovedEvent(trip_id=trip.trip_id, quest_id=quest_id, step=step))
    return build_state_view()


@router.get("/photos/{trip_id}/{name}", response_class=FileResponse)
def get_photo(trip_id: str, name: str) -> FileResponse:
    p = photo_path(trip_id, name)
    if p is None:
        raise HTTPException(404, "unknown photo")
    return FileResponse(p, headers={"Cache-Control": "private, max-age=31536000, immutable"})  # names are content hashes


# ---- the full mission (two-stage generation, Phase 2 P4) ----------------------------------------------
@router.post("/quests/{quest_id}/details", response_model=StateView)
def post_quest_details(quest_id: str) -> StateView:
    """Write the full mission (lore, main mission, sub-quests, field notes) of one quest, once. A second call (or a call
    after the accept already wrote it) costs nothing and returns the stored mission."""
    store = get_store()
    try:
        _llm_guard(lambda: ensure_details(store, quest_id))
    except KeyError:
        raise HTTPException(404, "unknown quest") from None
    except DetailsUnavailable as e:
        raise HTTPException(503, str(e)) from None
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
    with store.lock:  # snapshot only: the LLM call runs without the lock (Phase 2 P2)
        st = store.state
        cand = st.candidates.get(req.quest_id)
        if cand is None:
            raise HTTPException(404, "unknown quest")
        cand = cand.model_copy(deep=True)
        notes = [n.title for n in cand.field_notes] + [n.title for n in st.extra_notes.get(req.quest_id, [])]
        city = st.trip.city
        helpful = dict(st.profile.helpful_counts)
        names = [b.name for b in st.trip.bubbles.values()]
    # TODO(prompt-review): DRAFT template prompts/field_note_answer.v2.txt
    res = _llm_guard(lambda: LLMService().call("field_note_answer", {
        "quest_title": cand.title, "quest_place": cand.place_query, "quest_city": city.title(),
        "quest_mission": cand.main_mission or cand.hook or "–", "quest_lore": cand.lore or "(not written yet)",
        "quest_notes": "; ".join(notes) or "none",
        "helpful_counts": ", ".join(f"{k} {v}" for k, v in helpful.items()),
        "question": req.question,
    }, {"question": req.question, "quest": cand.model_dump(), "helpful_counts": helpful, "existing_names": names}))
    if not res.ok:
        raise HTTPException(503, "The guide couldn't answer right now. Please try again.")
    out = res.output
    store.emit(FieldNoteAnsweredEvent(
        quest_id=req.quest_id, question=req.question,
        note=FieldNote(type=out.category, title=out.title, text=out.answer),  # type: ignore[attr-defined]
    ))
    if out.extracted_bubble:  # type: ignore[attr-defined]
        _llm_guard(lambda: register_bubbles(store, [Proposal(out.extracted_bubble)], "field_notes"))  # type: ignore[attr-defined]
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
    with store.lock:  # snapshot only: the LLM call runs without the lock (Phase 2 P2)
        trip = store.state.trip
        prof = store.state.profile
        act = sorted((b for b in trip.bubbles.values() if b.status == "active"), key=lambda b: (-b.theta, -b.v, b.name))[:5]
        names = [b.name for b in act]
        stamps = [s.title for s in prof.stamps if s.city == trip.city]  # this trip's memories
        current = trip.archetype.model_dump() if trip.archetype else None
    # TODO(prompt-review): DRAFT template prompts/archetype.v1.txt
    res = _llm_guard(lambda: LLMService().call("archetype", {
        "top_bubbles": "\n".join(f"    {n}" for n in names) or "    (none yet)",
        "stamps": "\n".join(f"    {t}" for t in stamps) or "    (none yet)",
    }, {"top_bubbles": names, "stamps": stamps, "current": current}))
    if not res.ok:
        raise HTTPException(503, "Couldn't update the archetype right now.")
    with store.lock:
        store.emit(ArchetypeUpdatedEvent(archetype=Archetype(title=res.output.title, bio=res.output.bio)))  # type: ignore[attr-defined]
    return build_state_view()
