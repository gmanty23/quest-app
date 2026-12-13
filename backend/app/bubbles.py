"""The ONE way bubbles get created (DECISIONS #61, #62): Trip DNA text, Passport notes, Field Notes, the background
suggester and wildcards all go through `register_bubbles`.

For every new tag it decides SAME (a synonym of an existing bubble: keep the original, remember the alias) /
RELATED (a new suggestion linked to the bubble(s) that make it likely: "Because you like X") / DIFFERENT, and gives it
a theme. The judgement is one batched LLM call (`bubble_relate`); the deterministic `similarity.relate` is the
fallback (mock mode, LLM failure, tags the LLM skipped). Nothing is ever capped or deleted automatically.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import badges
from .controls import new_suggested, new_typed, new_user_avoided
from .llm import LLMConfigError, LLMService
from .models import Bubble, BubbleExtractedEvent, BubbleStatusChangeEvent, Trip
from .similarity import Verdict, relate
from .state import Store
from .util import bubble_id


@dataclass
class Proposal:
    name: str
    typed: bool = False  # the user typed it (active, theta 0.8) vs an AI suggestion (suggested, theta 0)
    avoid: bool = False  # the user wants to avoid it (typed only)
    origin: str = "ai_inferred"  # ai_inferred | wildcard_probe


@dataclass
class RegisterResult:
    created: list[Bubble] = field(default_factory=list)
    merged: list[tuple[str, str]] = field(default_factory=list)  # (proposed name, original bubble name)
    skipped: list[str] = field(default_factory=list)  # already there, dropped from this trip, or an AI synonym
    avoided: list[str] = field(default_factory=list)  # existing interests the user now said to avoid (#147)


AVOID_PREFIXES = ("avoid ", "avoiding ", "no more ", "no ", "not ", "skip ", "without ")


def strip_avoid(name: str) -> str:
    """'Avoid Crowded Malls' -> 'Crowded Malls'. The avoided status already says 'avoid'; the real model sometimes
    puts the word in the tag too (found in the first live run, Phase 2 P2)."""
    n = name.strip()
    low = n.lower()
    for p in AVOID_PREFIXES:
        if low.startswith(p) and len(n) > len(p) + 1:
            return n[len(p):].strip()
    return n


def clean_name(name: str, avoid: bool = False) -> str:
    if avoid:
        name = strip_avoid(name)
    return " ".join(name.split()[:4]).strip()


def _existing_rows(trip: Trip, only_avoided: bool = False) -> list[dict]:
    return [{"id": b.id, "name": b.name, "theme": b.theme, "aliases": list(b.aliases)}
            for b in trip.bubbles.values() if (b.status == "avoided") == only_avoided or not only_avoided]


def judge(trip: Trip, tags: list[str], llm: LLMService | None = None, only_avoided: bool = False) -> dict[str, Verdict]:
    """Verdict per tag (keyed by tag). One LLM call for the batch; the lexical fallback fills in anything missing."""
    if not tags:
        return {}
    existing = _existing_rows(trip, only_avoided)
    by_tag = {v.tag: v for v in relate(tags, existing)}  # the fallback, always available
    ids = {e["id"] for e in existing}
    try:
        res = (llm or LLMService()).call("bubble_relate", {
            "city": trip.city.title(),
            "themes": "\n".join(f"    {t['id']}: {t['label']}" for t in badges.THEMES),
            "existing": "\n".join(f"    {e['id']}: {e['name']} [{e['theme']}]" for e in existing) or "    (none yet)",
            "new_tags": "\n".join(f"    {t}" for t in tags),
        }, {"tags": tags, "existing": existing})  # TODO(prompt-review): DRAFT template prompts/bubble_relate.v1.txt
    except LLMConfigError:
        return by_tag
    if not res.ok:
        return by_tag
    for it in res.output.items:  # type: ignore[attr-defined]
        if it.tag not in by_tag:
            continue
        v = Verdict(tag=it.tag, theme=it.theme if it.theme in badges.THEME_IDS else by_tag[it.tag].theme)
        if it.relation == "same" and it.same_as in ids:
            v.relation, v.same_as = "same", it.same_as
        elif it.relation == "related":
            rel = [r for r in it.related_to if r in ids][:2]
            if rel:
                v.relation, v.related_to, v.reason = "related", rel, it.reason.strip()
        by_tag[it.tag] = v
    return by_tag


def because(trip: Trip, v: Verdict) -> str:
    if v.reason:
        return v.reason
    names = [trip.bubbles[i].name for i in v.related_to if i in trip.bubbles]
    return ("Because you like " + " and ".join(names)) if names else ""


def register_bubbles(store: Store, proposals: list[Proposal], source: str, llm: LLMService | None = None,
                     caused_by: str | None = None, verdicts: dict[str, Verdict] | None = None) -> RegisterResult:
    """Create / merge bubbles in the CURRENT trip. Returns what happened (for the UI toast and for tests).

    Three phases so the LLM judge never runs under the store lock (Phase 2 P2): (1) under the lock, exact / alias
    matches and dropped tags are settled; (2) without the lock, one batched `bubble_relate` call judges the rest
    against a snapshot of the trip; (3) under the lock again, the verdicts are applied, re-checking anything that
    changed in between. `caused_by` links every event to the event that caused it (so Undo removes them too).
    `verdicts` (tag -> Verdict) are judgements made earlier, outside the lock (the wildcard answer flow): those tags
    are not judged again, so this function can then be called while the caller holds the lock."""
    out = RegisterResult()
    with store.lock:  # ---- 1. exact matches (cheap, no LLM)
        trip = store.state.trip
        alias_to_id = {bubble_id(a): b.id for b in trip.bubbles.values() for a in b.aliases}
        todo: list[Proposal] = []
        seen: set[str] = set()
        for p in proposals:
            name = clean_name(p.name, p.avoid)
            if p.avoid:  # "Avoid Night Markets" while Night Markets is active: that interest becomes avoided (#147)
                hit = trip.bubbles.get(bubble_id(name)) or trip.bubbles.get(alias_to_id.get(bubble_id(name), ""))
                if hit is not None and hit.status != "avoided" and p.typed:
                    store.emit(BubbleStatusChangeEvent(bubble_id=hit.id, action="avoid"), caused_by=caused_by)
                    out.avoided.append(hit.name)
                    continue
            slug = bubble_id(name)
            if len(name) < 2 or (len(name) < 3 and name.isascii()) or slug in seen:  # "夜市" is a fine 2-character tag
                continue
            seen.add(slug)
            p = Proposal(name, p.typed, p.avoid, p.origin)
            target = slug if slug in trip.bubbles else alias_to_id.get(slug)
            if target:  # exact (or alias) match
                if p.typed and not p.avoid:
                    store.emit(BubbleExtractedEvent(source=source, merge_id=target), caused_by=caused_by)
                    out.merged.append((name, trip.bubbles[target].name))
                else:
                    out.skipped.append(name)
                continue
            if slug in trip.dropped and not p.typed:
                out.skipped.append(name)  # dropped from this trip: only the user typing it brings it back
                continue
            todo.append(p)
        snapshot = trip.model_copy(deep=True) if todo else None
    if not todo:
        return out
    given = dict(verdicts or {})
    verdicts = dict(given)  # ---- 2. the LLM judge, without the lock
    for avoid in (False, True):  # an "avoid X" is only compared with bubbles that are already avoided
        batch = [p.name for p in todo if p.avoid == avoid and p.name not in given]
        verdicts.update(judge(snapshot, batch, llm, only_avoided=avoid))
    with store.lock:  # ---- 3. apply, re-checking what may have changed meanwhile
        trip = store.state.trip
        for p in todo:
            slug = bubble_id(p.name)
            if slug in trip.bubbles:  # created meanwhile (e.g. typed twice quickly): treat as an exact match
                if p.typed and not p.avoid:
                    store.emit(BubbleExtractedEvent(source=source, merge_id=slug), caused_by=caused_by)
                    out.merged.append((p.name, trip.bubbles[slug].name))
                else:
                    out.skipped.append(p.name)
                continue
            v = verdicts.get(p.name) or Verdict(tag=p.name, theme=badges.theme_for(p.name))
            if v.relation == "same" and v.same_as in trip.bubbles:
                original = trip.bubbles[v.same_as]
                if p.typed and not p.avoid:  # you said it again: counts as re-typing the original, which keeps its name
                    store.emit(BubbleExtractedEvent(source=source, merge_id=original.id, alias=p.name), caused_by=caused_by)
                    out.merged.append((p.name, original.name))
                else:
                    store.emit(BubbleExtractedEvent(source=source, alias_of=original.id, alias=p.name), caused_by=caused_by)
                    out.skipped.append(p.name)
                continue
            now = store._clock()
            if p.typed:
                b = new_user_avoided(p.name, now) if p.avoid else new_typed(p.name, now)
            else:
                b = new_suggested(p.name, origin=p.origin, now=now)
                if v.relation == "related":
                    b.related_to = [r for r in v.related_to if r in trip.bubbles]
                    b.because = because(trip, v) if b.related_to else ""
            b.theme = v.theme
            store.emit(BubbleExtractedEvent(source=source, bubble=b), caused_by=caused_by)
            out.created.append(b)
    return out


def add_suggested(store: Store, name: str, source: str, origin: str = "ai_inferred") -> str | None:
    """Convenience wrapper: register ONE AI suggestion. Returns the new bubble's id, or None if nothing was created."""
    r = register_bubbles(store, [Proposal(name, origin=origin)], source)
    return r.created[0].id if r.created else None
