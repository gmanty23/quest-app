from app import config, controls
from app.models import Bubble, Profile, Trip


def mk(**kw):
    d = dict(id="b_a", name="A", theta=0.0, v=1.0, status="suggested", origin="ai_inferred")
    d.update(kw)
    return Bubble(**d)


def prof(*bs):
    return Profile(bubbles={b.id: b for b in bs})


def test_keep_floor():
    p = prof(mk())
    controls.keep(p, "b_a")
    assert p.bubbles["b_a"].status == "active" and p.bubbles["b_a"].theta == config.KEEP_FLOOR
    p = prof(mk(theta=0.9))
    controls.keep(p, "b_a")
    assert p.bubbles["b_a"].theta == 0.9  # never lowered


def test_restore():
    p = prof(mk(status="avoided", theta=-1.0, d=3))
    controls.restore(p, "b_a")
    b = p.bubbles["b_a"]
    assert (b.status, b.theta, b.d) == ("active", config.RESTORE_THETA, 0)


def test_mute_is_per_trip():
    t1 = Trip(trip_id="1", city="taipei", enabled_bubble_ids=["b_a", "b_b"])
    t2 = Trip(trip_id="2", city="taipei", enabled_bubble_ids=["b_a", "b_b"])
    controls.mute(t1, "b_a")
    assert t1.enabled_bubble_ids == ["b_b"] and t2.enabled_bubble_ids == ["b_a", "b_b"]
    controls.unmute(t1, "b_a")
    assert "b_a" in t1.enabled_bubble_ids
    controls.unmute(t1, "b_a")
    assert t1.enabled_bubble_ids.count("b_a") == 1


def test_retype_avoided_and_floor():
    p = prof(mk(status="avoided", theta=-1.0, d=2))
    controls.retype(p, "b_a")
    b = p.bubbles["b_a"]
    assert (b.status, b.theta, b.d) == ("active", config.RETYPED_FLOOR, 0)
    p = prof(mk(status="active", theta=1.5, d=1))
    controls.retype(p, "b_a")
    assert p.bubbles["b_a"].theta == 1.5 and p.bubbles["b_a"].d == 1


def test_new_bubbles():
    assert controls.new_typed("Quiet Cafés").theta == 0.8
    assert controls.new_typed("Quiet Cafés").id == "b_quiet_cafes"
    a = controls.new_user_avoided("Avoid Tourist Traps")
    assert a.status == "avoided" and a.origin == "user_explicit"
    s = controls.new_suggested("Local Markets", origin="wildcard_probe")
    assert (s.status, s.theta, s.origin) == ("suggested", 0.0, "wildcard_probe")


def test_top3_and_drift():
    p = prof(mk(id="b_1", name="One", status="active", theta=0.9), mk(id="b_2", name="Two", status="active", theta=0.8),
             mk(id="b_3", name="Three", status="active", theta=0.8, v=2.0), mk(id="b_4", name="Four", status="active", theta=0.1),
             mk(id="b_5", name="Five", status="suggested", theta=2.0))
    assert controls.top3_ids(p) == ["b_1", "b_3", "b_2"]  # suggested excluded; tie -> higher v
    assert not controls.archetype_drift(["b_1", "b_2", "b_3"], ["b_3", "b_1", "b_2"])  # order irrelevant
    assert controls.archetype_drift(["b_1", "b_2", "b_3"], ["b_1", "b_2", "b_4"])
