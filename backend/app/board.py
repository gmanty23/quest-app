"""Board generation: bubble selection -> quest_batch -> raw->Candidate -> verify -> (1 retry) -> learner -> BOARD_SHOWN.

# TODO(prompt-review): the quest_batch variables below fill a DRAFT template (prompts/quest_batch.v1.txt)
"""
from __future__ import annotations

import time

import numpy as np

from . import config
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


def to_candidates(raw: QuestBatch, profile, wildcard_allowed: bool, wildcard: list) -> list[Candidate]:
    """RawQuest -> Candidate. The first wildcard_tag becomes a NEW suggested probe bubble (appended to `wildcard`)."""
    out: list[Candidate] = []
    for q in raw.quests:
        ids, role = list(q.used_bubble_ids), q.role
        if q.wildcard_tag and wildcard_allowed:
            wid = bubble_id(q.wildcard_tag)
            if wid in profile.bubbles:
                ids, role = [wid], "probe"  # an existing bubble: the pool check decides
            elif not wildcard:
                wildcard.append(new_suggested(q.wildcard_tag, origin="wildcard_probe"))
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
    return History(bubbles=st.profile.bubbles, trip=st.trip, past=past, rng=rng,
                   favourite_ids=set(favourite_ids), probe_ids=set(probe_ids), sink=sink)


def build_board(store: Store, learner_name: str | None = None, llm: LLMService | None = None,
                geocoder: Geocoder | None = None) -> BoardShownEvent:
    """Generate one board and append it to the event log. Raises LLMConfigError (no key, real mode) or KeyError."""
    from learners import make_learner

    llm = llm or LLMService()
    with store.lock:
        st = store.state
        trip, profile = st.trip, st.profile
        learner = make_learner(learner_name or trip.learner)  # KeyError for an unknown learner
        t0 = time.perf_counter()
        counter = st.board_counter
        pb = select_prompt_bubbles(profile, trip, counter)
        geocoder = geocoder or make_geocoder(trip.city)
        replaced = [normalise_place(c.candidate.place_query) for c in st.visible_board()]  # one-round exclusion (#39)
        exclude = list(dict.fromkeys(list(trip.seen_places) + replaced))
        wildcard: list = []
        survivors: list[Candidate] = []
        audit: list[dict] = []
        cost = 0.0
        needs_anchor = False
        pool = Pool({b.id for b in pb.favourites}, {b.id for b in pb.probes})
        asked: list[str] = list(exclude)
        for attempt in range(1 + config.MAX_BOARD_RETRIES):
            variables = prompt_variables(trip.city, pb, trip, profile.helpful_counts, asked)
            ctx = {
                "city": trip.city, "seed": int(st.seed) * 1000 + counter * 10 + attempt,
                "favourites": [{"id": b.id, "name": b.name} for b in pb.favourites],
                "probes": [{"id": b.id, "name": b.name} for b in pb.probes],
                "avoid_themes": pb.avoid_themes, "do_not_reuse": asked,
                "constraints": [c.model_dump() for c in trip.session_constraints],
                "social_battery": trip.social_battery, "wildcard_allowed": pb.wildcard_allowed,
                "existing_names": [b.name for b in profile.bubbles.values()],
            }
            res = llm.call("quest_batch", variables, ctx)
            cost += res.cost_usd
            cands = [c for c in to_candidates(res.output, profile, pb.wildcard_allowed, wildcard)  # type: ignore[arg-type]
                     if c.place_query]
            if wildcard:
                pool.probe_ids.add(wildcard[0].id)
            have = {normalise_place(c.place_query) for c in survivors}
            vr = verify([c for c in cands if normalise_place(c.place_query) not in have], pool, trip, geocoder, set(exclude))
            survivors += vr.survivors
            audit += vr.audit
            needs_anchor = needs_anchor or vr.needs_anchor
            if len(survivors) >= config.BOARD_SIZE:
                break
            asked = list(dict.fromkeys(asked + [normalise_place(c.place_query) for c in cands]))

        rng = np.random.default_rng([int(st.seed), counter])
        hist = build_history(store, rng, pool.favourite_ids, pool.probe_ids)
        hist.bubbles = {**profile.bubbles, **({wildcard[0].id: wildcard[0]} if wildcard else {})}
        scores = learner.score(survivors, hist)
        cards = learner.select(survivors, scores, hist)
        if wildcard and any(wildcard[0].id in c.candidate.bubble_ids for c in cards):
            store.emit(BubbleExtractedEvent(source="wildcard", bubble=wildcard[0]))
        note = ""
        if len(cards) < config.BOARD_SIZE:
            note = f"Only {len(cards)} valid quests found. Press Refresh to try again."
        ev = BoardShownEvent(
            learner=learner.name, cards=cards, candidates=survivors, scores=scores,
            sent_bubble_ids=[b.id for b in pb.favourites + pb.probes], audit=audit, cost_usd=round(cost, 8),
            latency_s=round(time.perf_counter() - t0, 4), prompt_version="quest_batch.v1", note=note,
        )
        return store.emit(ev)  # type: ignore[return-value]
