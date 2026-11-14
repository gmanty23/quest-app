import pytest

from app.models import ReasonPart
from app.signals import constraint_from_text, feedback_signal


def sig(*a, **k):
    s = feedback_signal(*a, **k)
    return s.y, [(c.text, c.kind) for c in s.constraints], s.battery_delta, s.avoid_themes


@pytest.mark.parametrize("args,kwargs,expected", [
    (("accept",), {}, (1.0, [], 0, [])),
    (("decline", "not_interested"), {}, (0.0, [], 0, [])),
    (("decline", "too_far"), {}, (None, [("Too far", "too_far")], 0, [])),
    (("decline", "too_expensive"), {}, (None, [("Too expensive", "budget_only")], 0, [])),
    (("decline", "raining"), {}, (None, [("Raining", "raining")], 0, [])),
    (("decline", "tired"), {}, (None, [("Tired", "tired")], 0, [])),
    (("decline", "battery"), {}, (None, [], -1, [])),
    (("decline",), {}, (None, [], 0, [])),
    (("abandon",), {}, (None, [], 0, [])),
    (("abandon", "not_interested"), {}, (0.0, [], 0, [])),
    (("abandon", "too_far"), {}, (None, [("Too far", "too_far")], 0, [])),
    (("rate",), {"stars": 5}, (1.0, [], 0, [])),
    (("rate",), {"stars": 3}, (0.5, [], 0, [])),
    (("rate",), {"stars": 1}, (0.0, [], 0, [])),
    (("rate",), {"stars": 2}, (0.25, [], 0, [])),
    (("rate",), {"stars": 2, "save_pref": True}, (1.0, [], 0, [])),  # save_pref wins: same single event
    (("save",), {"save_pref": True}, (1.0, [], 0, [])),
    (("rate",), {}, (None, [], 0, [])),
])
def test_signal_table(args, kwargs, expected):
    assert sig(*args, **kwargs) == expected


def test_custom_without_classifier_is_soft_hint():
    y, cons, bat, _ = sig("decline", "custom", custom_text="I am allergic to peanuts")
    assert y is None and cons == [("I am allergic to peanuts", "soft")]


def test_custom_classified_taste_and_situation():
    parts = [ReasonPart(kind="TASTE_DISLIKE", text="hate crowds of tourists", avoid_theme="Tourist Crowds"),
             ReasonPart(kind="SITUATIONAL", text="it is pouring rain", constraint="raining")]
    y, cons, _, avoid = sig("decline", "custom", custom_text="x", classification=parts)
    assert y == 0.0 and avoid == ["Tourist Crowds"] and cons == [("it is pouring rain", "raining")]


def test_custom_situational_only_has_no_y():
    parts = [ReasonPart(kind="SITUATIONAL", text="my feet hurt")]
    y, cons, _, _ = sig("decline", "custom", custom_text="x", classification=parts)
    assert y is None and cons == [("my feet hurt", "soft")]


def test_unknown_kind_raises():
    with pytest.raises(ValueError):
        feedback_signal("dance")


@pytest.mark.parametrize("text,kind", [
    ("Raining", "raining"), ("it's pouring, bring umbrella", "raining"), ("I'm so tired", "tired"),
    ("too far away", "too_far"), ("something cheap please", "budget_only"), ("Want to Shop", "soft"),
    ("vegetarian only", "soft"),
])
def test_constraint_keywords(text, kind):
    assert constraint_from_text(text).kind == kind
