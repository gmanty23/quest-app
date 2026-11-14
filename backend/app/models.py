"""Pydantic v2 data model (SKELETON_SPEC §3 + DECISIONS #28-#45 amendments)."""
from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field

Status = Literal["active", "suggested", "avoided"]
Origin = Literal["user_explicit", "ai_inferred", "wildcard_probe"]
ConstraintKind = Literal["raining", "tired", "too_far", "budget_only", "soft"]
NoteType = Literal["LORE", "HINT", "SURVIVAL"]
FeedbackKind = Literal["accept", "decline", "rate", "save", "abandon"]


class Bubble(BaseModel):
    id: str  # slug, e.g. "b_night_markets"
    name: str
    theta: float = Field(default=0.0, ge=-2.0, le=2.0)  # written ONLY by learners and explicit user controls
    v: float = 1.0  # precision; uncertainty = 1/sqrt(v); written only by learners
    d: int = 0  # consecutive "not interested" declines on 1-bubble quests (learner-owned)
    status: Status
    origin: Origin
    created_at: str = ""


class Anchor(BaseModel):
    lat: float
    lng: float
    label: str


class Constraint(BaseModel):
    """A session constraint. Known kinds are hard filters in code; 'soft' is a prompt hint only (#32)."""

    text: str
    kind: ConstraintKind = "soft"


class ConstraintEntry(BaseModel):
    """Frequent-constraints library entry (profile-level)."""

    text: str
    kind: ConstraintKind = "soft"
    uses: int = 1
    last_used: str = ""


class FieldNote(BaseModel):
    type: NoteType
    title: str
    text: str


class Trip(BaseModel):  # a "loadout"; Past Trip Loadouts = other Trips
    trip_id: str
    name: str = ""
    city: str
    created_at: str = ""
    enabled_bubble_ids: list[str] = []  # × mutes a bubble for this trip only
    anchor: Anchor | None = None
    session_constraints: list[Constraint] = []
    social_battery: Literal[1, 2, 3] = 2
    adaptability: Literal["rigid", "balanced", "flexible"] = "balanced"  # used by learners later
    learner: str = "passthrough"
    seen_places: list[str] = []  # normalised place_query strings
    active_missions: list[str] = []  # quest_ids


class Candidate(BaseModel):  # validated LLM quest
    quest_id: str
    title: str
    place_query: str
    neighborhood: str = ""
    bubble_ids: list[str]  # 1 or 2
    llm_role: Literal["exploit", "probe"]
    summary: str = ""
    main_mission: str
    subquests: list[str] = []
    indoor: bool = False
    social_level: Literal[1, 2, 3] = 2
    cost_tier: Literal["free", "budget", "mid", "high"] = "budget"
    badge_motto: str = ""
    field_notes: list[FieldNote] = []
    lat: float | None = None
    lng: float | None = None
    distance_km: float | None = None
    osm_name: str | None = None


class Card(BaseModel):
    candidate: Candidate
    role: Literal["exploit", "probe"]
    p: float | None = None  # fit estimate 0..1; None when the learner has none (passthrough)
    u: float | None = None  # uncertainty, if the learner has one
    why: str  # "Because: A + B" / "Testing: C"; built in code


class Stamp(BaseModel):
    quest_id: str
    title: str
    city: str
    stars: int | None = None
    note: str = ""
    pinned: bool = False
    badge_motto: str = ""
    primary_bubble_id: str | None = None
    neighborhood: str = ""
    osm_name: str | None = None
    completed_at: str = ""


class Archetype(BaseModel):
    title: str
    bio: str


class Profile(BaseModel):  # global, carries across trips
    display_name: str = "Alice M."
    bubbles: dict[str, Bubble] = {}
    helpful_counts: dict[str, int] = {"LORE": 0, "HINT": 0, "SURVIVAL": 0}
    stamps: list[Stamp] = []
    archetype: Archetype | None = None
    archetype_needs_refresh: bool = False
    constraint_library: list[ConstraintEntry] = []


class ReasonPart(BaseModel):
    """One part of a classified free-text decline reason (LLM `decline_reason`)."""

    kind: Literal["SITUATIONAL", "TASTE_DISLIKE"]
    text: str
    constraint: ConstraintKind | None = None
    avoid_theme: str | None = None


class BubbleDelta(BaseModel):
    """Per-bubble change written by a learner (LEARNER_UPDATE)."""

    bubble_id: str
    dtheta: float = 0.0
    dv: float = 0.0
    dd: int = 0  # change to the decline counter d
    reset_d: bool = False
    status: Status | None = None


# ---- Events (one JSON line each in data/events.jsonl) ---------------------------------------
class _Ev(BaseModel):
    id: str = ""
    t: str = ""
    caused_by: str | None = None  # id of the event that triggered this one (Undo removes both)


