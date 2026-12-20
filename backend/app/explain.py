"""Plain-language explanations for Developer Mode and the "Why?" sheets (pure functions, no I/O).

Everything here only RE-WORDS facts the app already stores (events, audit rows, bubbles); nothing is decided here.
The technical strings stay available next to the readable ones.
"""
from __future__ import annotations

import inspect
import re
import sys
from dataclasses import dataclass, field

from . import config

BATTERY_NAMES = {1: "Observer", 2: "Explorer", 3: "Connector"}
HARD_KINDS = {"raining", "tired", "too_far", "budget_only"}
DECLINE_WORDS = {"not_interested": "not interested", "too_far": "too far", "too_expensive": "too expensive",
                 "raining": "it's raining", "tired": "too tired", "battery": "too social for today"}
STAGE_LABELS = {
    "business": "broke the interest rules",
    "hard_filter": "broke a hard rule (battery, rain or budget)",
    "geocode": "place not found on the map, or only a whole area",
    "distance": "too far for today",
}
STAGE_ORDER = ["business", "hard_filter", "geocode", "distance"]


# ---- why was a candidate dropped? --------------------------------------------------------------------------------
def plain_reason(reason: str | None, status: str = "dropped") -> str:
    if status == "kept" or not reason:
        return "Passed every check"
    m = re.match(r"social level (\d) > battery (\d)", reason)
    if m:
        need, have = int(m.group(1)), int(m.group(2))
        return f"Too social for your battery (needs level {need} {BATTERY_NAMES.get(need, '')}, you chose {have} {BATTERY_NAMES.get(have, '')})".replace(" )", ")")
    if reason.startswith("raining"):
        return "Outdoor quest while it's raining"
    m = re.match(r"budget only: cost tier (\w+)", reason)
    if m:
        return f"Too expensive for a budget-only day (cost tier: {m.group(1)})"
    if reason == "place already seen":
        return "You've already seen this place"
    if reason == "duplicate place in batch":
        return "Same place as another quest in this batch"
    if reason.startswith("too broad"):
        return "It named a whole area, not a place you can go to"
    if reason == "no interest matches this quest":
        return "It wasn't about any of your interests"
    if reason == "place not found":
        return "The place wasn't found on the map"
    if reason == "map lookup failed or timed out":
        return "The map service didn't answer in time, so the place couldn't be checked"
    m = re.match(r"([\d.]+) km > ([\d.]+) km(?: \((.*)\))?", reason)
    if m:
        if m.group(3) and "range" in m.group(3):  # "How far will you go?"
            return f"{m.group(1)} km away: outside {m.group(3)} (limit {m.group(2)} km)"
        return f"{m.group(1)} km away: too far for today (limit {m.group(2)} km)"
    if any(k in reason for k in ("bubble ids", "prompt pool", "probe must", "exploit must")):
        return "The AI didn't follow the rules for which interests a quest may use"
    return reason[:1].upper() + reason[1:]


# ---- the last board as a pipeline ----------------------------------------------------------------------------------
@dataclass
class Pipeline:
    interests_sent: int
    written: int  # candidates the AI wrote that reached verification
    kept: int  # passed every check
    shown: int  # cards on the board
    dropped: list[dict] = field(default_factory=list)  # [{stage, label, count}] in pipeline order, only non-zero
    retry: str = ""  # plain sentence when the targeted retry ran ("" otherwise)


def retry_sentence(retry: dict | None) -> str:
    """'Too few quests passed the checks, so the AI was asked again for 1 safe bet and 2 tests (it wrote 3).'"""
    if not retry:
        return ""
    words = {"exploit": ("safe bet", "safe bets"), "probe": ("test", "tests"), "wildcard": ("new idea", "new ideas")}
    parts = [f"{n} {words.get(r, (r, r + 's'))[0 if n == 1 else 1]}" for r, n in retry.get("missing", {}).items()]
    asked = " and ".join(parts) or "more quests"
    tail = f" (it wrote {retry['returned']})" if "returned" in retry else ""
    if retry.get("ok") is False:
        tail = " (the AI could not answer)"
    return f"Too few quests passed the checks, so the AI was asked again for {asked}, told why the others were removed{tail}."


