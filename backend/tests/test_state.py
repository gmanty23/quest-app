import pytest

from app import config
from app.models import (
    Bubble, BubbleExtractedEvent, BubbleStatusChangeEvent, BoardShownEvent, Candidate, Card, Constraint,
    ConstraintAddedEvent, ConstraintRemovedEvent, FeedbackEvent, LearnerUpdateEvent, BubbleDelta,
    MissionAcceptedEvent, MissionAbandonedEvent, MissionCompletedEvent, SettingChangeEvent, Stamp,
    StampPinChangeEvent, ArchetypeUpdatedEvent, Archetype, TripCreatedEvent, Trip, HelpfulClickEvent,
    FieldNoteAnsweredEvent, FieldNote,
)
from app.state import NothingToUndo, Store, replay


def store(tmp_path):
    return Store(tmp_path / "d", seed=7, city="taipei", clock=lambda: "2026-11-15T00:00:00+00:00")


def cand(qid="q1", place="Longshan Temple", bubbles=("b_street_food",)):
    return Candidate(quest_id=qid, title=f"T {qid}", place_query=place, bubble_ids=list(bubbles),
                     llm_role="exploit", main_mission="m")


def board(*cands):
    return BoardShownEvent(cards=[Card(candidate=c, role="exploit", why="Because: x") for c in cands],
                           candidates=list(cands), scores={}, sent_bubble_ids=["b_street_food"])


def test_seed_state(tmp_path):
    s = store(tmp_path)
    st = s.state
    assert st.profile.display_name == "Alice M." and st.trip.city == "taipei"
    assert st.profile.bubbles["b_avoid_tourist_traps"].status == "avoided"
    assert len(st.top3_ids) == 3 and st.board == []


def test_replay_equals_live_state(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1"), cand("q2", "Shilin Night Market")))
    fb = s.emit(FeedbackEvent(quest_id="q1", kind="decline", y=0.0, reason="not_interested"))
    s.emit(ConstraintAddedEvent(constraint=Constraint(text="Raining", kind="raining")))
    s.emit(MissionAcceptedEvent(quest_id="q2"))
    s.emit(SettingChangeEvent(setting="battery", value=1))
    s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="mute"))
    s.emit(HelpfulClickEvent(category="LORE"))
    s.emit(LearnerUpdateEvent(learner="x", deltas=[BubbleDelta(bubble_id="b_street_food", dtheta=0.3, dv=1, dd=1)], caused_by=fb.id))
    live = s.state.model_dump()
    assert replay(s.initial(), s.events).model_dump() == live
    # and a fresh Store re-reads the log from disk
    assert store(tmp_path).state.model_dump() == live
    assert (tmp_path / "d" / "user_state.json").exists()


