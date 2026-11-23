import pytest

from app import config
from app.models import (
    Bubble, BubbleExtractedEvent, BubbleStatusChangeEvent, BoardShownEvent, Candidate, Card, Constraint,
    ConstraintAddedEvent, ConstraintRemovedEvent, FeedbackEvent, LearnerUpdateEvent, BubbleDelta,
    MissionAcceptedEvent, MissionAbandonedEvent, MissionCompletedEvent, SettingChangeEvent, Stamp, TripSwitchedEvent,
    StampPinChangeEvent, ArchetypeUpdatedEvent, Archetype, TripCreatedEvent, Trip, HelpfulClickEvent,
    FieldNoteAnsweredEvent, FieldNote,
)
from app import controls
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
    assert st.trip.bubbles["b_avoid_tourist_traps"].status == "avoided"
    assert len(st.trip.top3_ids) == 3 and st.board == []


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


def test_an_answer_marks_every_name_of_the_venue_seen(tmp_path):
    """DECISIONS #109: 'Confucius Temple' answered -> 'Taipei Confucius Temple' is seen too; replay gives the same."""
    s = store(tmp_path)
    c = cand("q1", "Confucius Temple").model_copy(update={"venue_keys": ["confucius temple", "taipei confucius temple"]})
    s.emit(board(c))
    s.emit(FeedbackEvent(quest_id="q1", kind="decline", y=0.0))
    assert {"confucius temple", "taipei confucius temple"} <= set(s.state.trip.seen_places)
    assert replay(s.initial(), s.events).model_dump() == s.state.model_dump()


def test_an_answer_remembers_where_the_venue_is(tmp_path):
    """#115: a map name in Han characters gives no key, so the venue's point is remembered too (replay gives the same)."""
    s = store(tmp_path)
    c = cand("q1", "Chun Shui Tang").model_copy(update={"osm_name": "春水堂人文茶館", "lat": 25.0331, "lng": 121.5301})
    s.emit(board(c))
    s.emit(FeedbackEvent(quest_id="q1", kind="decline", y=0.0))
    assert s.state.trip.seen_points == [[25.0331, 121.5301]]
    assert replay(s.initial(), s.events).model_dump() == s.state.model_dump()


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
    st.trip.archetype_needs_refresh = False
    new = Bubble(id="b_new", name="New", theta=1.9, status="active", origin="user_explicit")
    s.emit(BubbleExtractedEvent(source="trip_dna", bubble=new))
    assert "b_new" in st.trip.bubbles
    assert st.trip.archetype_needs_refresh  # top-3 set changed
    s.emit(ArchetypeUpdatedEvent(archetype=Archetype(title="Night Owl", bio="x")))
    assert not s.state.trip.archetype_needs_refresh and s.state.trip.archetype.title == "Night Owl"
    s.emit(BubbleExtractedEvent(source="trip_dna", merge_id="b_avoid_tourist_traps"))
    b = s.state.trip.bubbles["b_avoid_tourist_traps"]
    assert b.status == "active" and b.theta == config.RETYPED_FLOOR


def test_one_interest_set_follows_the_traveller_across_trips(tmp_path):
    """DECISIONS #95: creating or switching to a trip hands it the current set (status, θ, v, d, dropped)."""
    s = store(tmp_path)
    s.emit(LearnerUpdateEvent(learner="x", deltas=[BubbleDelta(bubble_id="b_street_food", dtheta=0.3, dv=2.0, dd=1)]))
    learned = s.state.trip.bubbles["b_street_food"].model_dump()
    s.emit(TripCreatedEvent(trip=Trip(trip_id="trip_2", name="Second", city="tokyo",
                                      bubbles={"b_old_payload": Bubble(id="b_old_payload", name="Old", status="active",
                                                                       origin="user_explicit")})))  # an old-log payload
    t2 = s.state.trip
    assert s.state.current_trip_id == "trip_2" and "b_old_payload" not in t2.bubbles  # payload bubbles are ignored
    assert t2.bubbles["b_street_food"].model_dump() == learned  # learning carried over, nothing reset
    s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="drop"))
    s.emit(TripSwitchedEvent(trip_id="trip_1"))
    assert "b_museum_days" not in s.state.trip.bubbles and s.state.trip.dropped == ["b_museum_days"]
    assert s.state.trips["trip_2"].bubbles == s.state.trip.bubbles  # the trip left behind keeps a snapshot
    s.state.trips["trip_2"].name = "mutated"  # must not leak back into the stored event
    assert replay(s.initial(), s.events).trips["trip_2"].name == "Second"
    assert replay(s.initial(), s.events).model_dump() == store(tmp_path).state.model_dump()


def test_drop_has_no_learning_effect_and_survives_replay(tmp_path):
    s = store(tmp_path)
    before = {k: (b.theta, b.v, b.d, b.status) for k, b in s.state.trip.bubbles.items() if k != "b_street_food"}
    s.emit(BubbleStatusChangeEvent(bubble_id="b_street_food", action="drop"))
    after = {k: (b.theta, b.v, b.d, b.status) for k, b in s.state.trip.bubbles.items()}
    assert after == before  # nothing else moved, nothing became avoided
    assert s.state.feedback_count == 0
    assert replay(s.initial(), s.events).model_dump() == s.state.model_dump()
    assert store(tmp_path).state.model_dump() == s.state.model_dump()


