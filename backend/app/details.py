"""Two-stage missions, stage 2: the full mission of ONE quest, written by `quest_details` when
the traveller opens the card ("Story & mission") or accepts it.

The result is stored as a QUEST_DETAILS_WRITTEN event, so it is written once per quest: replay applies the event and
never calls the AI again, and a second open just reads it. A per-quest lock makes a double tap (or "open" racing the
background call after "accept") cost one call, not two. The LLM call runs without the store lock.

"""
from __future__ import annotations

import re
import threading

from . import config
from .llm import CALLS, LLMConfigError, LLMService
from . import research
from .models import FieldNote, MissionDetails, PlacePhoto, QuestDetailsWrittenEvent, SourceRef, StepPhrase
from .util import normalise_place
from .state import Store
from .verifier import name_matches

_LOCKS: dict[str, threading.Lock] = {}
_GUARD = threading.Lock()


class DetailsUnavailable(RuntimeError):
    """The AI could not write the mission right now (both models failed); nothing was stored."""


def _lock_for(quest_id: str) -> threading.Lock:
    with _GUARD:
        return _LOCKS.setdefault(quest_id, threading.Lock())


def landmark_photo(city_cfg: dict, names: list[str | None]) -> dict | None:
    """The photo of the city landmark this place IS (exact name or alias, so a museum next to a shrine never gets the
    shrine's photo). Photos live in the city files."""
    wanted = {normalise_place(n) for n in names if n}
    for lm in city_cfg.get("landmarks", []):
        if lm.get("photo") and wanted & {normalise_place(x) for x in [lm["name"], *lm.get("aliases", [])]}:
            return lm["photo"]
    return None


def research_photo(srcs: list, place: str, city_cfg: dict) -> dict | None:
    """Real mode, a place that is not a landmark: the lead photo of the place's own Wikipedia article (the one
    `place_sources` found), if that article is in the city and is named after the place (a search for one temple may
    return another)."""
    r = research.make_research()
    if r is None:
        return None
    city_words = set(f"{city_cfg.get('label', '')} {city_cfg.get('local_name') or ''}".lower().split())
    for s in srcs:
        if s.kind == "wikipedia" and s.about == place and name_matches(place, s.title, city_words, by_sound=False, fold=bool(city_cfg.get("custom"))):
            try:
                return r.photo(s.title, city_cfg.get("viewbox"), city_cfg.get("label", ""))
            except Exception:  # a failed lookup just means no photo
                return None
    return None


def mission_variables(card: dict, city: str, city_cfg: dict, interests: list[str], social_battery: int = 2,
                      helpful_counts: dict[str, int] | None = None) -> tuple[dict[str, str], str]:
    """The `quest_details` prompt variables of one card, except `sources` (pure; also used by scripts/mission_ab.py so
    the A/B sends exactly what the app sends). `card` has the Candidate's fields. Returns (variables, language tag)."""
    counts = helpful_counts if helpful_counts is not None else {"LORE": 0, "HINT": 0, "SURVIVAL": 0}
    lang = config.city_language(city_cfg)
    variables = {
        "city": config.city_prompt_name(city), "title": card["title"], "place": card.get("osm_name") or card["place_query"],
        "neighborhood": card.get("neighborhood") or "–", "hook": card.get("hook") or card.get("summary") or "–",
        "indoor": "yes" if card.get("indoor") else "no", "social_level": str(card.get("social_level", 2)),
        "cost_tier": card.get("cost_tier", "budget"), "interests": ", ".join(interests),
        "social_battery": str(social_battery), "talk": "true" if card.get("talk") else "false",
        "helpful_counts": ", ".join(f"{k} {v}" for k, v in counts.items()),
        "city_guide": config.city_guide(city_cfg), "language": lang["name"], "romanisation": lang["romanisation_hint"],
        "angle": card.get("angle") or "(none given: find the real connection in the sources, or keep it general)",
    }
    return variables, lang["tag"]


def _variables(store: Store, quest_id: str) -> tuple[dict[str, str], dict, list, dict | None] | None:
    """Snapshot what the prompt needs (under the store lock), then fetch the sources and the photo (without it).
    None when the details already exist."""
    with store.lock:
        st = store.state
        c = st.candidates[quest_id]  # KeyError: unknown quest
        if c.has_details:
            return None
        names = [st.trip.bubbles[b].name if b in st.trip.bubbles else b.replace("b_", "").replace("_", " ").title()
                 for b in c.bubble_ids]
        interests = names or ([f"{c.new_tag} (a new idea to test)"] if c.new_tag else ["their interests"])
        try:
            city_cfg = config.load_city(st.trip.city)
        except FileNotFoundError:  # a city no longer curated: the defaults
            city_cfg = {}
        variables, lang_tag = mission_variables(c.model_dump(), st.trip.city, city_cfg, interests, st.trip.social_battery,
                                                st.profile.helpful_counts)
        context = {"quest": c.model_dump(), "city": st.trip.city, "interests": interests, "language": lang_tag}
        card_refs = list(c.sources)
        photo = landmark_photo(city_cfg, [c.osm_name, c.place_query])  # code picks the photo, never the AI
    # live sources (no store lock): the card's cited articles + the place itself on Wikipedia
    place = c.osm_name or c.place_query
    srcs = gather_sources(card_refs, place, variables["city"], interests)
    variables["sources"] = research.render(srcs)
    context["sources"] = [s.ref() for s in srcs]
    if photo is None:
        photo = research_photo(srcs, place, city_cfg)
    return variables, context, srcs, photo


