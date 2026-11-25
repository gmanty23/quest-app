"""S6 routes: Developer Mode (read-only telemetry of the AI's internal state) and reset to the seed state."""
from __future__ import annotations

import math

from fastapi import APIRouter
from pydantic import BaseModel

from . import config
from .explain import Names, build_pipeline, event_kind, event_label, learner_summary, plain_reason
from .llm import CALLS, budget_status, prompt_path, usage_summary
from .routes_core import StateView, build_state_view
from .state import get_store, skipped_ids

router = APIRouter(prefix="/dev")


class BubbleRow(BaseModel):
    id: str
    name: str
    status: str
    origin: str
    theta: float
    sigma_theta: float  # σ(θ)
    v: float
    inv_sqrt_v: float  # uncertainty 1/√v
    theme: str = "other"
    related_to: list[str] = []
    aliases: list[str] = []
    d: int
    sent: bool  # was in the last quest_batch prompt


class EventRow(BaseModel):
    id: str
    t: str
    type: str
    caused_by: str | None
    undone: bool
    summary: str  # technical
    label: str = ""  # the same event as a readable sentence
    kind: str = "other"  # feedback | constraint | interest | board | mission | setting | trip | note | undo (for the icon)
    deltas: list[dict] = []  # LEARNER_UPDATE only: the learner's per-bubble changes


class DropStage(BaseModel):
    stage: str
    label: str
    count: int


class Pipeline(BaseModel):
    """The last board as a funnel: interests sent → quests written → passed the checks → shown."""

    interests_sent: int
    written: int
    kept: int
    shown: int
    dropped: list[DropStage]
    retry: str = ""  # plain sentence when the board needed the targeted retry with feedback


class PromptRow(BaseModel):
    call: str
    version: str
    status: str  # draft | reviewed


class Telemetry(BaseModel):
    learner: str
    learners: list[str]
    adaptability: str
    llm_mock: bool
    geo_mock: bool
    model: str
    bubbles: list[BubbleRow]
    last_board: dict
    audit: list[dict]
    events: list[EventRow]
    n_events: int
    llm_spend: dict
    budget_usd: float = 0.0  # LLM_BUDGET_USD
    spent_usd: float = 0.0  # all-time spend in the usage log (Reset does not clear it)
    remaining_usd: float = 0.0
    prompts: list[PromptRow]
    pregen_ready: bool
    learner_summary: str = ""
    pipeline: Pipeline | None = None
    trip_name: str = ""
    feedback_count: int = 0