def test_decline_marks_seen_and_removes_card(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1"), cand("q2", "Shilin Night Market")))
    s.emit(FeedbackEvent(quest_id="q1", kind="decline", y=0.0))
    assert [c.candidate.quest_id for c in s.state.visible_board()] == ["q2"]
    assert "longshan temple" in s.state.trip.seen_places
    assert s.state.feedback_count == 1


def test_accept_adds_active_mission(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1")))
    s.emit(FeedbackEvent(quest_id="q1", kind="accept", y=1.0))
    s.emit(MissionAcceptedEvent(quest_id="q1"))
    assert s.state.trip.active_missions == ["q1"] and s.state.visible_board() == []
    s.emit(MissionAbandonedEvent(quest_id="q1"))
    assert s.state.trip.active_missions == []


def test_undo_removes_feedback_and_caused_events(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1")))
    before = s.state.model_dump()
    fb = s.emit(FeedbackEvent(quest_id="q1", kind="decline", reason="too_far"))
    s.emit(ConstraintAddedEvent(constraint=Constraint(text="Too far", kind="too_far")), caused_by=fb.id)
    s.emit(LearnerUpdateEvent(learner="x", deltas=[BubbleDelta(bubble_id="b_street_food", dtheta=-0.2)]), caused_by=fb.id)
    s.emit(SettingChangeEvent(setting="battery", value=1), caused_by=fb.id)
    assert s.state.trip.session_constraints and s.can_undo()
    assert s.undo() == fb.id
    after = s.state.model_dump()
    assert after == before  # the card is back, constraint, delta and battery change are gone
    assert not s.can_undo()
    assert len(s.events) == 6  # append-only: the log only grew
    assert store(tmp_path).state.model_dump() == before  # persisted


def test_undo_accept_keeps_mission(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1")))
    s.emit(FeedbackEvent(quest_id="q1", kind="accept", y=1.0))
    s.emit(MissionAcceptedEvent(quest_id="q1"))
    s.undo()
    assert s.state.trip.active_missions == ["q1"]  # DECISIONS #8: accepted mission stays
    assert s.state.feedback_count == 0


def test_undo_twice_walks_back_and_empty_raises(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1"), cand("q2", "Shilin Night Market")))
    f1 = s.emit(FeedbackEvent(quest_id="q1", kind="decline"))
    f2 = s.emit(FeedbackEvent(quest_id="q2", kind="decline"))
    assert s.undo() == f2.id and s.undo() == f1.id
    with pytest.raises(NothingToUndo):
        s.undo()


def test_undo_rating_keeps_stamp(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1")))
    s.emit(MissionAcceptedEvent(quest_id="q1"))
    s.emit(FeedbackEvent(quest_id="q1", kind="rate", y=1.0, stars=5))
    s.emit(MissionCompletedEvent(quest_id="q1", stamp=Stamp(quest_id="q1", title="T", city="taipei", stars=5)))
    s.undo()
    assert [x.quest_id for x in s.state.profile.stamps] == ["q1"] and s.state.trip.active_missions == []


def test_constraints_toggle_and_library(tmp_path):
    s = store(tmp_path)
    s.emit(ConstraintAddedEvent(constraint=Constraint(text="Raining", kind="raining")))
    s.emit(ConstraintAddedEvent(constraint=Constraint(text="raining", kind="raining")))  # same text, different case
    assert [c.text for c in s.state.trip.session_constraints] == ["Raining"]
    s.emit(ConstraintRemovedEvent(text="RAINING"))
    assert s.state.trip.session_constraints == []
    lib = s.state.profile.constraint_library
    assert len(lib) == 1 and lib[0].uses == 2  # the library remembers it


def test_bubble_events_and_drift(tmp_path):
    s = store(tmp_path)
    st = s.state
    st.profile.archetype_needs_refresh = False
    new = Bubble(id="b_new", name="New", theta=1.9, status="active", origin="user_explicit")
    s.emit(BubbleExtractedEvent(source="trip_dna", bubble=new))
    assert "b_new" in st.profile.bubbles and "b_new" in st.trip.enabled_bubble_ids
    assert st.profile.archetype_needs_refresh  # top-3 set changed
    s.emit(ArchetypeUpdatedEvent(archetype=Archetype(title="Night Owl", bio="x")))
    assert not s.state.profile.archetype_needs_refresh and s.state.profile.archetype.title == "Night Owl"
    s.emit(BubbleExtractedEvent(source="trip_dna", merge_id="b_avoid_tourist_traps"))
    b = s.state.profile.bubbles["b_avoid_tourist_traps"]
    assert b.status == "active" and b.theta == config.RETYPED_FLOOR


def test_mute_per_trip_and_trip_creation(tmp_path):
    s = store(tmp_path)
    s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="mute"))
    t2 = Trip(trip_id="trip_2", name="Second", city="taipei", enabled_bubble_ids=list(s.state.profile.bubbles))
    s.emit(TripCreatedEvent(trip=t2))
    assert s.state.current_trip_id == "trip_2" and "b_museum_days" in s.state.trip.enabled_bubble_ids
    assert "b_museum_days" not in s.state.trips["trip_1"].enabled_bubble_ids
    s.state.trips["trip_2"].name = "mutated"  # must not leak back into the stored event
    assert replay(s.initial(), s.events).trips["trip_2"].name == "Second"


def test_stamp_pin_notes_and_board_meta(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1")))
    s.emit(MissionCompletedEvent(quest_id="q1", stamp=Stamp(quest_id="q1", title="T", city="taipei")))
    s.emit(StampPinChangeEvent(quest_id="q1", pinned=True))
    assert s.state.profile.stamps[0].pinned
    s.emit(FieldNoteAnsweredEvent(quest_id="q1", question="why?", note=FieldNote(type="HINT", title="a", text="b")))
    assert s.state.extra_notes["q1"][0].title == "a"
    assert s.state.board_meta["board_id"] == 1 and s.state.board_counter == 1


def test_reset_archives_log(tmp_path):
    s = store(tmp_path)
    s.emit(HelpfulClickEvent(category="HINT"))
    arch = s.reset()
    assert arch and arch.exists() and s.events == [] and s.state.profile.helpful_counts["HINT"] == 0