def ensure_details(store: Store, quest_id: str, llm: LLMService | None = None) -> QuestDetailsWrittenEvent | None:
    """Write the full mission of `quest_id` if it is not written yet. Returns the new event, or None if it already existed.
    Raises KeyError (unknown quest), LLMConfigError / LLMBudgetError (no key, budget spent), DetailsUnavailable."""
    with _lock_for(quest_id):  # one call per quest, however many requests arrive
        snap = _variables(store, quest_id)
        if snap is None:
            return None
        variables, context, srcs, photo = snap
        valid = {s.id for s in srcs}
        res = (llm or LLMService()).call("quest_details", variables, context)  # no store lock held here
        if not res.ok:
            raise DetailsUnavailable("The guide couldn't write this mission right now. Please try again.")
        out = res.output
        details = MissionDetails(
            lore=_plain(out.lore), main_mission=_plain(out.main_mission),  # type: ignore[attr-defined]
            subquests=[_plain(s) for s in out.subquests if s.strip()],  # type: ignore[attr-defined]
            field_notes=[FieldNote(type=n.type, title=n.title, text=_plain(n.text),
                                   source_ids=[i.strip("[] ") for i in n.source_ids if i.strip("[] ") in valid],
                                   **_phrase(n, context["language"])) for n in out.field_notes],  # type: ignore[attr-defined]
            sources=[SourceRef(**s.ref()) for s in srcs],
            photo=PlacePhoto(**photo) if photo else None,
            photo_prompts=[p.strip() for p in getattr(out, "photo_prompts", []) or []],  # checked by the reducer
            step_phrases=clean_step_phrases(getattr(out, "step_phrases", []) or [], len(out.subquests),  # type: ignore[attr-defined]
                                            context["language"]),
        )
        with store.lock:
            if store.state.candidates[quest_id].has_details:  # written meanwhile by another path: keep that one
                return None
            return store.emit(QuestDetailsWrittenEvent(
                quest_id=quest_id, details=details, prompt_version=f"quest_details.{CALLS['quest_details'].version}",
                model=res.model, cost_usd=res.cost_usd, latency_s=round(res.latency_s, 3),
            ))


def gather_sources(card_refs, place: str, city: str, interests: list[str]) -> list:
    """The sources a mission is written from, numbered [S1]…: the articles the card cited, then the place itself.
    Empty when research is off (mock mode, RESEARCH=off) or nothing was found within the time budget."""
    r = research.make_research()
    if r is None:
        return []
    words = {w for i in interests for w in i.lower().split() if len(w) > 3}
    cited = []
    for ref in card_refs:
        if ref.kind != "wikipedia":  # a web fact or today's event: its words travelled with the card
            cited.append(research.Source("", ref.title, ref.url, ref.text, ref.kind, "card"))
            continue
        a = r.article(ref.title)
        if a:
            cited.append(research.Source("", a.title, a.url, research.pick_text(a, words), "wikipedia", "card"))
    try:
        found = research.place_sources(r, place, city, words, {s.title for s in cited})
    except Exception:  # a failed lookup just means fewer sources
        found = []
    return research.number([cited, found])


def _plain(text: str) -> str:
    """The text without source marks such as "[S1]": the app links the sources under each note instead."""
    return re.sub(r"\s*\[[SWE]\d+(?:\s*,\s*[SWE]\d+)*\]", "", text).strip()


def _phrase(n, lang: str = "zh-Hant") -> dict:
    """Language help only on SURVIVAL notes, and only when all three parts are there (code decides, not the prompt).
    The model's neutral fields are stored under the historical names, with the city's language tag."""
    parts = [(getattr(n, k) or "").strip() for k in ("phrase_local", "phrase_romanised", "phrase_en")]
    if n.type != "SURVIVAL" or not all(parts):
        return {}
    return {**dict(zip(("phrase_zh", "phrase_pinyin", "phrase_en"), parts)), "phrase_lang": lang}


def clean_step_phrases(raw: list, n_steps: int, lang: str) -> list[StepPhrase]:
    """Phrase cards for the steps where the traveller speaks, checked in code: the step must exist and the
    phrase, its romanisation and its meaning must all be there; at most 2 per step; the reply is kept only when whole."""
    out: list[StepPhrase] = []
    per_step: dict[int, int] = {}
    for r in raw:
        def get(k: str):
            return r.get(k) if isinstance(r, dict) else getattr(r, k, None)

        step = get("step")  # 0 is a real step: never coerce it with `or`
        ask = [str(get(k) or "").strip() for k in ("local", "romanised", "en")]
        if isinstance(step, bool) or not isinstance(step, int) or not 0 <= step < n_steps or not all(ask) \
                or per_step.get(step, 0) >= 2:
            continue
        hear = [str(get(k) or "").strip() for k in ("hear_local", "hear_romanised", "hear_en")]
        whole = all(hear)
        out.append(StepPhrase(step=step, local=ask[0], romanised=ask[1], en=ask[2], lang=lang,
                              hear_local=hear[0] if whole else None, hear_romanised=hear[1] if whole else None,
                              hear_en=hear[2] if whole else None))
        per_step[step] = per_step.get(step, 0) + 1
    return out


def details_in_background(store: Store, quest_id: str) -> bool:
    """After an accept: write the mission so it is ready when the traveller opens it. Never raises."""
    try:
        return ensure_details(store, quest_id) is not None
    except (LLMConfigError, DetailsUnavailable, KeyError):  # includes LLMBudgetError: skip silently
        return False
    except Exception:  # a background task must never take the app down
        return False
