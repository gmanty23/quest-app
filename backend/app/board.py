"""Board generation: bubble selection -> quest_batch -> raw->Candidate -> verify -> (1 targeted retry with feedback)
-> learner -> BOARD_SHOWN.

# TODO(prompt-review): the variables below fill DRAFT templates (prompts/quest_batch.v9.txt, prompts/quest_retry.v9.txt)
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import config
from . import mobility
from . import wildcard as wc
from .llm import CALLS, LLMService
from .llm_schemas import QuestBatch
from . import research
from .models import BoardShownEvent, Candidate, PlacePhoto, SourceRef
from .selection import PromptBubbles, select_prompt_bubbles
from .state import Store, skipped_ids
from .tagging import fill_bubbles
from .util import make_quest_id, normalise_place
from .verifier import Geocoder, Pool, cap_talk, verify

def make_geocoder(trip_city: str) -> Geocoder:
    s = config.get_settings()
    return Geocoder(config.load_city(trip_city), s.data_path / "geo_cache.json", s.nominatim_user_agent, mock=s.geo_mock,
                    provider=s.geocoder, photon_url=s.photon_url, parallel=s.geo_parallel,
                    fallback_budget_s=s.geo_fallback_budget_s)


def _lines(bubbles) -> str:
    return "\n".join(f"    {b.id}: {b.name}" for b in bubbles) or "    (none)"


def prompt_variables(city: str, pb: PromptBubbles, trip, helpful: dict[str, int], exclude: list[str],
                     themes: list[str] | None = None, ideas: list[str] | None = None, research_text: str = "",
                     events_text: str = "", city_guide: str = "") -> dict[str, str]:
    known = wc.known_names(trip)
    return {
        "city": city.title(),
        "favourites": _lines(pb.favourites),
        "probes": _lines(pb.probes),
        "avoid_themes": ", ".join(pb.avoid_themes) or "none",
        "helpful_counts": ", ".join(f"{k} {v}" for k, v in helpful.items()),
        "social_battery": str(trip.social_battery),
        "constraints": ", ".join(c.text for c in trip.session_constraints) or "none",
        "do_not_reuse": ", ".join(exclude) or "none",
        "mobility": mobility.sentence(trip, city.title()),  # "How far will you go?" (DECISIONS #82)
        "research": research_text or research.render([]),  # live sources for the interests (DECISIONS #85)
        "events_today": events_text or research.render_events([]),  # today's events, dates checked in code (#87)
        "known_interests": "\n".join(f"    {n}" for n in known) or "    (none)",
        "wildcard_themes": wc.theme_labels(themes or []) or "any",
        "wildcard_ideas": "; ".join(ideas or []) or "none",
        "city_guide": city_guide or "(no local notes for this city)",  # stable local knowledge (DECISIONS #100)
    }


def shortfall(survivors: list[Candidate]) -> dict[str, int]:
    """How many verified quests each board role still lacks ({} = the board can be filled)."""
    have = {r: sum(1 for c in survivors if c.llm_role == r) for r in ("exploit", "probe", "wildcard")}
    need = {"exploit": config.BOARD_EXPLOIT, "probe": config.BOARD_PROBE, "wildcard": config.BOARD_WILDCARD}
    return {r: need[r] - have[r] for r in need if have[r] < need[r]}


# How to avoid each kind of drop next time (shown to the model in the retry; plain, specific, short).
FIX_HINTS = {
    "place not found": "Use the exact, well-known name of a real place in the city, the way a map search writes it.",
    "map lookup failed or timed out": "The map service could not check these names in time (not your mistake); keep using "
                                      "exact names of real places.",
    "too broad": "Name one specific venue (a building, temple, museum, park, market or street), not a district, city or area.",
    "place already seen": "Choose places that are not in the do-not-reuse list.",
    "duplicate place in batch": "Every quest needs its own place.",
    "no interest matches this quest": "List the interest ids each quest is about in used_bubble_ids: exploit 1-3 favourite ids, "
                                     "probe exactly 1 probe id (+ up to 2 favourites). Never leave it empty.",
    "bubble id not in the prompt pool": "Use only the bubble ids listed under favourites and probes, spelled exactly.",
    "probe must use exactly 1 probe bubble": "A probe quest uses exactly ONE id from the probes list (plus favourites if they fit).",
    "exploit must use favourites only": "An exploit quest uses only ids from the favourites list.",
    "social level": "Keep social_level at or below the social battery.",
    "raining": "It is raining: write indoor quests only (indoor = true).",
    "budget only": "Budget only: cost_tier must be free or budget.",
    "km >": "The traveller is tired or far away: pick places close to the neighbourhood they are in.",
    "new_tag": "A wildcard's new_tag must be an interest the traveller does not have yet (not in the not_these list, no synonyms).",
    "wildcard must not use existing bubbles": "A wildcard quest has used_bubble_ids = [] and a new_tag.",
}


def _hint_for(reason: str) -> str | None:
    return next((h for k, h in FIX_HINTS.items() if reason.startswith(k) or k in reason), None)


def retry_variables(audit: list[dict], missing: dict[str, int]) -> dict[str, str]:
    """Extra variables of quest_retry.v2: the drops with their reasons, how to fix them, and what is still missing."""
    dropped = [a for a in audit if a.get("status") == "dropped"]
    lines = [f'    - "{a["title"]}" at {a["place_query"]} ({a.get("role") or "?"}): {a["reason"]}' for a in dropped]
    hints = list(dict.fromkeys(h for a in dropped if (h := _hint_for(a.get("reason") or ""))))
    how = {"exploit": " (each uses 1 or 2 favourite ids)", "probe": " (each uses exactly 1 probe id)",
           "wildcard": " (used_bubble_ids = [], new_tag = a NEW interest)"}
    wanted = [f"- {n} quest{'s' if n != 1 else ''} with role \"{r}\"" + how[r] for r, n in missing.items()]
    return {
        "dropped": "\n".join(lines) or "    (none were removed; we just need more)",
        "fix_hints": "\n".join(f"- {h}" for h in hints) or "- Follow the rules below.",
        "wanted": "\n".join(wanted),
    }


# "Probe: …" / "Wildcard – …" always; the bare word only before a capitalised word ("Probe Rituals at …"), so a title that
# uses the verb ("Probe the tunnels under Beitou") keeps it (titles are sentence case)
ROLE_PREFIX = re.compile(r"^\s*(?:(?i:probe|exploit|wildcard)(?i:\s+quest)?\s*[:\-–]\s*|(?i:probe|exploit|wildcard)\s+(?=[A-Z]))")


def clean_title(title: str) -> str:
    """The model sometimes leaks the card's role into its title ("Probe Rituals at…", "Wildcard: Snap street art…", live run
    23 Nov 2026): the traveller never sees roles. Strip it and keep the first letter upper case."""
    t = ROLE_PREFIX.sub("", title or "", count=1).strip()
    return (t[:1].upper() + t[1:]) if t else (title or "").strip()


def to_candidates(raw: QuestBatch, pool: Pool | None = None, bubbles: dict | None = None,
                  sources: list | None = None) -> list[Candidate]:
    """RawQuest (a short card) -> Candidate. Wildcards keep no bubble ids and carry their new_tag; nothing is created here (a bubble
    is created only when the traveller answers the wildcard card, Phase 2 P3). With `pool`, every exploit / probe quest gets
    the interests its own text matches, up to 3 (`tagging.fill_bubbles`, DECISIONS #81)."""
    out: list[Candidate] = []
    for q in raw.quests:
        wild = q.role == "wildcard"
        c = Candidate(
            quest_id=make_quest_id(q.title, q.place_query), title=clean_title(q.title), place_query=q.place_query,
            neighborhood=q.neighborhood, bubble_ids=list(q.used_bubble_ids), llm_role=q.role,
            new_tag=(q.new_tag or "").strip() or None if wild else None, hook=q.hook, indoor=q.indoor,
            social_level=max(q.social_level, 2) if q.talk else q.social_level,  # talking is never level 1 (#123)
            talk=bool(q.talk), cost_tier=q.cost_tier, badge_motto=q.badge_motto, angle=q.angle.strip(),
            sources=cited(q.source_ids, sources or []),
        )  # the mission, sub-quests and field notes are written later by quest_details (Phase 2 P4)
        if pool is not None and bubbles is not None:
            ids, added = fill_bubbles(c, pool.favourite_ids, pool.probe_ids, bubbles)
            c = c.model_copy(update={"bubble_ids": ids, "inferred_bubble_ids": added})
        out.append(c)
    return out


def cited(ids: list[str], sources: list) -> list[SourceRef]:
    """Only the source ids that exist in this prompt (an invented [S9] is dropped), as references for the traveller."""
    by_id = {s.id: s for s in sources}
    return [SourceRef(**by_id[i.strip("[] ")].ref()) for i in dict.fromkeys(ids) if i.strip("[] ") in by_id]


def build_history(store: Store, rng: np.random.Generator, favourite_ids=(), probe_ids=(), sink=None):
    from learners.base import Feedback, History

    st = store.state
    skipped = skipped_ids(store.events)
    past = []
    for e in store.events:
        if e.type == "FEEDBACK" and e.id not in skipped and e.quest_id in st.candidates:
            past.append((st.candidates[e.quest_id],
                         Feedback(e.quest_id, list(e.bubble_ids), e.kind, e.y, list(e.shown_with))))
    return History(bubbles=st.trip.bubbles, trip=st.trip, past=past, rng=rng,
                   favourite_ids=set(favourite_ids), probe_ids=set(probe_ids), sink=sink)


def state_fingerprint(st, learner: str) -> str:
    """Everything a board depends on. A pre-generated board is only served if this is unchanged."""
    trip = st.trip
    data = {
        "counter": st.board_counter, "learner": learner, "city": trip.city, "battery": trip.social_battery,
        "mobility": trip.mobility,
        "anchor": trip.anchor.model_dump() if trip.anchor else None, "constraints": [c.text for c in trip.session_constraints],
        "dropped": sorted(trip.dropped), "seen": sorted(trip.seen_places),
        "visible": [c.candidate.quest_id for c in st.visible_board()], "helpful": st.profile.helpful_counts,
        "bubbles": sorted((b.id, b.status, round(b.theta, 6), round(b.v, 6), b.d) for b in trip.bubbles.values()),
    }
    return hashlib.sha1(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


class NoInterestsError(Exception):
    """The current trip has no active bubbles yet: there is nothing to write quests about (no LLM call is made)."""


NO_INTERESTS_HINT = "Add a few interests in Trip DNA first, then your guide can write quests for this trip."


@dataclass
class Prepared:
    """A fully generated board that is not in the event log yet (so it can be built in the background)."""

    events: list  # [BoardShownEvent]
    fingerprint: str
    learner: str
    pool_record: dict


def prepare_board(store: Store, learner_name: str | None = None, llm: LLMService | None = None,
                  geocoder: Geocoder | None = None) -> Prepared:
    """Generate one board WITHOUT touching the event log. Holds the store lock only to snapshot the state, so the
    slow LLM + geocoding part does not block the app. Raises LLMConfigError (no key, real mode) or KeyError."""
    from learners import make_learner

    llm = llm or LLMService()
    with store.lock:  # ---- 1. snapshot
        st = store.state
        learner = make_learner(learner_name or st.trip.learner)  # KeyError for an unknown learner
        trip = st.trip.model_copy(deep=True)
        if not any(b.status == "active" for b in trip.bubbles.values()):
            raise NoInterestsError(NO_INTERESTS_HINT)
        helpful = dict(st.profile.helpful_counts)
        counter, seed = st.board_counter, int(st.seed)
        fingerprint = state_fingerprint(st, learner.name)
        replaced = [k for c in st.visible_board()  # one-round exclusion (#39), every name of the venue (#109)
                    for k in (c.candidate.venue_keys or [normalise_place(c.candidate.place_query)])]
        rng = np.random.default_rng([seed, counter])
        hist = build_history(store, rng)
        hist.bubbles = trip.bubbles
        hist.trip = trip
        created = store._clock()
        recent_wild = [c.new_tag for c in st.candidates.values() if c.llm_role == "wildcard" and c.new_tag]
    t0 = time.perf_counter()  # ---- 2. slow part, no lock
    pb = select_prompt_bubbles(trip, counter)
    geocoder = geocoder or make_geocoder(trip.city)
    exclude = list(dict.fromkeys(list(trip.seen_places) + replaced))
    survivors: list[Candidate] = []
    audit: list[dict] = []
    cost = 0.0
    pool = Pool({b.id for b in pb.favourites}, {b.id for b in pb.probes}, trip=trip)
    wild_rng = np.random.default_rng([seed, counter, 7])  # its own stream: the learner's hist.rng is untouched
    themes = wc.target_themes(trip, recent_wild, counter)
    ideas = wc.wildcard_ideas(trip, trip.city, wild_rng)
    sources: list = []
    events: list = []
    r = research.make_research()
    if r is not None:  # live sources for the 5 prompt interests (+ web and today's events with RESEARCH=web)
        sources, events = research.gather_board(r, llm, geocoder.city, [(b.id, b.name) for b in pb.favourites + pb.probes],
                                                web=config.get_settings().research == "web")
    research_text = research.render(sources, {b.id: b.name for b in pb.favourites + pb.probes})
    events_text = research.render_events(events)
    asked: list[str] = list(exclude)
    retry_info: dict | None = None
    ctx_base = {
        "city": trip.city,
        "favourites": [{"id": b.id, "name": b.name} for b in pb.favourites],
        "probes": [{"id": b.id, "name": b.name} for b in pb.probes],
        "avoid_themes": pb.avoid_themes,
        "constraints": [c.model_dump() for c in trip.session_constraints],
        "social_battery": trip.social_battery,
        "existing_names": wc.known_names(trip), "dropped_slugs": list(trip.dropped), "wildcard_themes": themes,
        # the mock reads these to prefer bank places inside "How far will you go?" (the real model reads {mobility})
        "anchor": {"lat": trip.anchor.lat, "lng": trip.anchor.lng} if trip.anchor else None,
        "radius_km": mobility.radius_km(trip)[0],
    }
    for attempt in range(1 + config.MAX_BOARD_RETRIES):
        variables = prompt_variables(trip.city, pb, trip, helpful, asked, themes, ideas, research_text, events_text,
                                     config.city_guide(geocoder.city))
        ctx = {**ctx_base, "seed": seed * 1000 + counter * 10 + attempt, "do_not_reuse": asked}
        if attempt == 0:
            res = llm.call("quest_batch", variables, ctx)
        else:  # retry WITH FEEDBACK: tell the model what the checks removed and ask only for what is missing
            assert retry_info is not None
            variables.update(retry_variables(audit, retry_info["missing"]))
            ctx["want"] = dict(retry_info["missing"])
            res = llm.call("quest_retry", variables, ctx)
            retry_info.update(ok=res.ok, returned=len(res.output.quests))  # type: ignore[attr-defined]
        cost += res.cost_usd
        cands = [c for c in to_candidates(res.output, pool, trip.bubbles, sources + events) if c.place_query]  # type: ignore[arg-type]
        have = {normalise_place(c.place_query) for c in survivors}
        used = {k for c in survivors for k in c.venue_keys}  # a retry must not bring back a venue of the first pass (#109)
        vr = verify([c for c in cands if normalise_place(c.place_query) not in have], pool, trip, geocoder, set(exclude) | used,
                    prior=survivors)  # also < 20 m from a first-pass survivor = the same venue
        survivors += vr.survivors
        audit += [{**row, "attempt": attempt + 1} for row in vr.audit]
        asked = list(dict.fromkeys(asked + [normalise_place(c.place_query) for c in cands]))
        missing = shortfall(survivors)
        if not missing or attempt == config.MAX_BOARD_RETRIES:
            break
        retry_info = {"missing": missing, "dropped": sum(1 for a in audit if a["status"] == "dropped")}

    cap_talk(survivors, trip.social_battery)  # at most 0 / 1 / 2 "Speak local" quests by battery (#125)
    _landmark_photos(survivors, geocoder.city)
    hist.favourite_ids, hist.probe_ids = set(pool.favourite_ids), set(pool.probe_ids)
    learner_cands = [c for c in survivors if c.llm_role != "wildcard"]  # learners never see wildcards (contract unchanged)
    scores = learner.score(learner_cands, hist)
    cards = learner.select(learner_cands, scores, hist)
    wild = wc.pick(survivors, wild_rng)  # the skeleton adds the wildcard AFTER select, the same for every learner
    wildcard_note = "" if wild else "No wildcard passed the checks, so this board has no 'something new' card."
    if wild:
        cards = list(cards) + [wc.card(wild)]
    n_learner = len(cards) - (1 if wild else 0)
    _log_board(learner.name, len(learner_cands), scores, cards)
    note = f"Only {n_learner} valid quests found. Press Refresh to try again." if n_learner < config.BOARD_SIZE else ""
    events: list = [BoardShownEvent(
        learner=learner.name, cards=cards, candidates=survivors, scores=scores,
        sent_bubble_ids=[b.id for b in pb.favourites + pb.probes], audit=audit, cost_usd=round(cost, 8),
        latency_s=round(time.perf_counter() - t0, 4), prompt_version=f"quest_batch.{CALLS['quest_batch'].version}",
        note=note, wildcard_note=wildcard_note, retry=retry_info, learner_notes=dict(getattr(learner, "notes", None) or {}),
        research=[{**s.ref(), "about": s.about} for s in sources + events],
    )]
    record = {
        "city": trip.city, "board_id": counter + 1, "created": created, "seed": seed, "learner": learner.name,
        "social_battery": trip.social_battery, "anchor": trip.anchor.model_dump() if trip.anchor else None,
        "constraints": [c.model_dump() for c in trip.session_constraints],
        "sent_bubbles": {b.id: b.name for b in pb.favourites + pb.probes},
        "candidates": [c.model_dump() for c in survivors],  # wildcards are marked by llm_role == "wildcard"
        "wildcard_themes": themes,
    }
    return Prepared(events, fingerprint, learner.name, record)


def _landmark_photos(cands: list[Candidate], city_cfg: dict) -> None:
    """A card whose place IS a city landmark shows that landmark's photo right away (offline, chosen by code,
    DECISIONS #101/#121); other places get theirs when the full mission is written."""
    from .details import landmark_photo  # local: details imports the store

    for c in cands:
        if c.photo is None:
            ph = landmark_photo(city_cfg, [c.osm_name, c.place_query])
            if ph:
                c.photo = PlacePhoto(**ph)


def _log_board(learner: str, n_cands: int, scores: dict, cards) -> None:
    """What the learner did with this board, one line per card (fit estimate or '-' when there is none)."""
    from .logs import get_logger

    log = get_logger()
    how = f"scored {len(scores)} of {n_cands} candidates" if scores else f"gave no estimates ({n_cands} candidates, AI order)"
    log.info("board ready: learner '%s' %s", learner, how)
    for c in cards:
        est = f"{round(c.p * 100)}%" if c.p is not None else "-"
        log.info("    %-8s %5s  %s", c.role, est, c.candidate.title)


def save_candidate_pool(data_dir: Path, record: dict) -> Path:
    """Evaluation hook (SKELETON_SPEC §11): every validated candidate set is saved to
    data/candidate_pool/<city>/<n>.json so a harness can replay the same candidates to every learner."""
    d = data_dir / "candidate_pool" / record["city"]
    d.mkdir(parents=True, exist_ok=True)
    n = max([int(p.stem) for p in d.glob("*.json") if p.stem.isdigit()] + [0]) + 1
    path = d / f"{n}.json"
    path.write_text(json.dumps({"n": n, **record}, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def commit_board(store: Store, prepared: Prepared) -> BoardShownEvent | None:
    """Append a prepared board to the event log, unless the state changed since it was prepared (then None)."""
    with store.lock:
        if state_fingerprint(store.state, prepared.learner) != prepared.fingerprint:
            return None
        ev = None
        for e in prepared.events:
            ev = store.emit(e)
        save_candidate_pool(store.data_dir, prepared.pool_record)
        return ev  # type: ignore[return-value]


def build_board(store: Store, learner_name: str | None = None, llm: LLMService | None = None,
                geocoder: Geocoder | None = None) -> BoardShownEvent:
    """Generate one board now and append it to the event log."""
    for _ in range(3):  # a concurrent change between prepare and commit is rare: just prepare again
        ev = commit_board(store, prepare_board(store, learner_name, llm, geocoder))
        if ev is not None:
            return ev
    raise RuntimeError("the state kept changing while the board was being generated")
