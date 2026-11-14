"""SKELETON_SPEC §11: the Learner interface is a team contract. This test pins it."""
import inspect

from learners import Passthrough
from learners.base import Feedback, History, Learner


def params(fn):
    return list(inspect.signature(fn).parameters)


def test_protocol_signatures_are_exactly_section_11():
    assert params(Learner.score) == ["self", "cands", "hist"]
    assert params(Learner.select) == ["self", "cands", "scores", "hist"]
    assert params(Learner.update) == ["self", "fb", "hist"]
    assert "name" in Learner.__annotations__


def test_passthrough_matches_protocol():
    for m in ("score", "select", "update"):
        assert params(getattr(Passthrough, m)) == params(getattr(Learner, m))
    assert Passthrough.name == "passthrough"


def test_feedback_and_history_fields():
    assert [f for f in Feedback.__dataclass_fields__][:5] == ["quest_id", "bubble_ids", "kind", "y", "shown_with"][:5]
    assert {"bubbles", "trip", "past"} <= set(History.__dataclass_fields__)
    assert hasattr(History, "apply_bubble_deltas")
