"""Pydantic v2 data model (SKELETON_SPEC §3 + DECISIONS #28-#45 amendments)."""
from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field, field_validator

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
    theme: str = ""  # one of badges.THEME_IDS; "" = none recorded yet (old logs): the reducer fills it from the keyword lookup
    aliases: list[str] = []  # other names that were judged to mean the same thing and were merged into this bubble
    related_to: list[str] = []  # "because you like ...": ids of the bubbles this suggestion is related to
    because: str = ""  # human-readable reason for related_to
    # a wildcard the traveller declined as "not interested": kept as a suggestion (evidence for learners) but NOT used as
    # a probe until a learner update, Keep, Restore or re-typing touches it (Phase 2 P3, DECISIONS #76)
    probe_hold: bool = False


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
    # SURVIVAL language help (Phase 2 P4, DECISIONS #100): a short phrase in the city's language, its romanisation and its
    # English meaning. The field names are historical (old events replay): phrase_zh = the phrase in the local script,
    # phrase_pinyin = its romanisation (pinyin, romaji...), phrase_lang = its BCP 47 tag; None = zh-Hant (older notes).
    phrase_zh: str | None = None
    phrase_pinyin: str | None = None
    phrase_en: str | None = None
    phrase_lang: str | None = None
    source_ids: list[str] = []  # the sources (MissionDetails.sources ids) a specific fact comes from


class SourceRef(BaseModel):
    """A live source a quest or mission cites (Wikipedia / web), shown to the traveller (DECISIONS #85)."""

    id: str
    title: str
    url: str
    kind: str = "wikipedia"  # wikipedia | web | event (an event happening today, DECISIONS #87)
    text: str = ""  # web / event only: what the source said (event dates and times exactly as its page states them)


class PlacePhoto(BaseModel):
    """A free photo of the quest's place from Wikimedia Commons, shown with its credit (DECISIONS #101). Chosen by code
    (the city's landmark photo, or the lead image of the place's Wikipedia article), never by the AI."""

    url: str  # a ~640 px thumbnail on upload.wikimedia.org
    page_url: str  # the Commons file page (author, licence, full size)
    artist: str = ""  # plain text
    license: str = ""  # e.g. "CC BY-SA 4.0"
    license_url: str = ""
    article: str = ""  # the Wikipedia article the photo illustrates


class StepPhrase(BaseModel):
    """A phrase card for a step where the traveller speaks (DECISIONS #123): what to say in the city's language, its
    romanisation and meaning, and a typical reply to listen for. Checked in code (details.clean_step_phrases)."""

    step: int  # index in the mission's subquests
    local: str
    romanised: str
    en: str
    hear_local: str | None = None
    hear_romanised: str | None = None
    hear_en: str | None = None
    lang: str | None = None  # BCP 47 tag of the city's language (for the browser's read-aloud)


class MissionDetails(BaseModel):
    """The full mission written by quest_details (Phase 2 P4). Stored in a QUEST_DETAILS_WRITTEN event."""

    lore: str
    main_mission: str
    subquests: list[str] = []
    field_notes: list[FieldNote] = []
    sources: list[SourceRef] = []  # what the mission was written from (cited [S#] in the text)
    photo: PlacePhoto | None = None  # a photo of the place, chosen by code (DECISIONS #101); None in older events
    photo_prompts: list[str] = []  # one BeReal photo idea per subquest (quest_details v5; [] in older events, #120)
    step_phrases: list[StepPhrase] = []  # phrase cards for the steps where the traveller speaks (v6, DECISIONS #123)


class SubquestProof(BaseModel):
    """A BeReal-style proof that one step of a mission was done: a back-camera photo, plus a selfie from the front camera
    taken a moment later. The image files live in data/photos/<trip_id>/ (gitignored); the event keeps only their names.
    Not a learning signal (photos are never read by a learner or the LLM)."""

    quest_id: str
    step: int  # index in the mission's subquests
    step_text: str  # the step's wording when the photo was taken
    quest_title: str = ""
    place: str = ""  # osm_name or place_query, for the gallery caption
    prompt: str = ""  # the BeReal photo prompt shown for this step (DECISIONS #120)
    back: str  # file name of the main (back-camera) photo
    front: str | None = None  # file name of the selfie; None when only one camera was available
    taken_at: str = ""


class Archetype(BaseModel):
    title: str
    bio: str


