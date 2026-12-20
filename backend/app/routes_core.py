"""Core routes (S1): state, trips, settings, bubble controls, undo."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import config, controls
from . import any_city
from .models import (
    Anchor, Bubble, BubbleStatusChangeEvent, Candidate, Card, ConstraintAddedEvent, ConstraintRemovedEvent,
    FieldNote, Profile, SettingChangeEvent, SubquestProof, Trip, TripCreatedEvent, TripSwitchedEvent,
)
from .badges import THEME_COLOR, THEMES, style_for
from .board import NO_INTERESTS_HINT
from .llm import LLMBudgetError, LLMConfigError
from .signals import constraint_from_text
from .stamp_art import TripStampStyle, active_modes, styles_by_quest
from .state import NothingToUndo, get_store, now_iso
from .trophies import Trophy, for_state as trophies_for_state
from .util import normalise_place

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
    proofs: list[SubquestProof] = []  # the trip's BeReal step photos (its gallery in Passport)


class ThemeInfo(BaseModel):
    id: str
    label: str
    color: str


class Landmark(BaseModel):
    name: str
    lat: float
    lng: float
    neighborhood: str = ""


OFFLINE_CITIES = "Other cities need the real map: set GEO_MOCK=0 in backend/.env and restart the backend."


class Destination(BaseModel):
    """A curated destination for the city picker."""

    key: str
    label: str
    country: str = ""
    region: str = ""
    custom: bool = False  # added by the traveller with the city search, not checked by hand


class StateView(BaseModel):
    profile: Profile
    trip: Trip
    trips: list[TripSummary]
    board: list[Card]  # the unanswered cards plus the ones accepted from this board, in place
    board_accepted: list[str] = []  # ids of the board's accepted cards: the card shows "Accepted"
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
    destinations: list[Destination] = []  # the curated cities, for the "Where are you travelling?" picker
    needs_destination: bool = False  # first run: show the destination picker before anything else
    needs_interests: bool = False  # interests were never given: ask "What are you into?" (once)
    trophies: list[Trophy] = []  # YouVersion-style badges, derived from stamps and photos
    stamp_styles: dict[str, TripStampStyle] = {}  # quest_id -> its trip's stamp style, picked in code
    stamp_art_modes: list[str] = []  # the AI stamp pictures drawn on Complete: STAMP_ART's, [] while the switch is off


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
                    proofs=t.proofs,
                )
                for t in st.trips.values()
            ],
            board=st.shown_board(),
            board_accepted=st.accepted_on_board(),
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
            destinations=destinations(),
            # never send an existing traveller back to the first screen: only a fresh install with nothing done yet,
            # or a trip whose city is no longer curated (a removed city file, an old CITY in .env)
            needs_destination=((not st.profile.destination_chosen and len(st.trips) == 1 and st.board_counter == 0
                                and not st.profile.interests_asked) or trip.city not in config.list_cities()),
            trophies=trophies_for_state(st),
            stamp_styles=styles_by_quest(st),
            stamp_art_modes=active_modes(st),
            needs_interests=not st.profile.interests_asked and not any(b.status == "active" for b in trip.bubbles.values()),
        )


def destinations() -> list[Destination]:
    s = config.get_settings()
    return list(_destinations(str(s.data_path), tuple(config.list_cities())))


@lru_cache(maxsize=8)
def _destinations(data_path: str, keys: tuple[str, ...]) -> tuple[Destination, ...]:
    """Read the city files once per data folder and list of cities, not on every /state."""
    out = []
    for key in keys:
        c = config.load_city(key)
        out.append(Destination(key=key, label=c.get("label") or key.replace("_", " ").title(), country=c.get("country", ""),
                               region=c.get("region", ""), custom=bool(c.get("custom"))))
    return tuple(out)


@router.get("/state", response_model=StateView)
def get_state() -> StateView:
    return build_state_view()


class TripRequest(BaseModel):
    trip_id: str | None = None  # switch to this trip
    name: str | None = None  # or create a new one (blank by default)
    city: str | None = None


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
            trip = Trip(  # the reducer hands it the traveller's interest set (one per person)
                trip_id=f"trip_{n}", name=(req.name or config.city_label(city)).strip(), city=city, created_at=now_iso(),
                learner=cur.learner, adaptability=cur.adaptability,
            )
            store.emit(TripCreatedEvent(trip=trip))
    return build_state_view()


class SettingsRequest(BaseModel):
    battery: Literal[1, 2, 3] | None = None
    adaptability: Literal["rigid", "balanced", "flexible"] | None = None
    mobility: Literal["neighbourhood", "nearby", "city", "region"] | None = None  # "How far will you go?"
    anchor: Anchor | None = None  # send null explicitly to clear
    learner: str | None = None
    city: str | None = None
    display_name: str | None = None
    ai_stamps: bool | None = None  # Developer Mode: draw the AI stamp pictures on Complete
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
        if req.ai_stamps is not None and req.ai_stamps != store.state.profile.ai_stamps:
            store.emit(SettingChangeEvent(setting="ai_stamps", value=req.ai_stamps))
        if req.add_constraint is not None and req.add_constraint.strip():
            store.emit(ConstraintAddedEvent(constraint=constraint_from_text(req.add_constraint)))
        if req.remove_constraint is not None:
            store.emit(ConstraintRemovedEvent(text=req.remove_constraint))
    return build_state_view()


@router.get("/cities/search", response_model=list[any_city.CityMatch])
def get_cities_search(q: str = "") -> list[any_city.CityMatch]:
    """"Another city": cities and towns with this name from the map, with region and country. Never calls the AI."""
    if config.get_settings().geo_mock:
        raise HTTPException(409, OFFLINE_CITIES)
    try:
        return any_city.search(q)
    except any_city.CitySearchError as e:
        raise HTTPException(503, str(e)) from None


@router.post("/cities", response_model=Destination)
def post_cities(req: any_city.CityMatch) -> Destination:
    """Add a city from the search: its file is written at once, its places and guide follow in the background. The app
    then chooses it like any other destination."""
    if config.get_settings().geo_mock:
        raise HTTPException(409, OFFLINE_CITIES)
    key = any_city.create(req)
    return next(d for d in destinations() if d.key == key)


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


@router.get("/places/search", response_model=list[Landmark])
def get_places_search(q: str = "") -> list[Landmark]:
    """'I'm near…' search: the city's landmarks whose name or alias contains the words typed, then one
    place found by the geocoder (cache → Photon → Nominatim, inside the city's box; mock mode: landmarks only).
    An area is fine as a starting point here. Never calls the AI."""
    from .board import make_geocoder
    from .verifier import match_landmark

    query = q.strip()
    if len(query) < 2:
        return []
    store = get_store()
    with store.lock:
        city_key = store.state.trip.city
    try:
        city = config.load_city(city_key)
    except FileNotFoundError:
        return []
    out: list[Landmark] = []
    words = normalise_place(query).split()

    def add(name: str, lat: float, lng: float, hood: str = "") -> None:
        if len(out) < 5 and normalise_place(name) not in {normalise_place(x.name) for x in out}:
            out.append(Landmark(name=name, lat=lat, lng=lng, neighborhood=hood))

    best = match_landmark(city, query)
    if best:
        add(best["name"], best["lat"], best["lng"], best.get("neighborhood", ""))
    for lm in city.get("landmarks", []):
        names = " ".join(normalise_place(n) for n in [lm["name"], *lm.get("aliases", [])])
        if all(w in names for w in words):
            add(lm["name"], lm["lat"], lm["lng"], lm.get("neighborhood", ""))
    if len(out) < 5:
        try:
            r = make_geocoder(city_key).geocode(query)
        except Exception:  # the network search is a bonus: the landmark matches are still answered
            r = None
        if r:
            add(r.osm_name or query, r.lat, r.lng)
    return out


@router.post("/undo", response_model=StateView)
def post_undo() -> StateView:
    store = get_store()
    try:
        store.undo()
    except NothingToUndo:
        raise HTTPException(409, "nothing to undo") from None
    return build_state_view()
