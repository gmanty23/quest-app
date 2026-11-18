import pytest
from fastapi.testclient import TestClient

from app.explain import Names, build_pipeline, event_kind, event_label, learner_summary, plain_reason
from app.main import app
from app.models import (
    Archetype, ArchetypeUpdatedEvent, Bubble, BubbleDelta, BubbleExtractedEvent, BubbleStatusChangeEvent, BoardShownEvent, Candidate, Card,
    Constraint, ConstraintAddedEvent, ConstraintRemovedEvent, FeedbackEvent, FieldNote, FieldNoteAnsweredEvent, HelpfulClickEvent,
    LearnerUpdateEvent, MissionAbandonedEvent, MissionAcceptedEvent, MissionCompletedEvent, SettingChangeEvent, Stamp,
    StampPinChangeEvent, Trip, TripCreatedEvent, TripSwitchedEvent, UndoEvent,
)
from app.state import Store, get_store


# ---- why was a candidate dropped?
@pytest.mark.parametrize("reason,stage,expected", [
    ("social level 3 > battery 1", "hard_filter", "Too social for your battery (needs level 3 Connector, you chose 1 Observer)"),
    ("raining: outdoor quest", "hard_filter", "Outdoor quest while it's raining"),
    ("budget only: cost tier mid", "hard_filter", "Too expensive for a budget-only day (cost tier: mid)"),
    ("place already seen", "business", "You've already seen this place"),
    ("duplicate place in batch", "business", "Same place as another quest in this batch"),
    ("place not found", "geocode", "The place wasn't found on the map"),
    ("2.4 km > 1.0 km (tired / too far)", "distance", "2.4 km away: too far for today (limit 1.0 km)"),
    ("needs 1-2 bubble ids", "business", "The AI didn't follow the rules for which interests a quest may use"),
    ("probe must use exactly 1 probe bubble", "business", "The AI didn't follow the rules for which interests a quest may use"),
    ("exploit must use favourites only", "business", "The AI didn't follow the rules for which interests a quest may use"),
    ("something new", "business", "Something new"),
])
def test_plain_reason(reason, stage, expected):
    assert plain_reason(reason, "dropped") == expected


def test_plain_reason_for_kept_rows():
    assert plain_reason(None, "kept") == "Passed every check" and plain_reason("", "dropped") == "Passed every check"


# ---- the pipeline
def test_pipeline_counts_and_order():
    audit = [{"status": "dropped", "stage": "geocode"}, {"status": "dropped", "stage": "business"}, {"status": "dropped", "stage": "business"},
             {"status": "kept", "stage": "ok"}, {"status": "kept", "stage": "ok"}, {"status": "dropped", "stage": "distance"}]
    p = build_pipeline(audit, ["b_a", "b_b", "b_c", "b_d", "b_e"], shown=2)
    assert (p.interests_sent, p.written, p.kept, p.shown) == (5, 6, 2, 2)
    assert [(d["stage"], d["count"]) for d in p.dropped] == [("business", 2), ("geocode", 1), ("distance", 1)]  # pipeline order, zero stages hidden
    assert p.written == p.kept + sum(d["count"] for d in p.dropped)
    assert build_pipeline([], [], 0).dropped == []


# ---- labels
def cand(qid, title):
    return Candidate(quest_id=qid, title=title, place_query="Taipei 101", bubble_ids=["b_night_markets"], llm_role="exploit", main_mission="m")


