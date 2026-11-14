import pytest
from pydantic import TypeAdapter, ValidationError

from app.models import (
    Bubble, Candidate, Constraint, Event, FeedbackEvent, BoardShownEvent, Card, FieldNote, Trip,
)

EVENT = TypeAdapter(Event)


def test_bubble_theta_range():
    Bubble(id="b_x", name="X", theta=2.0, status="active", origin="user_explicit")
    with pytest.raises(ValidationError):
        Bubble(id="b_x", name="X", theta=2.5, status="active", origin="user_explicit")
    with pytest.raises(ValidationError):
        Bubble(id="b_x", name="X", status="banned", origin="user_explicit")


def test_trip_defaults_and_enums():
    t = Trip(trip_id="t", city="taipei")
    assert t.social_battery == 2 and t.adaptability == "balanced" and t.learner == "passthrough"
    with pytest.raises(ValidationError):
        Trip(trip_id="t", city="taipei", social_battery=4)


def test_constraint_kind_enum():
    assert Constraint(text="x").kind == "soft"
    with pytest.raises(ValidationError):
        Constraint(text="x", kind="battery")


def test_event_roundtrip_discriminated():
    cand = Candidate(quest_id="q1", title="T", place_query="Longshan Temple", bubble_ids=["b_a"],
                     llm_role="exploit", main_mission="m",
                     field_notes=[FieldNote(type="LORE", title="t", text="x")])
    ev = BoardShownEvent(cards=[Card(candidate=cand, role="exploit", why="Because: A")], candidates=[cand])
    back = EVENT.validate_json(ev.model_dump_json())
    assert back.type == "BOARD_SHOWN" and back.cards[0].p is None
    fb = EVENT.validate_python({"type": "FEEDBACK", "quest_id": "q1", "kind": "accept", "y": 1.0})
    assert isinstance(fb, FeedbackEvent)
    with pytest.raises(ValidationError):
        EVENT.validate_python({"type": "NOPE"})
