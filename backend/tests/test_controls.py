from app import config, controls
from app.models import Bubble, Trip


def mk(**kw):
    d = dict(id="b_a", name="A", theta=0.0, v=1.0, status="suggested", origin="ai_inferred")
    d.update(kw)
    return Bubble(**d)


def trip(*bs, **kw):
    return Trip(trip_id="t", city="taipei", bubbles={b.id: b for b in bs}, **kw)


def test_keep_floor():
    t = trip(mk())
    controls.keep(t, "b_a")
    assert t.bubbles["b_a"].status == "active" and t.bubbles["b_a"].theta == config.KEEP_FLOOR
    t = trip(mk(theta=0.9))
    controls.keep(t, "b_a")
    assert t.bubbles["b_a"].theta == 0.9  # never lowered


def test_restore():
    t = trip(mk(status="avoided", theta=-1.0, d=3))
    controls.restore(t, "b_a")
    b = t.bubbles["b_a"]
    assert (b.status, b.theta, b.d) == ("active", config.RESTORE_THETA, 0)


def test_drop_removes_from_this_trip_only_and_remembers_it():
    t1, t2 = trip(mk(), mk(id="b_b", name="B")), trip(mk())
    gone = controls.drop(t1, "b_a")
    assert gone.id == "b_a" and "b_a" not in t1.bubbles and t1.dropped == ["b_a"]
    assert "b_a" in t2.bubbles and t2.dropped == []  # other trips keep theirs
    assert controls.drop(t1, "b_a") is None and t1.dropped == ["b_a"]  # idempotent, no duplicate tombstone
    assert "b_b" in t1.bubbles


def test_drop_is_not_avoid():
    # dropping says nothing about taste: no avoided bubble appears, nothing else changes
    t = trip(mk(status="active", theta=0.8), mk(id="b_b", name="B", status="active", theta=0.6))
    controls.drop(t, "b_a")
    assert t.bubbles["b_b"].theta == 0.6 and not any(b.status == "avoided" for b in t.bubbles.values())


def test_undrop_restores_bubble_and_clears_tombstone():
    t = trip(mk())
    b = controls.drop(t, "b_a")
    controls.undrop(t, b)
    assert "b_a" in t.bubbles and t.dropped == []


def test_copy_keeps_taste_and_resets_confidence():
    src = trip(mk(id="b_x", name="X", status="active", theta=1.4, v=7.0, d=2, origin="user_explicit", theme="food", aliases=["Ex"], created_at="2026"),
               mk(id="b_y", name="Y", status="avoided", theta=-1.0, v=3.0, origin="user_explicit"),
               mk(id="b_z", name="Z", status="suggested", theta=0.0, v=1.0))
    src.dropped = ["b_old"]
    out = controls.copy_bubbles(src)
    assert set(out) == {"b_x", "b_y", "b_z"}
    x = out["b_x"]
    assert (x.status, x.theta, x.origin, x.theme, x.aliases) == ("active", 1.4, "user_explicit", "food", ["Ex"])
    assert (x.v, x.d, x.created_at) == (1.0, 0, "")  # a prior with fresh uncertainty; not 'new'
    assert out["b_y"].status == "avoided" and out["b_z"].status == "suggested"
    assert out["b_x"] is not src.bubbles["b_x"] and src.bubbles["b_x"].v == 7.0  # a copy, the source is untouched


def test_retype_avoided_and_floor():
    t = trip(mk(status="avoided", theta=-1.0, d=2))
    controls.retype(t, "b_a")
    b = t.bubbles["b_a"]
    assert (b.status, b.theta, b.d) == ("active", config.RETYPED_FLOOR, 0)
    t = trip(mk(status="active", theta=1.5, d=1))
    controls.retype(t, "b_a")
    assert t.bubbles["b_a"].theta == 1.5 and t.bubbles["b_a"].d == 1


def test_new_bubbles():
    assert controls.new_typed("Quiet Cafés").theta == 0.8
    assert controls.new_typed("Quiet Cafés").id == "b_quiet_cafes"
    a = controls.new_user_avoided("Avoid Tourist Traps")
    assert a.status == "avoided" and a.origin == "user_explicit"
    s = controls.new_suggested("Local Markets", origin="wildcard_probe")
    assert (s.status, s.theta, s.origin) == ("suggested", 0.0, "wildcard_probe")


def test_top3_and_drift():
    t = trip(mk(id="b_1", name="One", status="active", theta=0.9), mk(id="b_2", name="Two", status="active", theta=0.8),
             mk(id="b_3", name="Three", status="active", theta=0.8, v=2.0), mk(id="b_4", name="Four", status="active", theta=0.1),
             mk(id="b_5", name="Five", status="suggested", theta=2.0))
    assert controls.top3_ids(t) == ["b_1", "b_3", "b_2"]  # suggested excluded; tie -> higher v
    assert not controls.archetype_drift(["b_1", "b_2", "b_3"], ["b_3", "b_1", "b_2"])  # order irrelevant
    assert controls.archetype_drift(["b_1", "b_2", "b_3"], ["b_1", "b_2", "b_4"])