class FeedbackEvent(_Ev):
    type: Literal["FEEDBACK"] = "FEEDBACK"
    quest_id: str
    bubble_ids: list[str] = []
    kind: FeedbackKind
    y: float | None = None
    reason: str | None = None
    custom_text: str | None = None
    stars: int | None = None
    learner: str = "passthrough"
    shown_with: list[str] = []  # quest_ids on the board when answered


class LearnerUpdateEvent(_Ev):
    type: Literal["LEARNER_UPDATE"] = "LEARNER_UPDATE"
    learner: str
    deltas: list[BubbleDelta] = []


class ConstraintAddedEvent(_Ev):
    type: Literal["CONSTRAINT_ADDED"] = "CONSTRAINT_ADDED"
    constraint: Constraint


class ConstraintRemovedEvent(_Ev):
    type: Literal["CONSTRAINT_REMOVED"] = "CONSTRAINT_REMOVED"
    text: str


class BubbleExtractedEvent(_Ev):
    type: Literal["BUBBLE_EXTRACTED"] = "BUBBLE_EXTRACTED"
    source: str  # trip_dna | passport_note | field_notes | decline | bubble_suggest | wildcard
    bubble: Bubble | None = None  # a new bubble
    merge_id: str | None = None  # an existing bubble re-typed by the user


class BubbleStatusChangeEvent(_Ev):
    type: Literal["BUBBLE_STATUS_CHANGE"] = "BUBBLE_STATUS_CHANGE"
    bubble_id: str
    action: Literal["keep", "restore", "mute", "unmute", "drop"]


class SettingChangeEvent(_Ev):
    type: Literal["SETTING_CHANGE"] = "SETTING_CHANGE"
    setting: Literal["battery", "adaptability", "anchor", "learner", "city", "display_name"]
    value: Any = None


class HelpfulClickEvent(_Ev):
    type: Literal["HELPFUL_CLICK"] = "HELPFUL_CLICK"
    category: NoteType
    quest_id: str | None = None


class MissionAcceptedEvent(_Ev):
    type: Literal["MISSION_ACCEPTED"] = "MISSION_ACCEPTED"
    quest_id: str


class MissionAbandonedEvent(_Ev):
    type: Literal["MISSION_ABANDONED"] = "MISSION_ABANDONED"
    quest_id: str


class MissionCompletedEvent(_Ev):
    type: Literal["MISSION_COMPLETED"] = "MISSION_COMPLETED"
    quest_id: str
    stamp: Stamp


class StampPinChangeEvent(_Ev):
    type: Literal["STAMP_PIN_CHANGE"] = "STAMP_PIN_CHANGE"
    quest_id: str
    pinned: bool


class BoardShownEvent(_Ev):
    type: Literal["BOARD_SHOWN"] = "BOARD_SHOWN"
    learner: str = "passthrough"
    cards: list[Card] = []
    candidates: list[Candidate] = []  # the validated candidate set
    scores: dict[str, float] = {}
    sent_bubble_ids: list[str] = []
    audit: list[dict] = []  # verification audit rows
    cost_usd: float = 0.0
    latency_s: float = 0.0
    prompt_version: str = ""
    note: str = ""  # e.g. "only 3 valid candidates; press Refresh"


class FieldNoteAnsweredEvent(_Ev):
    type: Literal["FIELD_NOTE_ANSWERED"] = "FIELD_NOTE_ANSWERED"
    quest_id: str
    question: str
    note: FieldNote


class ArchetypeUpdatedEvent(_Ev):
    type: Literal["ARCHETYPE_UPDATED"] = "ARCHETYPE_UPDATED"
    archetype: Archetype


class TripCreatedEvent(_Ev):
    type: Literal["TRIP_CREATED"] = "TRIP_CREATED"
    trip: Trip


class TripSwitchedEvent(_Ev):
    type: Literal["TRIP_SWITCHED"] = "TRIP_SWITCHED"
    trip_id: str


class UndoEvent(_Ev):
    type: Literal["UNDO"] = "UNDO"
    target_id: str


Event = Annotated[
    Union[
        FeedbackEvent, LearnerUpdateEvent, ConstraintAddedEvent, ConstraintRemovedEvent, BubbleExtractedEvent,
        BubbleStatusChangeEvent, SettingChangeEvent, HelpfulClickEvent, MissionAcceptedEvent,
        MissionAbandonedEvent, MissionCompletedEvent, StampPinChangeEvent, BoardShownEvent,
        FieldNoteAnsweredEvent, ArchetypeUpdatedEvent, TripCreatedEvent, TripSwitchedEvent, UndoEvent,
    ],
    Field(discriminator="type"),
]