class Trip(BaseModel):  # a "loadout"; Past Trip Loadouts = other Trips. Each trip OWNS its bubble set (DECISIONS #56)
    trip_id: str
    name: str = ""
    city: str
    created_at: str = ""
    bubbles: dict[str, Bubble] = {}  # theta / v / d / status live here, per trip
    dropped: list[str] = []  # slugs dropped from THIS trip: never re-suggested here (no negative meaning); typing re-adds
    archetype: Archetype | None = None  # the trip's saved "final DNA" summary; changes only on the user's button
    archetype_needs_refresh: bool = False
    top3_ids: list[str] = []  # snapshot of the top-3 active bubbles, used to flag archetype drift
    anchor: Anchor | None = None
    session_constraints: list[Constraint] = []
    social_battery: Literal[1, 2, 3] = 2
    mobility: Literal["neighbourhood", "nearby", "city", "region"] = "city"  # "How far will you go?" (DECISIONS #82, #103)
    adaptability: Literal["rigid", "balanced", "flexible"] = "balanced"  # used by learners later
    learner: str = "passthrough"
    seen_places: list[str] = []  # normalised place_query strings
    seen_points: list[list[float]] = []  # [lat, lng] of answered venues: a name in Han characters gives no key (#115)
    active_missions: list[str] = []  # quest_ids
    mission_started: dict[str, str] = {}  # quest_id -> when it was accepted (the active-mission timer, DECISIONS #119)
    proofs: list[SubquestProof] = []  # BeReal photos of this trip's mission steps, oldest first (the trip gallery)

    @field_validator("mobility", mode="before")
    @classmethod
    def _legacy_mobility(cls, v):  # an old state cache or seed with "street" (removed, DECISIONS #103); = mobility.LEGACY
        return "neighbourhood" if v == "street" else v


class Candidate(BaseModel):  # validated LLM quest
    quest_id: str
    title: str
    place_query: str
    neighborhood: str = ""
    bubble_ids: list[str]  # 1-3 (exploit / probe, DECISIONS #81); [] for a wildcard
    inferred_bubble_ids: list[str] = []  # the ones code matched from the quest's text (the model left them out)
    llm_role: Literal["exploit", "probe", "wildcard"]
    talk: bool = False  # a "Speak local" conversation quest (DECISIONS #123); never shown at social battery 1
    new_tag: str | None = None  # wildcard only: the brand-new interest this quest tests
    summary: str = ""
    hook: str = ""  # stage 1: the short card text (Phase 2 P4)
    angle: str = ""  # the specific link between the place and the interest (DECISIONS #85)
    sources: list[SourceRef] = []  # the research sources the card's angle cites
    lore: str = ""  # stage 2: the story paragraph, filled when the details are written
    photo: PlacePhoto | None = None  # a photo of the place with its credit (DECISIONS #101); landmarks get it on the board
    photo_prompts: list[str] = []  # one BeReal photo idea per subquest, same order (AI or code fallback, DECISIONS #120)
    step_phrases: list[StepPhrase] = []  # phrase cards for the steps where the traveller speaks (DECISIONS #123)
    est_min: int | None = None  # time estimate in minutes, computed in code (app/timing.py, DECISIONS #119)
    est_max: int | None = None
    has_details: bool = False  # True once QUEST_DETAILS_WRITTEN filled lore / main_mission / subquests / field_notes
    main_mission: str = ""  # stage 2 (old boards: written by quest_batch v1/v2)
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
    place_approx: bool = False  # the map did not find the place: lat/lng are its neighbourhood's centre (DECISIONS #132)
    # every name this venue goes by (normalised place_query, the map's name, the city landmark it is), set by the verifier;
    # all of them become "seen" when the quest is answered, so the same venue under another name is not offered again (#109)
    venue_keys: list[str] = []


class Card(BaseModel):
    candidate: Candidate
    role: Literal["exploit", "probe", "wildcard"]  # wildcard: added by the skeleton after learner.select (Phase 2 P3)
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
    talk: bool = False  # a "Speak local" mission (the Local Tongue trophy, DECISIONS #124)
    started_at: str = ""  # when the mission was accepted: time taken = completed_at - started_at
    completed_at: str = ""
    trip_id: str = ""  # the trip it was earned in: its stamp style (DECISIONS #126); "" for stamps before #126
    art: dict[str, str] = {}  # stamp art variant (hybrid | full) -> image file in data/photos/<trip_id>/ (#126)