def test_a_dropped_bubble_is_not_resuggested_but_can_be_typed_again(tmp_path):
    from app.controls import new_suggested, new_typed
    s = store(tmp_path)
    s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="drop"))
    s.emit(BubbleExtractedEvent(source="bubble_suggest", bubble=new_suggested("Museum Days")))
    assert "b_museum_days" not in s.state.trip.bubbles  # the reducer itself refuses AI sources
    s.emit(BubbleExtractedEvent(source="trip_dna", bubble=new_typed("Museum Days")))
    b = s.state.trip.bubbles["b_museum_days"]
    assert (b.status, b.theta) == ("active", 0.8) and s.state.trip.dropped == []


def test_undo_restores_a_dropped_bubble(tmp_path):
    s = store(tmp_path)
    before = s.state.model_dump()
    ev = s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="drop"))
    assert s.can_undo() and s.undoable_target() == ev.id
    assert s.undo() == ev.id
    assert s.state.model_dump() == before  # bubble back, tombstone gone
    assert not s.can_undo()


def test_undo_targets_the_latest_of_feedback_and_drop(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1")))
    fb = s.emit(FeedbackEvent(quest_id="q1", kind="decline", y=0.0))
    d = s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="drop"))
    assert s.undo() == d.id and "b_museum_days" in s.state.trip.bubbles
    assert s.undo() == fb.id


def test_legacy_mute_events_are_accepted_and_ignored(tmp_path):
    s = store(tmp_path)
    before = s.state.model_dump()
    s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="mute"))
    s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="unmute"))
    assert s.state.model_dump() == before and not s.can_undo()


def test_switching_or_creating_a_trip_clears_the_board(tmp_path):
    s = store(tmp_path)
    s.emit(board(cand("q1")))
    assert s.state.visible_board()
    s.emit(TripCreatedEvent(trip=Trip(trip_id="trip_2", city="taipei")))
    assert s.state.visible_board() == [] and s.state.board_meta == {}
    s.emit(TripSwitchedEvent(trip_id="trip_1"))
    assert s.state.visible_board() == []


def test_archetype_is_saved_per_trip(tmp_path):
    s = store(tmp_path)
    s.emit(ArchetypeUpdatedEvent(archetype=Archetype(title="Night Owl", bio="x")))
    s.emit(TripCreatedEvent(trip=Trip(trip_id="trip_2", city="taipei")))
    assert s.state.trip.archetype is None  # the new trip has none yet
    s.emit(TripSwitchedEvent(trip_id="trip_1"))
    assert s.state.trip.archetype.title == "Night Owl"  # the finished trip's DNA summary is still there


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


def test_bubbles_logged_before_themes_existed_get_a_theme_on_replay(tmp_path):
    """Old event logs have bubbles without a `theme` field: they must not stay stranded in 'Other'."""
    import json
    d = tmp_path / "old"
    d.mkdir()
    old_bubble = {"id": "b_taiwanese_history", "name": "Taiwanese History", "theta": 0.0, "v": 1.0, "d": 0, "status": "suggested",
                  "origin": "wildcard_probe", "created_at": "2026-11-15T00:00:00+00:00"}  # no "theme", "aliases", "related_to", "because"
    lines = [
        {"id": "e000001", "t": "x", "type": "BUBBLE_EXTRACTED", "source": "wildcard", "bubble": old_bubble},
        {"id": "e000002", "t": "x", "type": "BUBBLE_EXTRACTED", "source": "bubble_suggest",
         "bubble": {**old_bubble, "id": "b_zzz_tag", "name": "Zzz Tag"}},
        {"id": "e000003", "t": "x", "type": "BUBBLE_EXTRACTED", "source": "trip_dna",
         "bubble": {**old_bubble, "id": "b_origami", "name": "Origami", "theme": "other", "status": "active"}},  # a stored "other"
        {"id": "e000004", "t": "x", "type": "BUBBLE_EXTRACTED", "source": "trip_dna",
         "bubble": {**old_bubble, "id": "b_movies_set_in_taipei", "name": "Movies Set In Taipei", "theme": "other", "status": "active"}},
    ]
    (d / "events.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    s = Store(d, seed=1, city="taipei")
    b = s.state.trip.bubbles
    assert b["b_taiwanese_history"].theme == "culture"  # healed by the keyword lookup
    assert b["b_zzz_tag"].theme == "other"  # nothing matches: Other, never empty
    assert b["b_origami"].theme == "other"  # a stored "other" is re-checked; nothing matches, so it stays
    assert b["b_movies_set_in_taipei"].theme == "culture"  # ...and one the lookup knows now is placed (B1-era default was "other")
    assert all(x.theme for x in b.values())  # no bubble is ever left without a theme
    assert replay(s.initial(), s.events).model_dump() == s.state.model_dump()


def test_seed_copied_and_new_bubbles_always_have_a_theme(tmp_path):
    from app.controls import new_suggested
    s = store(tmp_path)
    assert all(b.theme for b in s.state.trip.bubbles.values())
    assert s.state.trip.bubbles["b_night_markets"].theme == "nightlife" and s.state.trip.bubbles["b_street_food"].theme == "food"
    s.emit(BubbleExtractedEvent(source="bubble_suggest", bubble=new_suggested("Live Jazz")))  # created without a theme
    assert s.state.trip.bubbles["b_live_jazz"].theme == "nightlife"
    s.state.trip.bubbles["b_live_jazz"].theme = "culture"  # an explicit stored theme is kept when the set moves on
    s.state.trip.bubbles["b_street_food"].theme = ""  # a bubble from old data without a theme...
    s.emit(TripCreatedEvent(trip=Trip(trip_id="trip_2", city="taipei")))
    assert s.state.trip.bubbles["b_live_jazz"].theme == "culture"
    assert s.state.trip.bubbles["b_street_food"].theme == "food"  # ...is healed when it is carried to the new trip
