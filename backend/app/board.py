"""Board generation: bubble selection -> quest_batch -> raw->Candidate -> verify -> (1 retry) -> learner -> BOARD_SHOWN.

# TODO(prompt-review): the quest_batch variables below fill a DRAFT template (prompts/quest_batch.v1.txt)
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import config
from .bubbles import because, judge
from .controls import new_suggested
from .llm import LLMService
from .llm_schemas import QuestBatch
from .models import BoardShownEvent, BubbleExtractedEvent, Candidate, FieldNote
from .selection import PromptBubbles, select_prompt_bubbles
from .state import Store, skipped_ids
from .util import bubble_id, make_quest_id, normalise_place
from .verifier import Geocoder, Pool, verify

WILDCARD_ON = ("You may set wildcard_tag on at most ONE probe quest to a brand-new interest (2-4 words) that fits "
               "{city} and is NOT in the lists above; for that quest used_bubble_ids may be empty. "
               "All other quests must set wildcard_tag to null.")
WILDCARD_OFF = "Set wildcard_tag to null on every quest."


def make_geocoder(trip_city: str) -> Geocoder:
    s = config.get_settings()
    return Geocoder(config.load_city(trip_city), s.data_path / "geo_cache.json", s.nominatim_user_agent, mock=s.geo_mock)


def _lines(bubbles) -> str:
    return "\n".join(f"    {b.id}: {b.name}" for b in bubbles) or "    (none)"


def prompt_variables(city: str, pb: PromptBubbles, trip, helpful: dict[str, int], exclude: list[str]) -> dict[str, str]:
    return {
        "city": city.title(),
        "favourites": _lines(pb.favourites),
        "probes": _lines(pb.probes),
        "avoid_themes": ", ".join(pb.avoid_themes) or "none",
        "helpful_counts": ", ".join(f"{k} {v}" for k, v in helpful.items()),
        "social_battery": str(trip.social_battery),
        "constraints": ", ".join(c.text for c in trip.session_constraints) or "none",
        "do_not_reuse": ", ".join(exclude) or "none",
        "wildcard_instruction": WILDCARD_ON.format(city=city.title()) if pb.wildcard_allowed else WILDCARD_OFF,
    }


def to_candidates(raw: QuestBatch, trip, wildcard_allowed: bool, wildcard: list, llm: LLMService | None = None) -> list[Candidate]:
    """RawQuest -> Candidate. The first wildcard_tag becomes a NEW suggested probe bubble (appended to `wildcard`), unless it
    was dropped from this trip or is a synonym of a bubble you already have (then that quest is skipped)."""
    out: list[Candidate] = []
    for q in raw.quests:
        ids, role = list(q.used_bubble_ids), q.role
        if q.wildcard_tag and wildcard_allowed:
            wid = bubble_id(q.wildcard_tag)
            if wid in trip.dropped:
                continue  # dropped from this trip: never proposed again here
            if wid in trip.bubbles:
                ids, role = [wid], "probe"  # an existing bubble: the pool check decides
            elif not wildcard:
                v = judge(trip, [q.wildcard_tag], llm).get(q.wildcard_tag)
                if v is not None and v.relation == "same":
                    continue  # a synonym of something you already have: not a new interest
                b = new_suggested(q.wildcard_tag, origin="wildcard_probe")
                if v is not None:
                    b.theme = v.theme
                    if v.relation == "related":
                        b.related_to, b.because = list(v.related_to), because(trip, v)
                wildcard.append(b)
                ids, role = [wid], "probe"
            elif wildcard[0].id == wid:
                ids, role = [wid], "probe"
        out.append(Candidate(
            quest_id=make_quest_id(q.title, q.place_query), title=q.title, place_query=q.place_query,
            neighborhood=q.neighborhood, bubble_ids=ids, llm_role=role, summary=q.why_this_fits,
            main_mission=q.main_mission, subquests=list(q.subquests), indoor=q.indoor, social_level=q.social_level,
            cost_tier=q.cost_tier, badge_motto=q.badge_motto,
            field_notes=[FieldNote(type=n.type, title=n.title, text=n.text) for n in q.field_notes],
        ))
    return out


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

    events: list  # [BubbleExtractedEvent (wildcard) ?, BoardShownEvent]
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
        replaced = [normalise_place(c.candidate.place_query) for c in st.visible_board()]  # one-round exclusion (#39)
        rng = np.random.default_rng([seed, counter])
        hist = build_history(store, rng)
        hist.bubbles = trip.bubbles
        hist.trip = trip
        created = store._clock()
    t0 = time.perf_counter()  # ---- 2. slow part, no lock
    pb = select_prompt_bubbles(trip, counter)
    geocoder = geocoder or make_geocoder(trip.city)
    exclude = list(dict.fromkeys(list(trip.seen_places) + replaced))
    wildcard: list = []
    survivors: list[Candidate] = []
    audit: list[dict] = []
    cost = 0.0
    pool = Pool({b.id for b in pb.favourites}, {b.id for b in pb.probes})
    asked: list[str] = list(exclude)
    for attempt in range(1 + config.MAX_BOARD_RETRIES):
        variables = prompt_variables(trip.city, pb, trip, helpful, asked)
        ctx = {
            "city": trip.city, "seed": seed * 1000 + counter * 10 + attempt,
            "favourites": [{"id": b.id, "name": b.name} for b in pb.favourites],
            "probes": [{"id": b.id, "name": b.name} for b in pb.probes],
            "avoid_themes": pb.avoid_themes, "do_not_reuse": asked,
            "constraints": [c.model_dump() for c in trip.session_constraints],
            "social_battery": trip.social_battery, "wildcard_allowed": pb.wildcard_allowed,
            "existing_names": [b.name for b in trip.bubbles.values()], "dropped_slugs": list(trip.dropped),
        }
        res = llm.call("quest_batch", variables, ctx)
        cost += res.cost_usd
        cands = [c for c in to_candidates(res.output, trip, pb.wildcard_allowed, wildcard, llm)  # type: ignore[arg-type]
                 if c.place_query]
        if wildcard:
            pool.probe_ids.add(wildcard[0].id)
        have = {normalise_place(c.place_query) for c in survivors}
        vr = verify([c for c in cands if normalise_place(c.place_query) not in have], pool, trip, geocoder, set(exclude))
        survivors += vr.survivors
        audit += vr.audit
        if len(survivors) >= config.BOARD_SIZE:
            break
        asked = list(dict.fromkeys(asked + [normalise_place(c.place_query) for c in cands]))

    hist.favourite_ids, hist.probe_ids = set(pool.favourite_ids), set(pool.probe_ids)
    if wildcard:
        hist.bubbles = {**trip.bubbles, wildcard[0].id: wildcard[0]}
    scores = learner.score(survivors, hist)
    cards = learner.select(survivors, scores, hist)
    events: list = []
    if wildcard and any(wildcard[0].id in c.candidate.bubble_ids for c in cards):
        events.append(BubbleExtractedEvent(source="wildcard", bubble=wildcard[0]))
    note = f"Only {len(cards)} valid quests found. Press Refresh to try again." if len(cards) < config.BOARD_SIZE else ""
    events.append(BoardShownEvent(
        learner=learner.name, cards=cards, candidates=survivors, scores=scores,
        sent_bubble_ids=[b.id for b in pb.favourites + pb.probes], audit=audit, cost_usd=round(cost, 8),
        latency_s=round(time.perf_counter() - t0, 4), prompt_version="quest_batch.v1", note=note,
    ))
    record = {
        "city": trip.city, "board_id": counter + 1, "created": created, "seed": seed, "learner": learner.name,
        "social_battery": trip.social_battery, "anchor": trip.anchor.model_dump() if trip.anchor else None,
        "constraints": [c.model_dump() for c in trip.session_constraints],
        "sent_bubbles": {b.id: b.name for b in pb.favourites + pb.probes},
        "candidates": [c.model_dump() for c in survivors],
    }
    return Prepared(events, fingerprint, learner.name, record)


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