class Profile(BaseModel):  # about the PERSON (the interest set is per person too, carried by the current trip: #95)
    display_name: str = "Alice M."
    helpful_counts: dict[str, int] = {"LORE": 0, "HINT": 0, "SURVIVAL": 0}
    stamps: list[Stamp] = []
    constraint_library: list[ConstraintEntry] = []
    # first-run flow (DECISIONS #97): set by the reducer, so replay rebuilds them
    destination_chosen: bool = False  # a city was picked (first-run screen or a trip created)
    interests_asked: bool = False  # the traveller has given interests once (typed in Trip DNA, or the seed had some)
    # Developer Mode switch (DECISIONS #128, #131): draw the AI stamp picture on Complete (~$0.034 each in real mode).
    # STAMP_ART=off turns the drawing off for the whole install.
    ai_stamps: bool = True  # on by default since #131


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
    source: str  # trip_dna | passport_note | field_notes | bubble_suggest | wildcard | wildcard_decline
    bubble: Bubble | None = None  # a new bubble
    merge_id: str | None = None  # an existing bubble re-typed by the user
    alias: str | None = None  # a name judged to mean the same as the target bubble: remembered there, no bubble is created
    alias_of: str | None = None  # AI-sourced synonym of an existing bubble: only the alias is added (no re-type)


class BubbleStatusChangeEvent(_Ev):
    type: Literal["BUBBLE_STATUS_CHANGE"] = "BUBBLE_STATUS_CHANGE"
    bubble_id: str
    # mute / unmute are legacy (pre-v2 logs): ignored on replay. drop = remove from this trip, no learning signal.
    # avoid = the user typed a dislike of this existing interest (DECISIONS #147): avoided, undoable
    action: Literal["keep", "restore", "drop", "avoid", "mute", "unmute"]
    snapshot: Bubble | None = None  # the dropped bubble, so the UI/log can show what was dropped


class SettingChangeEvent(_Ev):
    type: Literal["SETTING_CHANGE"] = "SETTING_CHANGE"
    setting: Literal["battery", "adaptability", "anchor", "learner", "city", "display_name", "mobility", "ai_stamps"]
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


class SubquestProofEvent(_Ev):
    """A step of an active mission was proved with a photo (a retake replaces the step's earlier proof)."""

    type: Literal["SUBQUEST_PROOF"] = "SUBQUEST_PROOF"
    trip_id: str
    proof: SubquestProof


class StampArtAddedEvent(_Ev):
    """An image model drew one variant of a stamp (DECISIONS #126). Only the file name is kept; a redraw replaces it.
    Not a learning signal."""

    type: Literal["STAMP_ART_ADDED"] = "STAMP_ART_ADDED"
    trip_id: str
    quest_id: str
    mode: Literal["hybrid", "full"]  # "hybrid" only in logs written before #131 (replayed, ignored by the UI)
    file: str
    model: str = ""
    prompt_version: str = ""
    cost_usd: float = 0.0


class SubquestProofRemovedEvent(_Ev):
    """The traveller unticked a proved step: its photo leaves the gallery (the file stays on disk; the log is append-only)."""

    type: Literal["SUBQUEST_PROOF_REMOVED"] = "SUBQUEST_PROOF_REMOVED"
    trip_id: str
    quest_id: str
    step: int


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
    wildcard_note: str = ""  # why the board has no wildcard card ("" when it has one)
    research: list[dict] = []  # the sources sent to quest_batch: {id, title, url, kind, about} (Developer Mode)
    retry: dict | None = None  # the targeted retry, if one ran: {missing: {role: n}, dropped, ok, returned}
    learner_notes: dict = {}  # optional `learner.notes` after score (e.g. the CoT reasoning; DECISIONS #92)


class QuestDetailsWrittenEvent(_Ev):
    """The full mission of one quest, written once (on open or accept). Replay applies it; it never calls the AI again."""

    type: Literal["QUEST_DETAILS_WRITTEN"] = "QUEST_DETAILS_WRITTEN"
    quest_id: str
    details: MissionDetails
    prompt_version: str = ""
    model: str = ""
    cost_usd: float = 0.0
    latency_s: float = 0.0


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
        QuestDetailsWrittenEvent, SubquestProofEvent, SubquestProofRemovedEvent, StampArtAddedEvent,
    ],
    Field(discriminator="type"),
]
