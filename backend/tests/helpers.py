"""Shared test helpers (not fixtures)."""
from __future__ import annotations

import json
from types import SimpleNamespace


def qb_vars(**over) -> dict:
    v = {
        "city": "Taipei",
        "favourites": "b_night_markets: Night Markets\nb_temples_shrines: Temples & Shrines\nb_street_food: Street Food",
        "probes": "b_museum_days: Museum Days\nb_hiking_trails: Hiking Trails",
        "avoid_themes": "Tourist Traps", "helpful_counts": "LORE 0, HINT 0, SURVIVAL 0", "social_battery": "2",
        "constraints": "none", "do_not_reuse": "none", "known_interests": "    Night Markets", "wildcard_themes": "Wellness & Relax",
        "wildcard_ideas": "none", "mobility": "Anywhere in Taipei.",
        "research": "    (no sources found)", "events_today": "    (none found for today)",
        "city_guide": "- Night markets open in the evening.",
    }
    v.update(over)
    return v


def qb_ctx(**over) -> dict:
    c = {
        "city": "taipei", "seed": 1,
        "favourites": [{"id": "b_night_markets", "name": "Night Markets"}, {"id": "b_temples_shrines", "name": "Temples & Shrines"},
                       {"id": "b_street_food", "name": "Street Food"}],
        "probes": [{"id": "b_museum_days", "name": "Museum Days"}, {"id": "b_hiking_trails", "name": "Hiking Trails"}],
        "avoid_themes": [], "do_not_reuse": [], "constraints": [], "social_battery": 2,
        "existing_names": ["Night Markets", "Temples & Shrines", "Street Food", "Museum Days", "Hiking Trails"],
    }
    c.update(over)
    return c


class FakeClient:
    """Stands in for openai.OpenAI. `script` = list of str (JSON content) or Exception, consumed in order."""

    def __init__(self, script, cost: float | None = None, reasoning_tokens: int | None = None):
        self.script = list(script)
        self.cost = cost  # when set, the reply carries OpenRouter's usage.cost
        self.reasoning_tokens = reasoning_tokens  # when set, usage.completion_tokens_details.reasoning_tokens
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=item))],
            usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=500,
                                  **({} if self.cost is None else {"cost": self.cost}),
                                  **({} if self.reasoning_tokens is None else {"completion_tokens_details": SimpleNamespace(
                                      reasoning_tokens=self.reasoning_tokens)})),
        )


GOOD_ARCHETYPE = json.dumps({"title": "Night Market Nomad", "bio": "You love lanterns. You eat first, ask later."})
