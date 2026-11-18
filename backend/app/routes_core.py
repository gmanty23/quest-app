"""Core routes (S1): state, trips, settings, bubble controls, undo."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import config, controls
from .models import (
    Anchor, Bubble, BubbleStatusChangeEvent, Candidate, Card, ConstraintAddedEvent, ConstraintRemovedEvent,
    FieldNote, Profile, SettingChangeEvent, Trip, TripCreatedEvent, TripSwitchedEvent,
)
from .badges import THEME_COLOR, THEMES, style_for
from .board import NO_INTERESTS_HINT
from .llm import LLMBudgetError, LLMConfigError
from .signals import constraint_from_text
from .state import NothingToUndo, get_store, now_iso

router = APIRouter()


def llm_http_error(e: LLMConfigError) -> HTTPException:
    """402 when the LLM budget is spent (the message says how to raise it), 503 for a missing key."""
    return HTTPException(402 if isinstance(e, LLMBudgetError) else 503, str(e))


class TripSummary(BaseModel):
    """One row of Past Trip Loadouts. Its bubbles and archetype are the trip's saved 'final DNA' (a memory)."""

    trip_id: str
    name: str
    city: str
    created_at: str
    n_bubbles: int
    n_stamps: int
    archetype_title: str | None = None
    bubble_names: list[str] = []  # non-avoided bubbles, strongest first


class ThemeInfo(BaseModel):
    id: str
    label: str
    color: str


class Landmark(BaseModel):
    name: str
    lat: float
    lng: float
    neighborhood: str = ""


class StateView(BaseModel):
    profile: Profile
    trip: Trip
    trips: list[TripSummary]
    board: list[Card]
    board_meta: dict
    active_missions: list[Candidate]
    extra_notes: dict[str, list[FieldNote]]
    cities: list[str]
    landmarks: list[Landmark]
    city_center: Anchor | None = None
    llm_mock: bool
    geo_mock: bool
    can_undo: bool
    last_feedback_id: str | None
    event_count: int
    learners: list[str]
    bubble_styles: dict[str, dict[str, str]]  # per bubble: icon, color, theme, theme_color
    themes: list[ThemeInfo]
    board_hint: str | None = None  # set when the trip has no interests yet (no board can be written)


def build_state_view() -> StateView:
    from learners import LEARNERS

    store = get_store()
    s = config.get_settings()
    with store.lock:
        st = store.state
        trip = st.trip
        try:
            city = config.load_city(trip.city)
        except FileNotFoundError:
            city = {"landmarks": [], "center": None}
        c = city.get("center")
        return StateView(
            profile=st.profile,
            trip=trip,
            trips=[
                TripSummary(
                    trip_id=t.trip_id, name=t.name, city=t.city, created_at=t.created_at,
                    n_bubbles=len(t.bubbles),
                    n_stamps=sum(1 for x in st.profile.stamps if x.city == t.city),
                    archetype_title=t.archetype.title if t.archetype else None,
                    bubble_names=[b.name for b in sorted(t.bubbles.values(), key=lambda b: (-b.theta, b.name))
                                  if b.status != "avoided"],
                )
                for t in st.trips.values()
            ],
            board=st.visible_board(),
            board_meta=st.board_meta,
            active_missions=[st.candidates[q] for q in trip.active_missions if q in st.candidates],
            extra_notes=st.extra_notes,
            cities=config.list_cities(),
            landmarks=[Landmark(**{k: lm[k] for k in ("name", "lat", "lng")}, neighborhood=lm.get("neighborhood", ""))
                       for lm in city.get("landmarks", [])],
            city_center=Anchor(lat=c["lat"], lng=c["lng"], label=city.get("label", "")) if c else None,
            llm_mock=s.llm_mock,
            geo_mock=s.geo_mock,
            can_undo=store.can_undo(),
            last_feedback_id=store.undoable_target(),
            event_count=len(store.events),
            learners=sorted(LEARNERS),
            bubble_styles={b.id: {**style_for(b.name), "theme": b.theme, "theme_color": THEME_COLOR.get(b.theme, THEME_COLOR["other"])}
                           for b in trip.bubbles.values()},
            themes=[ThemeInfo(**t) for t in THEMES],
            board_hint=None if any(b.status == "active" for b in trip.bubbles.values()) else NO_INTERESTS_HINT,
        )


@router.get("/state", response_model=StateView)
def get_state() -> StateView:
    return build_state_view()


