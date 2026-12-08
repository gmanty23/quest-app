"""The experimental quest catalogue (eval/assets/catalogue_<city>.json, DECISIONS #137): load, check, turn into bubbles.

Interest ids (`th_*`) are the bubble ids of every simulated trip, so results compare across runs and learners.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from eval import ASSETS

MIN_SINGLE = 6  # single-theme quests per interest
MIN_PARTNERS = 3  # other interests each interest shares a pair quest with
MIN_CONJ = 6  # quests holding both themes of a conjunctive pair
MAX_PLACE_USES = 2  # a place may host at most 2 quests (different angles)


@dataclass(frozen=True)
class Quest:
    id: str
    themes: tuple[str, ...]
    title: str
    place: str
    neighborhood: str
    indoor: bool
    social_level: int
    cost_tier: str
    hook: str


@dataclass
class Catalogue:
    city: str
    interests: dict[str, dict]  # id -> {"name", "similar"}
    conjunctive: list[tuple[str, str]]
    quests: list[Quest]
    by_themes: dict[frozenset, list[Quest]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        idx: dict[frozenset, list[Quest]] = defaultdict(list)
        for q in self.quests:
            idx[frozenset(q.themes)].append(q)
        self.by_themes = dict(idx)

    def name(self, theme: str) -> str:
        return self.interests[theme]["name"]

    def with_exact(self, themes) -> list[Quest]:
        """Quests whose themes are exactly this set."""
        return self.by_themes.get(frozenset(themes), [])

    def within(self, allowed: set[str]) -> list[Quest]:
        """Quests whose themes all lie in `allowed`."""
        return [q for q in self.quests if set(q.themes) <= allowed]

    def get(self, qid: str) -> Quest:
        return self._by_id()[qid]

    def _by_id(self) -> dict[str, Quest]:
        if not hasattr(self, "_ids"):
            self._ids = {q.id: q for q in self.quests}  # type: ignore[attr-defined]
        return self._ids  # type: ignore[attr-defined]


def parse(data: dict) -> Catalogue:
    quests = [Quest(id=q["id"], themes=tuple(q["themes"]), title=q["title"], place=q["place"],
                    neighborhood=q.get("neighborhood", ""), indoor=bool(q.get("indoor", False)),
                    social_level=int(q.get("social_level", 2)), cost_tier=q.get("cost_tier", "budget"), hook=q.get("hook", ""))
              for q in data["quests"]]
    return Catalogue(city=data["city"], interests=dict(data["interests"]),
                     conjunctive=[tuple(p) for p in data.get("conjunctive", [])], quests=quests)  # type: ignore[misc]


@lru_cache(maxsize=4)
def load(city: str = "taipei", path: str | None = None) -> Catalogue:
    p = Path(path) if path else ASSETS / f"catalogue_{city}.json"
    return parse(json.loads(p.read_text(encoding="utf-8")))


def check_catalogue(cat: Catalogue) -> list[str]:
    """Every broken design rule, in words ([] = the catalogue is usable)."""
    problems: list[str] = []
    ids = Counter(q.id for q in cat.quests)
    problems += [f"quest id {i!r} is used {n} times" for i, n in ids.items() if n > 1]
    titles = Counter(q.title.lower() for q in cat.quests)
    problems += [f"title {t!r} is used {n} times" for t, n in titles.items() if n > 1]
    places = Counter(q.place.lower() for q in cat.quests)
    problems += [f"place {p!r} hosts {n} quests (max {MAX_PLACE_USES})" for p, n in places.items() if n > MAX_PLACE_USES]
    for q in cat.quests:
        unknown = [t for t in q.themes if t not in cat.interests]
        if unknown:
            problems.append(f"{q.id}: unknown interests {unknown}")
        if not 1 <= len(q.themes) <= 3 or len(set(q.themes)) != len(q.themes):
            problems.append(f"{q.id}: needs 1-3 different interests")
        if "th_" in q.hook or "th_" in q.title:
            problems.append(f"{q.id}: an interest id leaks into the text")
        if not q.hook or not q.title or not q.place:
            problems.append(f"{q.id}: title, place and hook are required")
        if q.social_level not in (1, 2, 3) or q.cost_tier not in ("free", "budget", "mid", "high"):
            problems.append(f"{q.id}: bad social_level or cost_tier")
    partners: dict[str, set[str]] = defaultdict(set)
    for q in cat.quests:
        for t in q.themes:
            partners[t] |= set(q.themes) - {t}
    for t in cat.interests:
        n_single = len(cat.with_exact([t]))
        if n_single < MIN_SINGLE:
            problems.append(f"{t}: {n_single} single-interest quests (min {MIN_SINGLE})")
        if len(partners[t]) < MIN_PARTNERS:
            problems.append(f"{t}: pairs with {len(partners[t])} other interests (min {MIN_PARTNERS})")
        for s in cat.interests[t].get("similar", []):
            if s not in cat.interests:
                problems.append(f"{t}: similar interest {s!r} is unknown")
    for a, b in cat.conjunctive:
        n = sum(1 for q in cat.quests if a in q.themes and b in q.themes)
        if n < MIN_CONJ:
            problems.append(f"conjunctive pair {a}+{b}: {n} shared quests (min {MIN_CONJ})")
    return problems
