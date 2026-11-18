import math

from app.models import Bubble, Trip
from app.selection import select_prompt_bubbles


def b(i, theta=0.8, v=1.0, status="active", name=None):
    return Bubble(id=f"b_{i}", name=name or i.title(), theta=theta, v=v, status=status, origin="user_explicit")


def setup(*bs, **tk):
    return Trip(trip_id="t", city="taipei", bubbles={x.id: x for x in bs}, **tk)


def ids(bs):
    return [x.id for x in bs]


def test_favourites_by_theta_probes_by_uncertainty():
    t = setup(b("a", 1.5), b("b", 1.2), b("c", 1.0), b("d", 0.1, v=1.0), b("e", 0.0, v=4.0), b("f", 0.0, v=0.25, status="suggested"))
    r = select_prompt_bubbles(t)
    assert ids(r.favourites) == ["b_a", "b_b", "b_c"]
    # probes: highest 1/sqrt(v) first: f (v .25 -> 2.0), then d (1.0), e (0.5)
    assert ids(r.probes) == ["b_f", "b_d"]
    assert math.isclose(1 / math.sqrt(0.25), 2.0)


def test_suggested_never_favourite_even_with_high_theta():
    t = setup(b("a", 0.5), b("s", 2.0, status="suggested"))
    assert ids(select_prompt_bubbles(t).favourites) == ["b_a"]


def test_avoided_are_never_sent_as_bubbles_but_listed_as_avoid_themes():
    t = setup(b("a"), b("x", -1.0, status="avoided", name="Tourist Traps"))
    r = select_prompt_bubbles(t)
    assert ids(r.favourites) == ["b_a"] and r.probes == []
    assert r.avoid_themes == ["Tourist Traps"]


def test_a_dropped_bubble_is_simply_not_there():
    t = setup(b("a"), b("m"))
    t.bubbles.pop("b_m")
    t.dropped.append("b_m")
    r = select_prompt_bubbles(t)
    assert ids(r.favourites) == ["b_a"] and r.avoid_themes == []  # dropping is not avoiding


def test_each_trip_selects_from_its_own_set():
    t1, t2 = setup(b("a"), b("b")), setup(b("c"))
    assert set(ids(select_prompt_bubbles(t1).favourites)) == {"b_a", "b_b"}
    assert ids(select_prompt_bubbles(t2).favourites) == ["b_c"]


def test_probes_tie_break_theta_then_rotation_and_determinism():
    t = setup(*[b(c, 0.8) for c in "abcdefgh"])
    r1, r2 = select_prompt_bubbles(t, 3), select_prompt_bubbles(t, 3)
    assert ids(r1.favourites) == ids(r2.favourites) and ids(r1.probes) == ids(r2.probes)  # deterministic
    seen = {tuple(ids(select_prompt_bubbles(t, n).favourites)) for n in range(12)}
    assert len(seen) > 1  # exact ties rotate with the board counter (DECISIONS #49)
    t2 = setup(b("a", 1.9), *[b(c, 0.8) for c in "bcdefgh"])
    assert all(select_prompt_bubbles(t2, n).favourites[0].id == "b_a" for n in range(12))


def test_a_bubble_on_probe_hold_is_never_a_probe():  # a declined wildcard (DECISIONS #76)
    held = b("held", 0.0, status="suggested")
    held.probe_hold = True
    r = select_prompt_bubbles(setup(b("a"), held, b("other", 0.0, status="suggested")))
    assert "b_held" not in ids(r.probes) and "b_other" in ids(r.probes)


def test_few_bubbles():
    r = select_prompt_bubbles(setup(b("a")))
    assert ids(r.favourites) == ["b_a"] and r.probes == []
    r = select_prompt_bubbles(setup())
    assert r.favourites == [] and r.probes == []