def build(tmp_path):
    s = Store(tmp_path / "d", seed=3, city="taipei", clock=lambda: "2026-11-15T00:00:00+00:00")
    c1, c2 = cand("q1", "Lanterns of Shilin"), cand("q2", "Hilltop Coffee")
    ev = {}
    ev["board"] = s.emit(BoardShownEvent(cards=[Card(candidate=c1, role="exploit", why="x"), Card(candidate=c2, role="probe", why="y")], candidates=[c1, c2, cand("q3", "T3")], learner="passthrough"))
    ev["decline"] = s.emit(FeedbackEvent(quest_id="q1", kind="decline", reason="too_far"))
    ev["custom"] = s.emit(FeedbackEvent(quest_id="q2", kind="decline", reason="custom", custom_text="no queues please"))
    ev["accept"] = s.emit(FeedbackEvent(quest_id="q2", kind="accept"))
    ev["rate"] = s.emit(FeedbackEvent(quest_id="q2", kind="rate", stars=5))
    ev["save"] = s.emit(FeedbackEvent(quest_id="q2", kind="save"))
    ev["abandon"] = s.emit(FeedbackEvent(quest_id="q1", kind="abandon", reason="tired"))
    ev["lu"] = s.emit(LearnerUpdateEvent(learner="demo", deltas=[BubbleDelta(bubble_id="b_night_markets", dtheta=0.175, dv=1.0)]))
    ev["lu0"] = s.emit(LearnerUpdateEvent(learner="demo", deltas=[]))
    ev["cadd"] = s.emit(ConstraintAddedEvent(constraint=Constraint(text="Raining", kind="raining")))
    ev["csoft"] = s.emit(ConstraintAddedEvent(constraint=Constraint(text="vegetarian only", kind="soft")))
    ev["crem"] = s.emit(ConstraintRemovedEvent(text="Raining"))
    typed = Bubble(id="b_board_games", name="Board Games", status="active", origin="user_explicit")
    ev["typed"] = s.emit(BubbleExtractedEvent(source="trip_dna", bubble=typed))
    ev["avoid"] = s.emit(BubbleExtractedEvent(source="trip_dna", bubble=Bubble(id="b_avoid_crowds", name="Avoid Crowds", status="avoided", origin="user_explicit")))
    ev["sugg"] = s.emit(BubbleExtractedEvent(source="bubble_suggest", bubble=Bubble(id="b_night_clubs", name="Night Clubs", status="suggested", origin="ai_inferred", because="Because you like Night Markets")))
    ev["wild"] = s.emit(BubbleExtractedEvent(source="wildcard", bubble=Bubble(id="b_hot_springs", name="Hot Springs", status="suggested", origin="wildcard_probe")))
    ev["note"] = s.emit(BubbleExtractedEvent(source="passport_note", bubble=Bubble(id="b_night_views", name="Night Views", status="suggested", origin="ai_inferred")))
    ev["alias"] = s.emit(BubbleExtractedEvent(source="bubble_suggest", alias_of="b_night_markets", alias="Evening Street Markets"))
    ev["retype"] = s.emit(BubbleExtractedEvent(source="trip_dna", merge_id="b_night_markets", alias="Evening Markets"))
    ev["keep"] = s.emit(BubbleStatusChangeEvent(bubble_id="b_night_clubs", action="keep"))
    ev["restore"] = s.emit(BubbleStatusChangeEvent(bubble_id="b_avoid_crowds", action="restore"))
    ev["drop"] = s.emit(BubbleStatusChangeEvent(bubble_id="b_museum_days", action="drop", snapshot=s.state.trip.bubbles["b_museum_days"].model_copy()))
    ev["battery"] = s.emit(SettingChangeEvent(setting="battery", value=1))
    ev["anchor"] = s.emit(SettingChangeEvent(setting="anchor", value={"lat": 25.03, "lng": 121.56, "label": "Taipei 101"}))
    ev["anchor0"] = s.emit(SettingChangeEvent(setting="anchor", value=None))
    ev["learner"] = s.emit(SettingChangeEvent(setting="adaptability", value="flexible"))
    ev["name"] = s.emit(SettingChangeEvent(setting="display_name", value="Bob"))
    ev["helpful"] = s.emit(HelpfulClickEvent(category="LORE"))
    ev["ask"] = s.emit(FieldNoteAnsweredEvent(quest_id="q2", question="Who built this and why? " * 5, note=FieldNote(type="LORE", title="t", text="x")))
    ev["mstart"] = s.emit(MissionAcceptedEvent(quest_id="q2"))
    ev["mdone"] = s.emit(MissionCompletedEvent(quest_id="q2", stamp=Stamp(quest_id="q2", title="Hilltop Coffee", city="taipei", stars=4)))
    ev["mgone"] = s.emit(MissionAbandonedEvent(quest_id="q1"))
    ev["pin"] = s.emit(StampPinChangeEvent(quest_id="q2", pinned=True))
    ev["arch"] = s.emit(ArchetypeUpdatedEvent(archetype=Archetype(title="Night Owl", bio="x")))
    ev["trip"] = s.emit(TripCreatedEvent(trip=Trip(trip_id="trip_2", name="Florence", city="florence", bubbles={"b_a": Bubble(id="b_a", name="A", status="active", origin="user_explicit")})))
    ev["blank"] = s.emit(TripCreatedEvent(trip=Trip(trip_id="trip_3", city="taipei")))
    ev["switch"] = s.emit(TripSwitchedEvent(trip_id="trip_1"))
    ev["undo"] = s.emit(UndoEvent(target_id=ev["decline"].id))
    return s, ev