def sigma(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def summarize(e) -> str:
    t = e.type
    if t == "FEEDBACK":
        extra = f" ({e.reason})" if e.reason else ""
        return f"{e.kind} {e.quest_id}{extra} y={e.y}"
    if t == "LEARNER_UPDATE":
        return f"{e.learner}: " + ", ".join(f"{d.bubble_id} Δθ={d.dtheta:+.3f}" for d in e.deltas) if e.deltas else e.learner
    if t == "CONSTRAINT_ADDED":
        return f"+ {e.constraint.text} [{e.constraint.kind}]"
    if t == "CONSTRAINT_REMOVED":
        return f"- {e.text}"
    if t == "BUBBLE_EXTRACTED":
        return f"{e.source}: " + (e.bubble.name if e.bubble else f"re-typed {e.merge_id}")
    if t == "BUBBLE_STATUS_CHANGE":
        return f"{e.action} {e.bubble_id}"
    if t == "SETTING_CHANGE":
        return f"{e.setting} = {e.value if e.setting != 'anchor' or not e.value else e.value.get('label')}"
    if t == "BOARD_SHOWN":
        return f"{len(e.cards)} cards by {e.learner} ({len(e.candidates)} verified, {e.latency_s}s)"
    if t in ("MISSION_ACCEPTED", "MISSION_ABANDONED"):
        return e.quest_id
    if t == "MISSION_COMPLETED":
        return f"{e.quest_id} stars={e.stamp.stars}"
    if t == "STAMP_PIN_CHANGE":
        return f"{e.quest_id} pinned={e.pinned}"
    if t == "QUEST_DETAILS_WRITTEN":
        return f"{e.quest_id}: {len(e.details.field_notes)} notes by {e.model} (${e.cost_usd})"
    if t == "FIELD_NOTE_ANSWERED":
        return f"{e.quest_id}: {e.question[:60]}"
    if t == "HELPFUL_CLICK":
        return e.category
    if t == "ARCHETYPE_UPDATED":
        return e.archetype.title
    if t in ("TRIP_CREATED",):
        return f"{e.trip.name} ({e.trip.city})"
    if t == "TRIP_SWITCHED":
        return e.trip_id
    if t == "UNDO":
        return f"undid {e.target_id}"
    return ""


def _pipeline(audit: list[dict], meta: dict, shown: int) -> Pipeline:
    p = build_pipeline(audit, list(meta.get("sent_bubble_ids", [])), shown, meta.get("retry"))
    return Pipeline(interests_sent=p.interests_sent, written=p.written, kept=p.kept, shown=p.shown,
                    dropped=[DropStage(**d) for d in p.dropped], retry=p.retry)


@router.get("/telemetry", response_model=Telemetry)
def get_telemetry(limit: int = 60) -> Telemetry:
    from learners import LEARNERS

    s = config.get_settings()
    store = get_store()
    with store.lock:
        st = store.state
        trip = st.trip
        meta = st.board_meta or {}
        sent = set(meta.get("sent_bubble_ids", []))
        skipped = skipped_ids(store.events)
        names = Names(st, store.events)
        audit = [{**a, "reason_plain": plain_reason(a.get("reason"), a.get("status", "dropped"))} for a in meta.get("audit", [])]
        rows = [
            BubbleRow(id=b.id, name=b.name, status=b.status, origin=b.origin,
                      theta=round(b.theta, 4), sigma_theta=round(sigma(b.theta), 4), v=round(b.v, 4),
                      inv_sqrt_v=round(1 / math.sqrt(b.v), 4) if b.v > 0 else float("inf"), d=b.d, sent=b.id in sent,
                      theme=b.theme, related_to=list(b.related_to), aliases=list(b.aliases))
            for b in sorted(trip.bubbles.values(), key=lambda b: (-b.theta, b.name))
        ]
        events = [
            EventRow(id=e.id, t=e.t, type=e.type, caused_by=e.caused_by, undone=e.id in skipped, summary=summarize(e),
                     label=event_label(e, names), kind=event_kind(e), deltas=[d.model_dump() for d in e.deltas] if e.type == "LEARNER_UPDATE" else [])
            for e in store.events[-limit:][::-1]
        ]
        prompts = [
            PromptRow(call=c, version=spec.version,
                      status="draft" if "STATUS: DRAFT" in prompt_path(c, spec.version).read_text(encoding="utf-8").splitlines()[0] else "reviewed")
            for c, spec in CALLS.items()
        ]
        return Telemetry(
            learner=trip.learner, learners=sorted(LEARNERS), adaptability=trip.adaptability, llm_mock=s.llm_mock,
            geo_mock=s.geo_mock, model="mock" if s.llm_mock else (f"cards {s.llm_card_model or s.llm_model} · missions "
                                                f"{s.llm_mission_model or s.llm_model} · other {s.llm_model}"), bubbles=rows,
            last_board={k: v for k, v in meta.items() if k != "audit"}, audit=audit,
            events=events, n_events=len(store.events), llm_spend=usage_summary(s.usage_path),
            **budget_status(s),
            prompts=prompts, pregen_ready=store.pregen is not None,
            learner_summary=learner_summary(LEARNERS[trip.learner]) if trip.learner in LEARNERS else "",
            pipeline=_pipeline(audit, meta, len(st.board)) if meta else None,
            trip_name=trip.name or trip.city.title(), feedback_count=st.feedback_count,
        )


@router.post("/reset", response_model=StateView)
def post_reset() -> StateView:
    """Archive events.jsonl and go back to the seed state (Developer Mode)."""
    get_store().reset()
    return build_state_view()