def build_pipeline(audit: list[dict], sent_bubble_ids: list[str], shown: int, retry: dict | None = None) -> Pipeline:
    counts = {s: 0 for s in STAGE_ORDER}
    kept = 0
    for r in audit:
        if r.get("status") == "kept":
            kept += 1
        elif r.get("stage") in counts:
            counts[r["stage"]] += 1
    return Pipeline(
        interests_sent=len(sent_bubble_ids), written=len(audit), kept=kept, shown=shown,
        dropped=[{"stage": s, "label": STAGE_LABELS[s], "count": counts[s]} for s in STAGE_ORDER if counts[s]],
        retry=retry_sentence(retry),
    )


# ---- readable event labels -----------------------------------------------------------------------------------------
class Names:
    """Looks up readable names for quests, bubbles and trips, including ones that were dropped or undone."""

    def __init__(self, state, events: list):
        self.titles = {q: c.title for q, c in state.candidates.items()}
        self.bubbles: dict[str, str] = {}
        for t in state.trips.values():
            self.bubbles.update({b.id: b.name for b in t.bubbles.values()})
        for e in events:
            if e.type == "BUBBLE_EXTRACTED" and e.bubble:
                self.bubbles.setdefault(e.bubble.id, e.bubble.name)
            elif e.type == "BUBBLE_STATUS_CHANGE" and e.snapshot:
                self.bubbles.setdefault(e.snapshot.id, e.snapshot.name)
        self.trips = {tid: t.name or config.city_label(t.city) for tid, t in state.trips.items()}
        self.by_id = {e.id: e for e in events}
        self.board_no: dict[str, int] = {}
        n = 0
        for e in events:
            if e.type == "BOARD_SHOWN":
                n += 1
                self.board_no[e.id] = n

    def quest(self, qid: str) -> str:
        return f"“{self.titles.get(qid, qid)}”"

    def bubble(self, bid: str) -> str:
        return f"“{self.bubbles.get(bid, bid.removeprefix('b_').replace('_', ' '))}”"


def event_kind(e) -> str:
    return {
        "FEEDBACK": "feedback", "LEARNER_UPDATE": "feedback", "CONSTRAINT_ADDED": "constraint", "CONSTRAINT_REMOVED": "constraint",
        "BUBBLE_EXTRACTED": "interest", "BUBBLE_STATUS_CHANGE": "interest", "SETTING_CHANGE": "setting", "BOARD_SHOWN": "board",
        "MISSION_ACCEPTED": "mission", "MISSION_ABANDONED": "mission", "MISSION_COMPLETED": "mission", "STAMP_PIN_CHANGE": "mission", "STAMP_ART_ADDED": "mission",
        "HELPFUL_CLICK": "note", "FIELD_NOTE_ANSWERED": "note", "QUEST_DETAILS_WRITTEN": "note", "ARCHETYPE_UPDATED": "interest", "TRIP_CREATED": "trip",
        "TRIP_SWITCHED": "trip", "UNDO": "undo",
    }.get(e.type, "other")


