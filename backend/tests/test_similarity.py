import json
from pathlib import Path

import pytest

from app import badges
from app.similarity import is_same, jaccard, relate, tokens

PAIRS = json.loads((Path(__file__).parent / "fixtures" / "bubble_pairs.json").read_text(encoding="utf-8"))["pairs"]


def verdict(a, b):
    return relate([a], [{"id": "b_x", "name": b, "theme": badges.theme_for(b)}])[0]


def test_labelled_pairs_have_all_three_classes():
    from collections import Counter
    c = Counter(p["label"] for p in PAIRS)
    assert set(c) == {"same", "related", "different"} and all(n >= 12 for n in c.values())


def test_fallback_never_calls_different_or_related_things_the_same():
    """Precision first: a false SAME silently swallows a new interest."""
    wrong = [(p["a"], p["b"], p["label"]) for p in PAIRS if p["label"] != "same" and verdict(p["a"], p["b"]).relation == "same"]
    assert wrong == []


def test_fallback_recalls_most_easy_synonyms_and_is_honest_about_the_hard_ones():
    same = [p for p in PAIRS if p["label"] == "same"]
    hit = [p for p in same if verdict(p["a"], p["b"]).relation == "same"]
    assert len(hit) / len(same) >= 0.6, [(p["a"], p["b"]) for p in same if p not in hit]
    missed = {(p["a"], p["b"]) for p in same} - {(p["a"], p["b"]) for p in hit}
    assert ("夜市", "Night Markets") in missed  # other languages need the LLM judge; the fallback does not pretend


def test_fallback_finds_related_for_a_good_share_of_related_pairs():
    rel = [p for p in PAIRS if p["label"] == "related"]
    hit = [p for p in rel if verdict(p["a"], p["b"]).relation == "related"]
    assert len(hit) / len(rel) >= 0.5


@pytest.mark.parametrize("a,b,expected", [
    ("Night Markets", "Evening Street Markets", True), ("Night Markets", "Night Clubs", False),
    ("Quiet Cafés", "Calm Coffee Shops", True), ("Hot Springs", "Onsen", True), ("Street Food", "Street Eats", True),
    ("Local Markets", "Night Markets", False), ("Museum Days", "Museums", True), ("Temples", "Temples & Shrines", True),
    ("Hiking Trails", "Scenic Walks", False), ("", "x", False),
])
def test_is_same(a, b, expected):
    assert is_same(a, b) is expected


def test_tokens_and_jaccard():
    assert tokens("Quiet Cafés") == tokens("calm coffee shops") == frozenset({"quiet", "cafe"})
    assert tokens("The Night Markets of Taipei") >= {"night", "market", "taipei"}
    assert jaccard(frozenset("ab"), frozenset("bc")) == pytest.approx(1 / 3) and jaccard(frozenset(), frozenset("a")) == 0.0


def test_related_reason_names_the_bubbles_and_picks_at_most_two():
    ex = [{"id": f"b_{i}", "name": n, "theme": badges.theme_for(n)} for i, n in
          enumerate(["Night Markets", "Night Clubs", "Night Photography", "Street Food"])]
    v = relate(["Night Walks"], ex)[0]
    assert v.relation == "related" and len(v.related_to) == 2 and v.reason.startswith("Because you like ")
    assert all(n in v.reason for n in [ex[int(i[2:])]["name"] for i in v.related_to])


def test_one_verdict_per_tag_in_order_and_theme_is_always_valid():
    vs = relate(["Hiking", "Karaoke", "Zzzz"], [])
    assert [v.tag for v in vs] == ["Hiking", "Karaoke", "Zzzz"]
    assert all(v.theme in badges.THEME_IDS and v.relation == "different" for v in vs)


@pytest.mark.parametrize("name,theme", [
    ("Night Markets", "nightlife"), ("Street Food", "food"), ("Quiet Cafés", "food"), ("Temples & Shrines", "culture"),
    ("Scenic Walks", "nature"), ("Museum Days", "culture"), ("Hiking Trails", "nature"), ("Local Markets", "shopping"),
    ("Avoid Tourist Traps", "other"), ("Hot Springs", "wellness"), ("Renaissance Architecture", "culture"),
    ("City Views", "city"), ("b_night_markets", "nightlife"),
    # tags that used to be stranded in "Other" (and one that was wrongly Shopping)
    ("Soccer & Local Teams", "nature"), ("Photography", "culture"), ("Anime & Manga", "culture"), ("Calligraphy", "culture"),
    ("Live Jazz", "nightlife"), ("Bookstores", "culture"), ("Cooking Classes", "food"), ("Board Games", "nightlife"),
    ("Craft Beer", "nightlife"), ("Vintage Shops", "shopping"), ("Yoga", "wellness"), ("Youth Culture", "culture"),
    ("Tea Culture", "food"), ("Bubble Tea", "food"), ("Street Art", "culture"), ("Temple Architecture", "culture"),
    ("Sunrise Hikes", "nature"), ("Traditional Medicine", "wellness"), ("Night Views", "nightlife"),
    # still unknown to the lookup: Other (the LLM places these when a key exists)
    ("Movies Set In Taipei", "culture"), ("Origami Folding", "other"), ("Zzzz", "other"), ("夜市", "other"),
])
def test_theme_lookup(name, theme):
    assert badges.theme_for(name) == theme


def test_themes_are_a_fixed_list_with_colours():
    assert [t["id"] for t in badges.THEMES] == list(badges.THEME_IDS) and badges.THEME_IDS[-1] == "other"
    assert all(t["color"].startswith("#") and t["label"] for t in badges.THEMES) and len(badges.THEMES) == 8


def test_the_lookup_covers_most_everyday_tags():
    tags = ["Ramen", "Night Markets", "Hiking Trails", "Museum Days", "Bubble Tea", "Photography", "Live Jazz", "Bookstores", "Soccer",
            "Cooking Classes", "Craft Beer", "Vintage Shops", "Hot Springs", "City Views", "Street Art", "Temple Visits", "Sunset Walks",
            "Yoga", "Karaoke", "Anime", "Zoo", "Calligraphy", "Dumplings", "Board Games", "Skyline"]
    other = [t for t in tags if badges.theme_for(t) == "other"]
    assert other == [], other