class TripRequest(BaseModel):
    trip_id: str | None = None  # switch to this trip
    name: str | None = None  # or create a new one (blank by default)
    city: str | None = None
    copy_from_trip_id: str | None = None  # "Load interests from…": copy that trip's bubbles (taste kept, v/d reset)


@router.post("/trips", response_model=StateView)
def post_trips(req: TripRequest) -> StateView:
    store = get_store()
    with store.lock:
        if req.trip_id:
            if req.trip_id not in store.state.trips:
                raise HTTPException(404, "unknown trip")
            store.emit(TripSwitchedEvent(trip_id=req.trip_id))
        else:
            city = (req.city or store.state.trip.city).lower()
            if city not in config.list_cities():
                raise HTTPException(422, f"unknown city '{city}'")
            n = len(store.state.trips) + 1
            cur = store.state.trip
            bubbles = {}
            if req.copy_from_trip_id:
                src = store.state.trips.get(req.copy_from_trip_id)
                if src is None:
                    raise HTTPException(404, "unknown trip to copy interests from")
                bubbles = controls.copy_bubbles(src)  # DECISIONS #57
            trip = Trip(
                trip_id=f"trip_{n}", name=(req.name or city.title()).strip(), city=city, created_at=now_iso(),
                bubbles=bubbles, learner=cur.learner, adaptability=cur.adaptability,
            )
            store.emit(TripCreatedEvent(trip=trip))
    return build_state_view()


class SettingsRequest(BaseModel):
    battery: Literal[1, 2, 3] | None = None
    adaptability: Literal["rigid", "balanced", "flexible"] | None = None
    mobility: Literal["street", "neighbourhood", "city", "region"] | None = None  # "How far will you go?"
    anchor: Anchor | None = None  # send null explicitly to clear
    learner: str | None = None
    city: str | None = None
    display_name: str | None = None
    add_constraint: str | None = None
    remove_constraint: str | None = None


@router.post("/settings", response_model=StateView)
def post_settings(req: SettingsRequest) -> StateView:
    from learners import LEARNERS

    store = get_store()
    given = req.model_fields_set
    with store.lock:
        if req.learner is not None and req.learner not in LEARNERS:
            raise HTTPException(422, f"unknown learner '{req.learner}'")
        if req.city is not None and req.city.lower() not in config.list_cities():
            raise HTTPException(422, f"unknown city '{req.city}'")
        if req.battery is not None:
            store.emit(SettingChangeEvent(setting="battery", value=req.battery))
        if req.adaptability is not None:
            store.emit(SettingChangeEvent(setting="adaptability", value=req.adaptability))
        if req.mobility is not None:
            store.emit(SettingChangeEvent(setting="mobility", value=req.mobility))
        if "anchor" in given:
            store.emit(SettingChangeEvent(setting="anchor", value=req.anchor.model_dump() if req.anchor else None))
        if req.learner is not None:
            store.emit(SettingChangeEvent(setting="learner", value=req.learner))
        if req.city is not None:
            store.emit(SettingChangeEvent(setting="city", value=req.city.lower()))
        if req.display_name is not None and req.display_name.strip():
            store.emit(SettingChangeEvent(setting="display_name", value=req.display_name.strip()))
        if req.add_constraint is not None and req.add_constraint.strip():
            store.emit(ConstraintAddedEvent(constraint=constraint_from_text(req.add_constraint)))
        if req.remove_constraint is not None:
            store.emit(ConstraintRemovedEvent(text=req.remove_constraint))
    return build_state_view()


@router.post("/bubbles/{bubble_id}/{action}", response_model=StateView)
def post_bubble_action(bubble_id: str, action: Literal["keep", "restore", "drop"]) -> StateView:
    """keep: suggested -> active. restore: avoided -> active. drop: remove from THIS trip (no negative meaning,
    not a learning signal; Undo brings it back)."""
    store = get_store()
    with store.lock:
        b = store.state.trip.bubbles.get(bubble_id)
        if b is None:
            raise HTTPException(404, "unknown bubble")
        store.emit(BubbleStatusChangeEvent(bubble_id=bubble_id, action=action,
                                           snapshot=b.model_copy(deep=True) if action == "drop" else None))
    return build_state_view()


@router.post("/undo", response_model=StateView)
def post_undo() -> StateView:
    store = get_store()
    try:
        store.undo()
    except NothingToUndo:
        raise HTTPException(409, "nothing to undo") from None
    return build_state_view()
