import math

from app import config
from app.models import Bubble, Profile, Trip
from app.selection import select_prompt_bubbles


def b(i, theta=0.8, v=1.0, status="active", name=None):
    return Bubble(id=f"b_{i}", name=name or i.title(), theta=theta, v=v, status=status, origin="user_explicit")


def setup(*bs, enabled=None, **tk):
    p = Profile(bubbles={x.id: x for x in bs})
    t = Trip(trip_id="t", city="taipei", enabled_bubble_ids=list(enabled if enabled is not None else p.bubbles), **tk)
    return p, t


def ids(bs):
    return [x.id for x in bs]


def test_favourites_by_theta_probes_by_uncertainty():
    p, t = setup(b("a", 1.5), b("b", 1.2), b("c", 1.0), b("d", 0.1, v=1.0), b("e", 0.0, v=4.0), b("f", 0.0, v=0.25, status="suggested"))
    r = select_prompt_bubbles(p, t)
    assert ids(r.favourites) == ["b_a", "b_b", "b_c"]
    # probes: highest 1/sqrt(v) first: f (v .25 -> 2.0), then d (1.0), e (0.5)
    assert ids(r.probes) == ["b_f", "b_d"]
    assert math.isclose(1 / math.sqrt(0.25), 2.0)


def test_suggested_never_favourite_even_with_high_theta():
    p, t = setup(b("a", 0.5), b("s", 2.0, status="suggested"))
    assert ids(select_prompt_bubbles(p, t).favourites) == ["b_a"]


def test_muted_and_avoided_excluded_and_avoid_themes():
    p, t = setup(b("a"), b("m"), b("x", -1.0, status="avoided", name="Tourist Traps"), enabled=["b_a", "b_x"])
    r = select_prompt_bubbles(p, t)
    assert ids(r.favourites) == ["b_a"] and r.probes == []  # muted b_m and avoided b_x never sent as bubbles
    assert r.avoid_themes == ["Tourist Traps"]


def test_probes_tie_break_theta_then_rotation_and_determinism():
    bs = [b(c, 0.8) for c in "abcdefgh"]
    p, t = setup(*bs)
    r1, r2 = select_prompt_bubbles(p, t, 3), select_prompt_bubbles(p, t, 3)
    assert ids(r1.favourites) == ids(r2.favourites) and ids(r1.probes) == ids(r2.probes)  # deterministic
    seen = {tuple(ids(select_prompt_bubbles(p, t, n).favourites)) for n in range(12)}
    assert len(seen) > 1  # exact ties rotate with the board counter (DECISIONS #49)
    # but real differences always win over the rotation
    p2, t2 = setup(b("a", 1.9), *[b(c, 0.8) for c in "bcdefgh"])
    assert all(select_prompt_bubbles(p2, t2, n).favourites[0].id == "b_a" for n in range(12))


def test_wildcard_cap():
    many = [b(f"s{i}", 0.0, status="suggested") for i in range(config.MAX_SUGGESTED_BUBBLES)]
    p, t = setup(b("a"), *many)
    assert select_prompt_bubbles(p, t).wildcard_allowed is False
    p, t = setup(b("a"), *many[:-1])
    assert select_prompt_bubbles(p, t).wildcard_allowed is True


def test_few_bubbles():
    p, t = setup(b("a"))
    r = select_prompt_bubbles(p, t)
    assert ids(r.favourites) == ["b_a"] and r.probes == []
    p, t = setup()
    r = select_prompt_bubbles(p, t)
    assert r.favourites == [] and r.probes == []