def event_label(e, n: Names) -> str:  # noqa: C901 (one flat dispatch is the clearest form)
    t = e.type
    if t == "FEEDBACK":
        q = n.quest(e.quest_id)
        why = DECLINE_WORDS.get(e.reason or "", e.custom_text or "")
        why = f": {why}" if why else ""
        return {
            "accept": f"You accepted {q}", "decline": f"You declined {q}{why}", "abandon": f"You abandoned {q}{why}",
            "rate": f"You rated {q} {e.stars} star{'s' if e.stars != 1 else ''}", "save": f"You saved {q} to your preferences",
        }.get(e.kind, f"{e.kind} {q}")
    if t == "LEARNER_UPDATE":
        if not e.deltas:
            return f"{e.learner} made no changes"
        parts = [f"{n.bubble(d.bubble_id)} liking {d.dtheta:+.2f}" + (f", confidence +{d.dv:.2f}" if d.dv else "") for d in e.deltas]
        return f"{e.learner} adjusted: " + "; ".join(parts)
    if t == "CONSTRAINT_ADDED":
        how = "hard filter" if e.constraint.kind in HARD_KINDS else "hint for the guide"
        return f"Constraint added: “{e.constraint.text}” ({how})"
    if t == "CONSTRAINT_REMOVED":
        return f"Constraint removed: “{e.text}”"
    if t == "BUBBLE_EXTRACTED":
        if e.alias_of:
            return f"“{e.alias}” is the same as {n.bubble(e.alias_of)}: kept the original"
        if e.merge_id:
            extra = f" (also called “{e.alias}”)" if e.alias else ""
            return f"You mentioned {n.bubble(e.merge_id)} again: kept it{extra}"
        b = e.bubble
        if e.source == "trip_dna":
            return f"You added “{b.name}”" + (" to avoid" if b.status == "avoided" else "")
        if e.source == "wildcard" and e.caused_by:  # created by your answer on a "something new" card
            return f"New interest “{b.name}” from the “something new” card you accepted"
        if e.source == "wildcard_decline":
            return f"New interest “{b.name}” recorded from the “something new” card you declined (kept, not tested again for now)"
        origin = {"wildcard": "as something new to test", "passport_note": "from your note", "field_notes": "from your question"}.get(e.source, "")
        because = f" ({b.because})" if b.because else ""
        return f"The guide suggested “{b.name}”{because}" + (f" {origin}" if origin else "")
    if t == "BUBBLE_STATUS_CHANGE":
        name = n.bubble(e.bubble_id)
        return {"keep": f"You kept {name}", "restore": f"You restored {name}", "drop": f"You dropped {name} from this trip", "avoid": f"You said to avoid {name}",
                "mute": f"(old log) muted {name}", "unmute": f"(old log) unmuted {name}"}[e.action]
    if t == "SETTING_CHANGE":
        v = e.value
        if e.setting == "battery":
            return f"Social battery: {BATTERY_NAMES.get(v, v)}"
        if e.setting == "anchor":
            return f"You are near {v['label']}" if v else "Location cleared"
        if e.setting == "mobility":
            from .mobility import LABELS, legacy_level
            return f"How far you'll go: {LABELS.get(legacy_level(v), v)}"
        if e.setting == "display_name":
            return f"Name changed to {v}"
        if e.setting == "ai_stamps":
            return "AI stamp pictures turned on" if v else "AI stamp pictures turned off"
        return f"{e.setting.replace('_', ' ').capitalize()}: {v}"
    if t == "BOARD_SHOWN":
        return f"Board #{n.board_no.get(e.id, '?')}: {e.learner} picked {len(e.cards)} of {len(e.candidates)} verified quests"
    if t == "MISSION_ACCEPTED":
        return f"Mission started: {n.quest(e.quest_id)}"
    if t == "MISSION_ABANDONED":
        return f"Mission abandoned: {n.quest(e.quest_id)}"
    if t == "MISSION_COMPLETED":
        return f"Mission completed: {n.quest(e.quest_id)}" + (f" ({e.stamp.stars}★)" if e.stamp.stars else "")
    if t == "STAMP_PIN_CHANGE":
        return f"Stamp {'pinned to' if e.pinned else 'unpinned from'} your showcase: {n.quest(e.quest_id)}"
    if t == "STAMP_ART_ADDED":
        return f"Stamp picture drawn ({'Seal + AI, retired' if e.mode == 'hybrid' else 'full AI'}) for {n.quest(e.quest_id)}"
    if t == "HELPFUL_CLICK":
        return f"You found a {e.category.lower()} note helpful"
    if t == "FIELD_NOTE_ANSWERED":
        q = e.question if len(e.question) <= 60 else e.question[:57] + "…"
        return f"You asked the guide: “{q}”"
    if t == "QUEST_DETAILS_WRITTEN":
        k = len(e.details.field_notes)
        return f"The guide wrote the full mission for {n.quest(e.quest_id)} ({len(e.details.subquests)} steps, {k} field note{'s' if k != 1 else ''})"
    if t == "ARCHETYPE_UPDATED":
        return f"Archetype updated: “{e.archetype.title}”"
    if t == "TRIP_CREATED":
        return f"New trip: {e.trip.name or config.city_label(e.trip.city)} ({config.city_label(e.trip.city)})" + (f", loaded {len(e.trip.bubbles)} interests" if e.trip.bubbles else ", blank")
    if t == "TRIP_SWITCHED":
        return f"Switched to trip {n.trips.get(e.trip_id, e.trip_id)}"
    if t == "UNDO":
        target = n.by_id.get(e.target_id)
        return "Undid: " + (event_label(target, n) if target is not None else e.target_id)
    return t.replace("_", " ").capitalize()


# ---- what does a learner say about itself? ----------------------------------------------------------------------------
def learner_summary(cls) -> str:
    """First paragraph of the learner's class docstring (falling back to its module's), so plug-ins explain themselves."""
    doc = inspect.getdoc(cls) or inspect.getdoc(sys.modules.get(getattr(cls, "__module__", ""), None) or cls) or ""
    first = re.split(r"\n\s*\n", doc.strip())[0] if doc.strip() else ""
    first = " ".join(first.split())
    return first or "No description yet: add a docstring to the learner class and it will show up here."