@pytest.mark.parametrize("key,expected", [
    ("board", "Board #1: passthrough picked 2 of 3 verified quests"),
    ("decline", "You declined “Lanterns of Shilin”: too far"),
    ("custom", "You declined “Hilltop Coffee”: no queues please"),
    ("accept", "You accepted “Hilltop Coffee”"),
    ("rate", "You rated “Hilltop Coffee” 5 stars"),
    ("save", "You saved “Hilltop Coffee” to your preferences"),
    ("abandon", "You abandoned “Lanterns of Shilin”: too tired"),
    ("lu", "demo adjusted: “Night Markets” liking +0.17, confidence +1.00"),
    ("lu0", "demo made no changes"),
    ("cadd", "Constraint added: “Raining” (hard filter)"),
    ("csoft", "Constraint added: “vegetarian only” (hint for the guide)"),
    ("crem", "Constraint removed: “Raining”"),
    ("typed", "You added “Board Games”"),
    ("avoid", "You added “Avoid Crowds” to avoid"),
    ("sugg", "The guide suggested “Night Clubs” (Because you like Night Markets)"),
    ("wild", "The guide suggested “Hot Springs” as something new to test"),
    ("note", "The guide suggested “Night Views” from your note"),
    ("alias", "“Evening Street Markets” is the same as “Night Markets”: kept the original"),
    ("retype", "You mentioned “Night Markets” again: kept it (also called “Evening Markets”)"),
    ("keep", "You kept “Night Clubs”"),
    ("restore", "You restored “Avoid Crowds”"),
    ("drop", "You dropped “Museum Days” from this trip"),
    ("battery", "Social battery: Observer"),
    ("anchor", "You are near Taipei 101"),
    ("anchor0", "Location cleared"),
    ("learner", "Adaptability: flexible"),
    ("name", "Name changed to Bob"),
    ("helpful", "You found a lore note helpful"),
    ("mstart", "Mission started: “Hilltop Coffee”"),
    ("mdone", "Mission completed: “Hilltop Coffee” (4★)"),
    ("mgone", "Mission abandoned: “Lanterns of Shilin”"),
    ("pin", "Stamp pinned to your showcase: “Hilltop Coffee”"),
    ("arch", "Archetype updated: “Night Owl”"),
    ("trip", "New trip: Florence (Florence), loaded 1 interests"),
    ("blank", "New trip: Taipei (Taipei), blank"),
    ("switch", "Switched to trip Taipei"),
    ("undo", "Undid: You declined “Lanterns of Shilin”: too far"),
])
def test_event_labels(tmp_path, key, expected):
    s, ev = build(tmp_path)
    assert event_label(ev[key], Names(s.state, s.events)) == expected


def test_long_questions_are_shortened_and_kinds_cover_every_event(tmp_path):
    s, ev = build(tmp_path)
    n = Names(s.state, s.events)
    assert event_label(ev["ask"], n).endswith("…”") and len(event_label(ev["ask"], n)) < 100
    kinds = {event_kind(e) for e in ev.values()}
    assert kinds == {"feedback", "constraint", "interest", "board", "mission", "setting", "trip", "note", "undo"}
    assert all(event_label(e, n) for e in s.events)  # nothing is left without a sentence


