"""App state, the pure event reducer, replay, Undo and the persistent Store.

Source of truth = seed state + data/events.jsonl. `user_state.json` is only a snapshot cache (DECISIONS #45).
Undo is append-only: an UNDO event makes replay skip its target and every event caused by it.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, TypeAdapter

from . import config, controls
from .mobility import legacy_level
from .models import (
    Anchor, Candidate, Card, ConstraintEntry, Event, FeedbackEvent, FieldNote, Profile, Trip, UndoEvent,
)
from .models import Bubble
from .badges import theme_for
from .photo_prompts import prompts_for
from .timing import estimate_minutes
from .util import normalise_place

_EVENT_ADAPTER = TypeAdapter(Event)
# Used when DATA_DIR has no seed_state.json. The committed seed is a blank trip (DECISIONS #89); tests point this at
# backend/tests/fixtures/seed_state.json (a trip with 9 interests).
SEED_FALLBACK = config.REPO_DIR / "data" / "seed_state.json"


class AppState(BaseModel):
    seed: int = 42
    profile: Profile
    trips: dict[str, Trip]
    current_trip_id: str
    board_counter: int = 0
    candidates: dict[str, Candidate] = {}  # index of every candidate ever shown (from BOARD_SHOWN)
    board: list[Card] = []  # cards of the last board (answered ones are in board_answered)
    board_answered: list[str] = []
    board_meta: dict = {}
    last_board_places: list[str] = []  # places of the unanswered cards of the replaced board (one-round exclusion)
    extra_notes: dict[str, list[FieldNote]] = {}
    feedback_count: int = 0
    last_suggest_t: str | None = None

    @property
    def trip(self) -> Trip:
        return self.trips[self.current_trip_id]

    def visible_board(self) -> list[Card]:
        """The unanswered cards: what the traveller can still accept or decline (feedback, learners, pre-generation)."""
        return [c for c in self.board if c.candidate.quest_id not in self.board_answered]

    def accepted_on_board(self) -> list[str]:
        """Cards of this board the traveller accepted, while the mission is active or done (an abandoned one leaves).
        Derived from the state, so replay needs nothing new (DECISIONS #98)."""
        done = {s.quest_id for s in self.profile.stamps}
        keep = set(self.trip.active_missions) | done
        return [c.candidate.quest_id for c in self.board if c.candidate.quest_id in self.board_answered
                and c.candidate.quest_id in keep]

    def shown_board(self) -> list[Card]:
        """What the Discovery list shows: the unanswered cards plus the accepted ones, in their places (#98)."""
        accepted = set(self.accepted_on_board())
        return [c for c in self.board if c.candidate.quest_id not in self.board_answered or c.candidate.quest_id in accepted]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def initial_state(seed_data: dict, seed: int, city: str, now: str = "") -> AppState:
    """Build the starting state from data/seed_state.json."""
    bubbles: dict[str, Bubble] = {}
    for raw in seed_data.get("bubbles", []):
        b = Bubble(**{"theme": theme_for(raw["name"]), **raw, "created_at": raw.get("created_at", now)})
        bubbles[b.id] = b
    profile = Profile(display_name=seed_data.get("display_name", "Alice M."), interests_asked=bool(bubbles))
    trip = Trip(
        trip_id="trip_1", name=seed_data.get("trip_name", city.title()), city=city, created_at=now,
        bubbles=bubbles, learner=config.get_settings().default_learner,
    )
    trip.top3_ids = controls.top3_ids(trip)
    return AppState(seed=seed, profile=profile, trips={trip.trip_id: trip}, current_trip_id=trip.trip_id)


# ---- reducer ---------------------------------------------------------------------------------
def _carry_interests(src: Trip, dst: Trip) -> None:
    """One interest set per PERSON (DECISIONS #95, replaces the per-trip sets of #56/#57). The current trip always holds
    it; creating or switching to a trip hands it over whole (status, θ, v, d, aliases, dropped list), so typing,
    Keep / Restore / drop and every learner update follow the traveller to every trip. A trip that is not current
    keeps a snapshot of the set as it was when it was last used ("What this trip's DNA was")."""
    if src is dst:
        return
    dst.bubbles = {k: b.model_copy(deep=True) for k, b in src.bubbles.items()}
    for b in dst.bubbles.values():
        if not b.theme or b.theme == "other":
            b.theme = theme_for(b.name)
    dst.dropped = list(src.dropped)



def _answer(state: AppState, quest_id: str) -> None:
    if quest_id not in state.board_answered:
        state.board_answered.append(quest_id)
    _see(state, quest_id)


def _see(state: AppState, quest_id: str) -> None:
    c = state.candidates.get(quest_id)
    if c:
        for p in [normalise_place(c.place_query), *c.venue_keys]:  # venue_keys: every name of the venue (#109)
            if p and p not in state.trip.seen_places:
                state.trip.seen_places.append(p)
        if (c.lat is not None and c.lng is not None and not c.place_approx  # a neighbourhood centre is no venue (#132)
                and [c.lat, c.lng] not in state.trip.seen_points):
            state.trip.seen_points.append([c.lat, c.lng])  # the same venue under another name is < 20 m away (#115)


def _estimated(c: Candidate) -> Candidate:
    """The candidate with its time estimate (code, DECISIONS #119): derived on replay, so old logs get it too."""
    lo, hi = estimate_minutes(len(c.subquests) if c.subquests else 0, c.distance_km)
    return c.model_copy(update={"est_min": lo, "est_max": hi})


def _clear_board(state: AppState) -> None:
    """The board belongs to the trip you are looking at: switching or creating a trip starts without one."""
    state.board, state.board_answered, state.board_meta, state.last_board_places = [], [], {}, []


def apply_event(state: AppState, ev) -> AppState:  # noqa: C901 (a flat dispatch is the clearest form)
    """Pure-ish reducer: mutate `state` in place for one event and return it. Never does I/O."""
    t = ev.type
    prof, trip = state.profile, state.trip
    if t == "FEEDBACK":
        state.feedback_count += 1
        if ev.kind == "decline":
            _answer(state, ev.quest_id)
    elif t == "LEARNER_UPDATE":
        for d in ev.deltas:
            b = trip.bubbles.get(d.bubble_id)
            if not b:
                continue
            b.theta = max(-config.THETA_CLIP, min(config.THETA_CLIP, b.theta + d.dtheta))
            b.v += d.dv
            b.d = 0 if d.reset_d else max(0, b.d + d.dd)
            if d.status:
                b.status = d.status
            b.probe_hold = False  # a learner has taken it into account (DECISIONS #76)
    elif t == "CONSTRAINT_ADDED":
        c = ev.constraint
        if c.text.lower() not in {x.text.lower() for x in trip.session_constraints}:
            trip.session_constraints.append(c.model_copy())
        for e in prof.constraint_library:
            if e.text.lower() == c.text.lower():
                e.uses += 1
                e.last_used = ev.t
                break
        else:
            prof.constraint_library.append(ConstraintEntry(text=c.text, kind=c.kind, last_used=ev.t))
    elif t == "CONSTRAINT_REMOVED":
        trip.session_constraints = [c for c in trip.session_constraints if c.text.lower() != ev.text.lower()]
    elif t == "BUBBLE_EXTRACTED":
        if ev.source == "trip_dna":  # the traveller has told the guide what they like (asked once, DECISIONS #97)
            state.profile.interests_asked = True
        if ev.alias_of and ev.alias_of in trip.bubbles:
            controls.add_alias(trip, ev.alias_of, ev.alias)  # a synonym from the AI: remember the name, change nothing else
        elif ev.merge_id and ev.merge_id in trip.bubbles:
            controls.retype(trip, ev.merge_id)
            controls.add_alias(trip, ev.merge_id, ev.alias)
            trip.bubbles[ev.merge_id].probe_hold = False  # typed again by the user
        elif ev.bubble:
            b = ev.bubble.model_copy(deep=True)
            if not b.theme or b.theme == "other":  # none recorded (old logs) or the catch-all: re-check with the keyword
                b.theme = theme_for(b.name)  # lookup (pure, replay-safe). Themes are cosmetic: unknown tags stay "other"
            if b.id in trip.bubbles:
                if ev.source == "trip_dna":
                    controls.retype(trip, b.id)
            elif b.id in trip.dropped and ev.source != "trip_dna":
                pass  # dropped from this trip: only the user typing it again may bring it back
            else:
                if b.id in trip.dropped:
                    trip.dropped.remove(b.id)
                trip.bubbles[b.id] = b
                if ev.source == "wildcard_decline":  # a declined wildcard: a suggestion, but not probed (DECISIONS #76)
                    b.probe_hold = True
            if ev.source == "bubble_suggest":
                state.last_suggest_t = ev.t
    elif t == "BUBBLE_STATUS_CHANGE":
        bid = ev.bubble_id
        if bid in trip.bubbles:  # mute / unmute are legacy (pre-v2 logs) and do nothing
            if ev.action == "keep":
                controls.keep(trip, bid)
                trip.bubbles[bid].probe_hold = False
            elif ev.action == "restore":
                controls.restore(trip, bid)
                trip.bubbles[bid].probe_hold = False
            elif ev.action == "drop":
                controls.drop(trip, bid)  # this trip only; never a learning signal
            elif ev.action == "avoid":
                controls.avoid(trip, bid)  # a typed dislike of an existing interest (#147); not a learning signal
    elif t == "SETTING_CHANGE":
        v = ev.value
        if ev.setting == "battery":
            trip.social_battery = v
        elif ev.setting == "adaptability":
            trip.adaptability = v
        elif ev.setting == "mobility":
            trip.mobility = legacy_level(v)  # an old "street" event replays as "neighbourhood" (DECISIONS #103)
        elif ev.setting == "anchor":
            trip.anchor = Anchor(**v) if v else None
        elif ev.setting == "learner":
            trip.learner = v
        elif ev.setting == "city":
            if v != trip.city:  # a new destination: the old city's board and "I'm near..." point no longer apply
                trip.city, trip.anchor = v, None
                _clear_board(state)
            state.profile.destination_chosen = True
        elif ev.setting == "display_name":
            prof.display_name = v
        elif ev.setting == "ai_stamps":  # Developer Mode switch (#128)
            prof.ai_stamps = bool(v)
    elif t == "HELPFUL_CLICK":
        prof.helpful_counts[ev.category] = prof.helpful_counts.get(ev.category, 0) + 1
    elif t == "MISSION_ACCEPTED":
        if ev.quest_id not in trip.active_missions:
            trip.active_missions.append(ev.quest_id)
        trip.mission_started.setdefault(ev.quest_id, ev.t)  # the active-mission timer starts here (#119)
        _answer(state, ev.quest_id)
    elif t == "MISSION_ABANDONED":
        if ev.quest_id in trip.active_missions:
            trip.active_missions.remove(ev.quest_id)
        trip.mission_started.pop(ev.quest_id, None)
        _see(state, ev.quest_id)
    elif t == "MISSION_COMPLETED":
        if ev.quest_id in trip.active_missions:
            trip.active_missions.remove(ev.quest_id)
        trip.mission_started.pop(ev.quest_id, None)
        prof.stamps = [s for s in prof.stamps if s.quest_id != ev.quest_id] + [ev.stamp.model_copy(deep=True)]
        _see(state, ev.quest_id)
    elif t == "SUBQUEST_PROOF":  # one proof per (quest, step): a retake replaces it
        owner = state.trips.get(ev.trip_id)
        if owner is not None:
            pr = ev.proof
            owner.proofs = [x for x in owner.proofs if (x.quest_id, x.step) != (pr.quest_id, pr.step)] + [pr.model_copy()]
    elif t == "STAMP_ART_ADDED":  # a drawn stamp picture (#126); a redraw replaces the variant
        for s in prof.stamps:
            if s.quest_id == ev.quest_id:
                s.art = {**s.art, ev.mode: ev.file}
                s.trip_id = s.trip_id or ev.trip_id
    elif t == "SUBQUEST_PROOF_REMOVED":
        owner = state.trips.get(ev.trip_id)
        if owner is not None:
            owner.proofs = [x for x in owner.proofs if (x.quest_id, x.step) != (ev.quest_id, ev.step)]
    elif t == "STAMP_PIN_CHANGE":
        for s in prof.stamps:
            if s.quest_id == ev.quest_id:
                s.pinned = ev.pinned
    elif t == "BOARD_SHOWN":
        state.last_board_places = [
            normalise_place(c.candidate.place_query) for c in state.visible_board()
        ]
        for c in ev.candidates:
            state.candidates[c.quest_id] = _estimated(c.model_copy(deep=True))
        for card in ev.cards:
            state.candidates[card.candidate.quest_id] = _estimated(card.candidate.model_copy(deep=True))
        state.board = [c.model_copy(deep=True, update={"candidate": _estimated(c.candidate)}) for c in ev.cards]
        state.board_answered = []
        state.board_counter += 1
        state.board_meta = {
            "board_id": state.board_counter, "learner": ev.learner, "scores": dict(ev.scores),
            "sent_bubble_ids": list(ev.sent_bubble_ids), "audit": [dict(a) for a in ev.audit],
            "cost_usd": ev.cost_usd, "latency_s": ev.latency_s, "prompt_version": ev.prompt_version,
            "note": ev.note, "retry": dict(ev.retry) if ev.retry else None,
            "research": [dict(r) for r in ev.research],  # the live sources sent to the quest writer (DECISIONS #85)
            "learner_notes": dict(ev.learner_notes),  # optional learner reasoning, e.g. CoT (DECISIONS #92)
        }
    elif t == "QUEST_DETAILS_WRITTEN":  # stage 2 of the mission (Phase 2 P4): fill the candidate everywhere it is shown
        d = ev.details
        fill = {"lore": d.lore, "main_mission": d.main_mission, "subquests": list(d.subquests),
                "field_notes": [n.model_copy() for n in d.field_notes], "has_details": True,
                "photo_prompts": prompts_for(list(d.subquests), list(d.photo_prompts)),  # AI's, else code rules (#120)
                "step_phrases": [x.model_copy() for x in d.step_phrases if 0 <= x.step < len(d.subquests)]}  # #123
        if d.photo:  # else keep the landmark photo the board already gave the card
            fill["photo"] = d.photo.model_copy()
        if d.sources:  # the mission's [S#] numbering (the card's cited sources come first in it)
            fill["sources"] = [x.model_copy() for x in d.sources]
        if ev.quest_id in state.candidates:
            state.candidates[ev.quest_id] = _estimated(state.candidates[ev.quest_id].model_copy(update=fill))
        for card in state.board:
            if card.candidate.quest_id == ev.quest_id:
                card.candidate = _estimated(card.candidate.model_copy(update=fill))
    elif t == "FIELD_NOTE_ANSWERED":
        state.extra_notes.setdefault(ev.quest_id, []).append(ev.note.model_copy())
    elif t == "ARCHETYPE_UPDATED":
        trip.archetype = ev.archetype.model_copy()
        trip.archetype_needs_refresh = False
        trip.top3_ids = controls.top3_ids(trip)
    elif t == "TRIP_CREATED":
        new = ev.trip.model_copy(deep=True)
        _carry_interests(trip, new)  # one interest set per person (DECISIONS #95): the payload's own bubbles are ignored
        new.top3_ids = controls.top3_ids(new)
        state.trips[new.trip_id] = new
        state.current_trip_id = new.trip_id
        state.profile.destination_chosen = True
        _clear_board(state)
    elif t == "TRIP_SWITCHED":
        if ev.trip_id in state.trips and ev.trip_id != state.current_trip_id:
            _carry_interests(trip, state.trips[ev.trip_id])  # the trip keeps its archetype; its drift flag updates below
            state.current_trip_id = ev.trip_id
            _clear_board(state)
    # UNDO is handled by replay(); applying it live triggers a full replay in Store.emit.

    trip = state.trip  # the current trip may have changed above
    new_top3 = controls.top3_ids(trip)
    if controls.archetype_drift(trip.top3_ids, new_top3):
        trip.archetype_needs_refresh = True
    trip.top3_ids = new_top3
    return state


def skipped_ids(events: list) -> set[str]:
    """Ids removed by UNDO events, plus (transitively) every event caused by one of them."""
    skipped = {e.target_id for e in events if e.type == "UNDO"}
    changed = True
    while changed:
        changed = False
        for e in events:
            if e.id not in skipped and e.caused_by in skipped:
                skipped.add(e.id)
                changed = True
    return skipped


def replay(initial: AppState, events: list) -> AppState:
    """State = replay(seed_state, events). Undone events (and the events they caused) are skipped."""
    skipped = skipped_ids(events)
    state = initial
    for e in events:
        if e.type == "UNDO" or e.id in skipped:
            continue
        apply_event(state, e)
    return state


# ---- persistent store ------------------------------------------------------------------------
class NothingToUndo(Exception):
    pass


class Store:
    """Thread-safe owner of the event log and the live state. All state changes go through `emit`."""

    def __init__(self, data_dir: Path, seed: int = 42, city: str = "taipei",
                 clock: Callable[[], str] | None = None):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.events_path = self.data_dir / "events.jsonl"
        self.state_path = self.data_dir / "user_state.json"
        self.seed, self.city = seed, city
        self.lock = threading.RLock()  # guards the state and the event log; never held during an LLM call
        self.board_lock = threading.Lock()  # one board generation at a time (user refresh or background pre-generation)
        self._clock = clock or now_iso
        self.pregen = None  # a Prepared board waiting for Refresh (app/pregen.py); never persisted
        self.events: list = self._read_events()
        self.state = replay(self.initial(), self.events)
        self._save_snapshot()

    # -- initial state
    def initial(self) -> AppState:
        for p in (self.data_dir / "seed_state.json", SEED_FALLBACK):
            if p.exists():
                seed_data = json.loads(p.read_text(encoding="utf-8"))
                break
        else:
            seed_data = {}
        return initial_state(seed_data, self.seed, self.city, now="")

    def _read_events(self) -> list:
        if not self.events_path.exists():
            return []
        out = []
        with open(self.events_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    out.append(_EVENT_ADAPTER.validate_json(line))
        return out

    def _save_snapshot(self) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(self.state.model_dump_json(indent=1), encoding="utf-8")
        os.replace(tmp, self.state_path)

    # -- writes
    def emit(self, ev, caused_by: str | None = None):
        """Append one event to the log and apply it. Returns the event (with id and timestamp)."""
        with self.lock:
            ev.id = f"e{len(self.events) + 1:06d}"
            ev.t = ev.t or self._clock()
            if caused_by is not None:
                ev.caused_by = caused_by
            with open(self.events_path, "a", encoding="utf-8") as f:
                f.write(ev.model_dump_json() + "\n")
            self.events.append(ev)
            if ev.type == "UNDO":
                self.state = replay(self.initial(), self.events)
            else:
                apply_event(self.state, ev)
            self._save_snapshot()
            return ev

    def undoable_target(self) -> str | None:
        skipped = skipped_ids(self.events)
        for e in reversed(self.events):
            if e.id in skipped:
                continue
            if e.type == "FEEDBACK" or (e.type == "BUBBLE_STATUS_CHANGE" and e.action in ("drop", "avoid")):
                return e.id
        return None

    def can_undo(self) -> bool:
        return self.undoable_target() is not None

    def undo(self) -> str:
        """Undo the most recent FEEDBACK or bubble drop (and the events it caused). Append-only (#45, #58)."""
        with self.lock:
            target = self.undoable_target()
            if target is None:
                raise NothingToUndo()
            self.emit(UndoEvent(target_id=target))
            return target

    def reset(self) -> Path | None:
        """Archive the event log and go back to the seed state (Developer Mode)."""
        with self.lock:
            archived = None
            if self.events_path.exists() and self.events:
                arch = self.data_dir / "archive"
                arch.mkdir(exist_ok=True)
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
                archived = arch / f"events-{stamp}.jsonl"
                os.replace(self.events_path, archived)
            self.events = []
            self.pregen = None
            self.state = self.initial()
            self._save_snapshot()
            return archived

    def events_of(self, type_: str) -> list:
        skipped = skipped_ids(self.events)
        return [e for e in self.events if e.type == type_ and e.id not in skipped]


# ---- process-wide singleton --------------------------------------------------------------------
_STORE: Store | None = None
_STORE_LOCK = threading.Lock()


def get_store() -> Store:
    global _STORE
    with _STORE_LOCK:
        if _STORE is None:
            s = config.get_settings()
            _STORE = Store(s.data_path, seed=s.seed, city=s.city)
        return _STORE


def reset_store() -> None:
    """Forget the singleton (tests; the next get_store() reloads from disk)."""
    global _STORE
    with _STORE_LOCK:
        _STORE = None