def test_names_of_dropped_bubbles_and_unknown_quests_still_resolve(tmp_path):
    s, ev = build(tmp_path)
    n = Names(s.state, s.events)
    assert n.bubble("b_museum_days") == "“Museum Days”"  # dropped, known through its snapshot
    assert n.bubble("b_unknown_thing") == "“unknown thing”" and n.quest("q_zzz") == "“q_zzz”"


# ---- learner summary
def test_learner_summary_from_docstring():
    from learners import Passthrough

    class Toy:
        """A toy learner that picks at random.

        More detail that should not be shown.
        """

    class NoDoc:
        pass

    assert learner_summary(Toy) == "A toy learner that picks at random."
    assert learner_summary(Passthrough).startswith("Placeholder learner: it does NOT learn")
    assert "docstring" in learner_summary(NoDoc)


# ---- through the API
@pytest.fixture
def client():
    return TestClient(app)


def test_telemetry_has_readable_events_pipeline_and_summary(client):
    j = client.get("/dev/telemetry").json()
    assert j["pipeline"] is None and j["trip_name"] == "Taipei" and j["feedback_count"] == 0
    assert j["learner_summary"].startswith("Placeholder learner") and j["learner"] == "passthrough"
    board = client.get("/board").json()
    qid = board["board"][0]["candidate"]["quest_id"]
    client.post("/feedback", json={"quest_id": qid, "kind": "decline", "reason": "too_far"})
    client.post("/bubbles/b_museum_days/drop")
    j = client.get("/dev/telemetry").json()
    labels = [e["label"] for e in j["events"]]
    title = board["board"][0]["candidate"]["title"]
    assert f"You declined “{title}”: too far" in labels and "You dropped “Museum Days” from this trip" in labels
    assert any(l.startswith("Constraint added: “Too far” (hard filter)") for l in labels) and any(l.startswith("Board #1:") for l in labels)
    assert {e["kind"] for e in j["events"]} >= {"feedback", "constraint", "board", "interest"}
    assert all(e["summary"] for e in j["events"])  # the technical summary is still there
    p = j["pipeline"]
    assert p["interests_sent"] == 5 and p["shown"] == 6 and p["written"] == p["kept"] + sum(d["count"] for d in p["dropped"])
    assert all(a["reason_plain"] for a in j["audit"])


def test_pipeline_explains_what_the_checks_removed(client):
    client.post("/settings", json={"battery": 1})
    client.post("/settings", json={"add_constraint": "It is raining"})
    client.get("/board")
    j = client.get("/dev/telemetry").json()
    p = j["pipeline"]
    assert p["written"] == p["kept"] + sum(d["count"] for d in p["dropped"]) and p["kept"] >= p["shown"]
    stages = {d["stage"]: d for d in p["dropped"]}
    assert stages and all(d["label"] and d["count"] > 0 for d in stages.values())  # the mock bank respects hints, so there may be little to drop
    dropped = [a for a in j["audit"] if a["status"] == "dropped"]
    assert not any(a["reason_plain"].startswith(("social level", "place already", "raining:", "budget only")) for a in dropped)  # no raw codes


def test_pipeline_shows_drops_when_the_ai_ignores_a_rule(client):
    from app.models import Constraint, ConstraintAddedEvent
    store = get_store()
    store.emit(SettingChangeEvent(setting="battery", value=1))
    store.emit(ConstraintAddedEvent(constraint=Constraint(text="Tired", kind="tired")))
    store.emit(SettingChangeEvent(setting="anchor", value={"lat": 25.0339, "lng": 121.5645, "label": "Taipei 101"}))
    client.get("/board")
    p = client.get("/dev/telemetry").json()["pipeline"]
    assert p["written"] > p["kept"]  # tired + anchor: far quests were written by the mock and removed by the checks
    assert any(d["stage"] == "distance" and "too far" in d["label"] for d in p["dropped"])
