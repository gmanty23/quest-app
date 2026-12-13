"""Deterministic offline stand-in for the LLM (LLM_MOCK=1). No network, no randomness except a seeded Generator.

quest_batch maps the bubbles in the prompt to the templates in backend/tests/fixtures/mock_quests_<city>.json
(hand-written for Taipei and Tokyo: each template has a hook, an angle and a lore paragraph, and the bank has phrases
in the city's language, DECISIONS #100; any other city gets one generic quest per landmark).
The other calls are small rule-based generators. Output is validated against the same Pydantic schemas as the
real model, so the rest of the app cannot tell the difference (the UI shows a MOCK badge).
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import config
from .signals import KEYWORDS, constraint_from_text
from .similarity import is_same
from .util import normalise_place, slugify
from .photo_prompts import fallback_prompt

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
NEGATIVE_PREFIXES = ("i don't like ", "i dont like ", "i do not like ", "i'm not into ", "avoid ", "no ", "not into ", "don't like ", "do not like ", "hate ", "skip ", "stay away from ")
FILLER_PREFIXES = (
    "i really like ", "i like ", "i love ", "i want ", "i'm into ", "i am into ", "into ", "interested in ",
    "focus on ", "more ", "some ", "show me ", "looking for ",
)
TASTE_PHRASES = ("don't like", "do not like", "not into", "boring", "hate", "dislike", "not my thing", "meh", "not interested")


@lru_cache
def _bank(city: str) -> dict:
    p = FIXTURES / f"mock_quests_{city}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return _landmark_bank(city)


def _landmark_bank(city: str) -> dict:
    """A city with no hand-written mock bank (the curated cities of DECISIONS #96): Taipei's interest themes and
    wildcards, and one generic quest per landmark of data/cities/<city>.json, themed by keyword when its name says
    so (a temple, a museum...). The places are the city's landmarks, so the mock geocoder finds them."""
    base = json.loads((FIXTURES / "mock_quests_taipei.json").read_text(encoding="utf-8"))
    try:
        landmarks = config.load_city(city).get("landmarks", [])
    except (FileNotFoundError, OSError):
        return base  # unknown city: Taipei's bank (its places will not resolve there)
    templates = []
    for i, lm in enumerate(landmarks):
        name = lm["name"]
        templates.append({
            "theme": theme_for(name, base), "title": f"An Hour at {name}"[:60], "place_query": name,
            "neighborhood": lm.get("neighborhood", ""), "indoor": bool(lm.get("indoor")), "social_level": 1 + i % 2,
            "cost_tier": "free" if i % 3 == 0 else "budget", "badge_motto": f"Found the quiet side of {name}"[:60],
            "main_mission": f"Spend an hour at {name} and find one detail most visitors walk past.",
            "subquests": [f"Walk once around {name} without a plan", "Pick one detail and look closer",
                          "Ask someone nearby what they would not miss"],
            "field_notes": [
                {"type": "LORE", "title": f"About {name}"[:48], "text": f"{name} is one of the city's well-known places. (Mock note.)"},
                {"type": "HINT", "title": "Go early", "text": "Mornings are quieter; you will notice more. (Mock note.)"},
                {"type": "SURVIVAL", "title": "Keep it simple", "text": "Carry water and a small amount of cash. (Mock note.)"},
            ],
        })
    return {"city": city, "themes": base["themes"], "wildcards": base["wildcards"], "templates": templates, "phrases": []}


def _note(n: dict) -> dict:
    """A bank note in the LLM's output shape: language help only when all three phrase parts are there."""
    phrase = {k: n.get(k) for k in ("phrase_local", "phrase_romanised", "phrase_en")}
    if not all(phrase.values()):
        phrase = dict.fromkeys(phrase)
    return {"type": n["type"], "title": n["title"], "text": n["text"], **phrase, "source_ids": []}


def theme_for(name: str, bank: dict) -> str | None:
    """Best theme for a bubble name by keyword match (longest keyword wins)."""
    low = f" {re.sub(r'[^a-z0-9é ]+', ' ', name.lower())} "
    best, best_len = None, 0
    for theme, d in bank["themes"].items():
        for kw in d["keywords"]:
            if f" {kw} " in low or (len(kw) > 4 and kw in low):
                if len(kw) > best_len:
                    best, best_len = theme, len(kw)
    return best


def _clean_fragment(frag: str) -> tuple[str, bool]:
    f = frag.strip().strip(".!?;:").strip()
    low = f.lower()
    neg = False
    for p in NEGATIVE_PREFIXES:
        if low.startswith(p):
            neg, f, low = True, f[len(p):].strip(), low[len(p):].strip()
            break
    changed = True
    while changed:
        changed = False
        for p in FILLER_PREFIXES:
            if low.startswith(p):
                f, low, changed = f[len(p):].strip(), low[len(p):].strip(), True
    return f, neg


def _title_case(s: str) -> str:
    return " ".join(w if w.isupper() else w.capitalize() for w in s.split()[:4])


class MockLLM:
    def __init__(self, settings: config.Settings | None = None):
        self.s = settings or config.get_settings()

    def generate(self, call_type: str, ctx: dict) -> dict:
        return getattr(self, f"_{call_type}")(ctx)

    # ---- quest_batch ------------------------------------------------------------------------------------
    def _quest_batch(self, ctx: dict) -> dict:
        bank = _bank(ctx.get("city") or self.s.city)
        rng = np.random.default_rng(int(ctx.get("seed", 0)))
        used = {normalise_place(p) for p in ctx.get("do_not_reuse", [])}
        kinds = {c["kind"] for c in ctx.get("constraints", [])}
        battery = int(ctx.get("social_battery", 2))
        templates = bank["templates"]

        anchor, radius = ctx.get("anchor"), ctx.get("radius_km")
        city_cfg = config.load_city(ctx.get("city") or self.s.city) if anchor and radius else None

        def too_far(t: dict) -> bool:  # "How far will you go?": a well-behaved "LLM" stays in range
            if not city_cfg:
                return False
            from .verifier import haversine, match_landmark
            lm = match_landmark(city_cfg, t["place_query"])
            return lm is not None and haversine(anchor["lat"], anchor["lng"], lm["lat"], lm["lng"]) > radius

        # a well-behaved "LLM" writes "Speak local" quests as quest_batch.v10 asks: one exploit at battery 2, one exploit + one
        # probe at battery 3 (#123, #125); want_talk[0] = how many the current role still wants
        want_talk = [1 if battery >= 2 else 0]

        def pref(t: dict) -> float:  # a well-behaved "LLM" respects hints; the verifier enforces them anyway
            s = 0.0
            if want_talk[0] > 0 and t.get("talk"):
                s += 0.5
            if too_far(t):
                s -= 8
            if "raining" in kinds and not t["indoor"]:
                s -= 10
            if t["social_level"] > battery:
                s -= 5
            if "budget_only" in kinds and t["cost_tier"] not in ("free", "budget"):
                s -= 3
            return s

        retry = bool(ctx.get("want"))  # quest_retry: the "model" was told what the checks removed and why

        def take(theme: str | None, name: str) -> dict | None:
            pool = [t for t in templates if t["theme"] == theme and normalise_place(t["place_query"]) not in used] if theme else []
            if retry:  # it learned from the feedback: never repeat a hard-filter violation if anything else fits
                pool = [t for t in pool if pref(t) >= 0]
                if not pool:
                    pool = [t for t in templates if normalise_place(t["place_query"]) not in used and pref(t) >= 0]
            generic = False
            if not pool:
                pool = [t for t in templates if normalise_place(t["place_query"]) not in used]
                generic = True
            if not pool:
                return None
            order = rng.permutation(len(pool))
            ranked = sorted(((pref(pool[i]), -int(k), i) for k, i in enumerate(order)), reverse=True)
            t = dict(pool[ranked[0][2]])
            used.add(normalise_place(t["place_query"]))
            if generic:  # the template is about another theme: its own hook, angle and story do not fit this interest
                t["title"] = f"A Taste of {name}"
                t["main_mission"] = f"Spend an hour around {t['place_query']} looking for anything that fits '{name}'."
                for k in ("hook", "angle"):
                    t.pop(k, None)
            return t

        def make(t: dict, role: str, ids: list[str], why: str, new_tag: str | None = None) -> dict:
            return {
                "title": t["title"], "place_query": t["place_query"], "neighborhood": t["neighborhood"],
                "used_bubble_ids": ids, "role": role, "hook": t.get("hook") or f"{why} {t['main_mission']}",
                "indoor": t["indoor"], "social_level": t["social_level"], "cost_tier": t["cost_tier"],
                "badge_motto": t["badge_motto"], "angle": t.get("angle") or f"{t['place_query']} fits: {why}",
                "source_ids": [], "new_tag": new_tag, "talk": bool(t.get("talk")) and battery >= 2,
            }

        favs, probes = ctx.get("favourites", []), ctx.get("probes", [])
        quests: list[dict] = []
        want = ctx.get("want")  # quest_retry: only the missing ones
        n_exploit = want.get("exploit", 0) if want else config.N_CANDIDATES_EXPLOIT
        n_probe = want.get("probe", 0) if want else config.N_CANDIDATES_PROBE
        n_wild = want.get("wildcard", 0) if want else config.N_CANDIDATES_WILDCARD
        if favs:
            for i in range(n_exploit):
                a = favs[i % len(favs)]
                b = favs[(i + 1) % len(favs)] if i in (1, 4) and len(favs) > 1 else None  # pair quests at positions 2 and 5
                t = take(theme_for(a["name"], bank), a["name"])
                if t is None:
                    continue
                ids = [a["id"]] + ([b["id"]] if b else [])
                names = " + ".join([a["name"]] + ([b["name"]] if b else []))
                quests.append(make(t, "exploit", ids, f"You like {names}."))
                if t.get("talk"):
                    want_talk[0] = 0
        want_talk[0] = 1 if battery >= 3 else 0
        for i in range(n_probe):
            if probes:
                p = probes[i % len(probes)]
                # as quest_batch.v8+ asks: some probes also fit a favourite (positions 3 and 4), so probe cards differ in
                # k / fit / uncertainty and the probe strategies (T4) have something to choose between
                f = favs[i % len(favs)] if favs and i in (2, 3) else None
                t = take(theme_for(p["name"], bank), p["name"])
                if t is not None:
                    quests.append(make(t, "probe", [p["id"]] + ([f["id"]] if f else []), f"Testing whether {p['name']} is for you."))
                    if t.get("talk"):
                        want_talk[0] = 0
        # wildcards: a NEW interest from the bank's wildcard themes, never one the traveller already has / dropped
        known = list(ctx.get("existing_names", [])) + [x[2:].replace("_", " ") for x in ctx.get("dropped_slugs", [])]
        themes = list(bank["wildcards"])
        start = int(rng.integers(len(themes))) if themes else 0
        for theme in themes[start:] + themes[:start]:
            if n_wild <= 0:
                break
            label = bank["themes"][theme]["label"]
            if any(slugify(label) == slugify(k) or is_same(label, k) for k in known):
                continue
            if not any(t["theme"] == theme and normalise_place(t["place_query"]) not in used and pref(t) >= 0 for t in templates):
                continue  # nothing in this theme fits today's hints: try the next theme
            t = take(theme, label)
            if t:
                quests.append(make(t, "wildcard", [], f"Something new: {label}.", new_tag=label))
                known.append(label)
                n_wild -= 1
        return {"quests": quests}

    def _quest_retry(self, ctx: dict) -> dict:
        """The targeted retry: same bank, only the roles and counts in ctx['want']."""
        return self._quest_batch(ctx)

    # ---- bubble_extract -----------------------------------------------------------------------------------
    def _bubble_extract(self, ctx: dict) -> dict:
        existing = ctx.get("existing", [])  # [{"id","name"}]
        by_slug = {slugify(b["name"]): b["id"] for b in existing}
        out: list[dict] = []
        seen: set[str] = set()
        for frag in re.split(r"[,;\n]|\band\b|\.\s", ctx.get("message", "")):
            name, neg = _clean_fragment(frag)
            if len(name) < 3:
                continue
            slug = slugify(name)
            if slug in seen:
                continue
            seen.add(slug)
            merge = by_slug.get(slug)
            if merge is None:  # a dislike of an existing interest matches it too (as the real model does, #147)
                toks = set(slug.split("_"))
                for b in existing:
                    bt = set(slugify(b["name"]).split("_"))
                    if toks and bt and len(toks & bt) / len(toks | bt) >= 0.5:
                        merge = b["id"]
                        break
            if merge:
                out.append({"merge_id": merge, "new_tag": None, "avoid": neg})
            else:
                tag = _title_case(name)
                if neg and not tag.lower().startswith("avoid"):
                    tag = f"Avoid {tag}"
                out.append({"merge_id": None, "new_tag": tag, "avoid": neg})
            if len(out) >= 5:
                break
        return {"bubbles": out}

    # ---- fewshot_rank (learner `fewshot`) -------------------------------------------------------------------
    def _fewshot_rank(self, ctx: dict) -> dict:
        """Deterministic stand-in: past quests sharing an interest pull the score up (liked) or down (disliked);
        a liked interest adds 15, an avoided one takes 30."""
        liked, avoided = set(ctx.get("liked_ids", [])), set(ctx.get("avoided_ids", []))
        out = []
        for c in ctx.get("candidates", []):
            b = set(c["bubble_ids"])
            pos = sum(1 for e in ctx.get("examples", []) if e["liked"] and b & set(e["bubble_ids"]))
            neg = sum(1 for e in ctx.get("examples", []) if not e["liked"] and b & set(e["bubble_ids"]))
            s = 50 + 35 * (pos - neg) / (pos + neg + 1) + (15 if b & liked else 0) - (30 if b & avoided else 0)
            out.append({"id": c["id"], "score": int(max(0.0, min(100.0, s)) + 0.5)})
        return {"scores": out}

    # ---- direct_rank (learners `llm_direct`, `llm_direct_flash`) -------------------------------------------------------
    def _direct_rank(self, ctx: dict) -> dict:
        """The fewshot rule over the WHOLE history (every past quest with a taste signal). Deterministic."""
        return self._fewshot_rank(ctx)

    # ---- cot_rank (learner `chain_of_thoughts`) -------------------------------------------------------------------------------
    def _cot_rank(self, ctx: dict) -> dict:
        """The fewshot rule for the scores, plus template reasoning. Deterministic."""
        scores = self._fewshot_rank(ctx)["scores"]
        ex = ctx.get("examples", [])
        n_up, n_down = sum(e["liked"] for e in ex), sum(not e["liked"] for e in ex)
        evidence = ([f"Accepted or enjoyed {n_up} related mission(s)"] if n_up else []) + \
                   ([f"Turned down {n_down} related mission(s)"] if n_down else []) or ["No related missions yet: going by the interests"]
        reasons = [{"id": s["id"], "reason": ("Close to what you enjoyed before." if s["score"] >= 60 else
                                              "Not much like what you picked so far." if s["score"] < 45 else
                                              "Could go either way for you.")} for s in scores]
        return {"evidence": evidence, "traveller_model": "Mock traveller: likes the trip's active interests.",
                "scores": scores, "card_reasons": reasons}

    # ---- method_actor (eval only, L6) ---------------------------------------------------------------------------
    def _method_actor(self, ctx: dict) -> dict:
        """Deterministic stand-in for the role-played traveller: accepts a card when the actor's hidden mock taste
        (eval/assets/actors/index.json, never in the prompt) of its interests is positive on average."""
        taste = ctx.get("mock_taste", {})
        out = []
        for c in ctx.get("cards", []):
            ts = [float(taste.get(b, 0.0)) for b in c.get("bubble_ids", [])]
            u = sum(ts) / len(ts) if ts else 0.0
            decision = "accept" if u > 0.3 else ("not_interested" if u < -0.3 else "skip")
            fit = max(1, min(5, round(3 + 1.5 * u)))
            out.append({"id": c["id"], "thought": "Mock traveller reaction.", "decision": decision, "fit": fit})
        return {"answers": out}

    # ---- eval only: M4 harness tests (DECISIONS #144) ------------------------------------------------------------
    def _direct_quests(self, ctx: dict) -> dict:
        """The plain-prompt baseline: bank places for the interests, no tags (a real model may break today's rules)."""
        bank = _bank(ctx.get("city") or self.s.city)
        names = [*ctx.get("favourites", []), *ctx.get("probes", [])] or ["the city"]
        out = []
        for i, t in enumerate(bank.get("templates", [])[:10]):
            out.append({"title": t.get("title", f"Quest {i + 1}"), "place": t.get("place_query", "Taipei 101"),
                        "neighborhood": t.get("neighborhood", ""),
                        "description": f"An idea for someone into {names[i % len(names)]}."})
        return {"quests": out}

    def _harness_judge(self, ctx: dict) -> dict:
        """Deterministic labels from the card's own words: rain-proof if it says museum/temple/café/market…, social 1."""
        indoor_words = ("museum", "temple", "café", "cafe", "gallery", "shop", "hall", "library", "theatre", "theater",
                        "bookstore", "market", "station", "tea")
        interests = ctx.get("interests", [])
        cards = []
        for c in ctx.get("cards", []):
            text = f"{c.get('title', '')} {c.get('place', '')} {c.get('description', '')}".lower()
            hit = next((n for n in interests if n.lower().split()[0] in text), "none")
            cards.append({"id": c["id"], "indoor": any(w in text for w in indoor_words), "social": 1, "cost": "budget",
                          "interest": hit})
        return {"cards": cards}

    def _harness_grounding(self, ctx: dict) -> dict:
        """Supported when the card's place is named in the sources, else unsupported (deterministic)."""
        src = (ctx.get("research") or "").lower()
        return {"cards": [{"id": c["id"], "claim": c.get("description", "")[:60],
                           "fact": "supported" if c.get("place", "").lower() and c.get("place", "").lower() in src
                           else "unsupported"} for c in ctx.get("cards", [])]}

    # ---- decline_reason --------------------------------------------------------------------------------------
    def _decline_reason(self, ctx: dict) -> dict:
        text = ctx.get("text", "").strip()
        parts = []
        for frag in [p.strip() for p in re.split(r"\bbut\b|[;,]|\band\b", text, flags=re.I) if p.strip()]:
            low = frag.lower()
            if any(p in low for p in TASTE_PHRASES):
                m = re.search(r"(?:like|into|hate|dislike)\s+(.+)$", low)
                theme = _title_case(re.sub(r"^(the|any|all)\s+", "", m.group(1)).strip()) if m else None
                parts.append({"kind": "TASTE_DISLIKE", "constraint": None, "avoid_theme": theme or None, "text": frag})
            else:
                c = constraint_from_text(frag)
                parts.append({"kind": "SITUATIONAL", "constraint": c.kind, "avoid_theme": None, "text": frag})
        if not parts:
            parts = [{"kind": "SITUATIONAL", "constraint": "soft", "avoid_theme": None, "text": text}]
        return {"parts": parts}

    # ---- field_note_answer -------------------------------------------------------------------------------------
    def _field_note_answer(self, ctx: dict) -> dict:
        q = ctx.get("question", "")
        low = q.lower()
        quest = ctx.get("quest", {})
        counts = ctx.get("helpful_counts", {})
        if re.search(r"\b(history|why|who|when|story|origin|built|founded|old)\b", low):
            cat = "LORE"
        elif re.search(r"\b(where|find|look|spot|see|photo|view|best time)\b", low):
            cat = "HINT"
        elif re.search(r"\b(eat|order|say|phrase|etiquette|how to|pay|cash|tip|safe|dress|rule|polite)\b", low):
            cat = "SURVIVAL"
        else:  # preferred note style = the most helpful category so far (ties: LORE > HINT > SURVIVAL)
            cat = max(("LORE", "HINT", "SURVIVAL"), key=lambda c: (counts.get(c, 0), -("LORE", "HINT", "SURVIVAL").index(c)))
        base = next((n for n in quest.get("field_notes", []) if n["type"] == cat), None)
        place = quest.get("place_query", "this place")
        answer = (base["text"] + f" (About {place}.)") if base else f"{place} rewards slow looking; ask a local what they would not miss."
        bank = _bank(self.s.city)
        have = {slugify(n) for n in ctx.get("existing_names", [])}
        extracted = None
        for theme, d in bank["themes"].items():
            if any(re.search(rf"\b{re.escape(k)}\b", low) for k in d["keywords"]) and slugify(d["label"]) not in have:
                extracted = d["label"]
                break
        title = (base["title"] if base else "A local tip")[:48]
        return {"category": cat, "title": title, "answer": answer[:400], "extracted_bubble": extracted}

    # ---- research_queries (Phase 2, DECISIONS #85) ------------------------------------------------------------
    def _research_queries(self, ctx: dict) -> dict:
        city = str(ctx.get("city", self.s.city)).title()
        return {"items": [{"interest": n, "queries": [f"{n} {city}"]} for n in ctx.get("interests", [])]}

    # ---- web_research / events_today (G2): mock mode never searches the web, so these say "nothing found" ------------
    def _web_research(self, ctx: dict) -> dict:
        return {"facts": []}

    def _events_today(self, ctx: dict) -> dict:
        return {"events": []}

    # ---- quest_details (Phase 2 P4) --------------------------------------------------------------------------
    def _quest_details(self, ctx: dict) -> dict:
        """The full mission from the bank template of the same place (or a generic one), deterministic per quest id.
        A hand-written template brings its own story (lore), steps and notes; the bank's phrases are in the city's
        language (DECISIONS #100). A variable number of notes (the real model writes 2-12): the template's + 0-6 extras."""
        quest = ctx.get("quest", {})
        bank = _bank(ctx.get("city") or self.s.city)
        place = quest.get("place_query", "this place")
        same_place = [x for x in bank["templates"] if normalise_place(x["place_query"]) == normalise_place(place)]
        # several templates can share a place (missions harvested from live runs): the one with this title first
        t = next((x for x in same_place if normalise_place(x["title"]) == normalise_place(quest.get("title", ""))),
                 same_place[0] if same_place else None)
        interests = ctx.get("interests") or ["your interests"]
        seed = int(hashlib.sha1(str(quest.get("quest_id", place)).encode()).hexdigest()[:8], 16)
        rng = np.random.default_rng(seed)
        if t and t.get("lore") and normalise_place(quest.get("title", "")) == normalise_place(t["title"]):
            lore = t["lore"]  # the hand-written story of this very quest
        else:
            lore = (f"{place} has been part of {str(ctx.get('city') or self.s.city).title()}'s daily life for a long time, and many "
                    f"visitors find it shows the city at its most genuine. It fits {' and '.join(interests)}: "
                    f"{quest.get('hook') or 'there is a lot to notice if you take your time'} (Simulated story: mock mode.)")
        mission = t["main_mission"] if t else f"Spend an hour around {place} looking for one detail that surprises you."
        subs = list(t["subquests"]) if t else ["Walk around once without a plan", "Pick one detail and look closer",
                                                "Note what surprised you"]
        notes = [_note(n) for n in (t["field_notes"] if t else [
            {"type": "LORE", "title": "A place with layers", "text": "Places like this often changed use over the years; look for old signs."},
            {"type": "HINT", "title": "Go slow", "text": "Small details usually tell the best story."}])]
        have = {n["title"] for n in notes}
        extras = [_note(n) for n in bank.get("phrases", [])] + [_note(
            {"type": "HINT", "title": "Look up", "text": "Upper floors and rooftops often keep older details than the street level."})]
        extras = [n for n in extras if n["title"] not in have]
        order = rng.permutation(len(extras))
        notes += [extras[i] for i in order[: int(rng.integers(0, len(extras) + 1))]][: 12 - len(notes)]
        return {"lore": lore, "main_mission": mission, "subquests": subs, "field_notes": notes,
                "photo_prompts": [fallback_prompt(x) for x in subs],
                "step_phrases": list(t.get("step_phrases", [])) if t else []}  # hand-written phrase cards (#123)  # the code rules stand in for the AI's ideas (#120)

    # ---- archetype ---------------------------------------------------------------------------------------------
    def _archetype(self, ctx: dict) -> dict:
        names = ctx.get("top_bubbles", [])
        bank = _bank(self.s.city)
        table = {
            "night_markets": "Night Market Nomad", "street_food": "Street Food Scholar", "temples": "Temple Wanderer",
            "quiet_cafes": "Quiet Corner Seeker", "scenic_walks": "Slow City Stroller", "museums": "Curious Culture Hound",
            "hiking": "Trail Hopping Local", "local_markets": "Market Day Regular",
        }
        theme = theme_for(names[0], bank) if names else None
        title = table.get(theme or "", "Curious City Explorer")
        top = ", ".join(names[:3]) if names else "new places"
        n = len(ctx.get("stamps", []))
        bio = (f"You are drawn to {top}, and you follow your curiosity at your own pace. "
               f"{'You have already collected ' + str(n) + ' stamp' + ('s' if n != 1 else '') + ' and keep exploring.' if n else 'Your first stamp is waiting just around the corner.'}")
        return {"title": title, "bio": bio}

    # ---- bubble_relate ------------------------------------------------------------------------------------------
    def _bubble_relate(self, ctx: dict) -> dict:
        from .similarity import relate, is_same

        return {"items": [v.as_item() for v in relate(ctx.get("tags", []), ctx.get("existing", []))]}

    # ---- bubble_suggest ----------------------------------------------------------------------------------------
    def _bubble_suggest(self, ctx: dict) -> dict:
        bank = _bank(self.s.city)
        have = {slugify(n) for n in ctx.get("existing_names", [])}
        labels = [bank["themes"][t]["label"] for t in bank["wildcards"]] + [d["label"] for d in bank["themes"].values()]
        seen, pool = set(), []
        for lab in labels:
            if slugify(lab) not in have and slugify(lab) not in seen:
                seen.add(slugify(lab))
                pool.append(lab)
        if not pool:
            return {"bubbles": []}
        start = int(ctx.get("seed", 0)) % len(pool)
        picks = [pool[(start + i) % len(pool)] for i in range(min(2, len(pool)))]
        recent = ctx.get("recent_titles", [])
        why = f"Based on quests like '{recent[0]}'." if recent else "Something new to try in this city."
        return {"bubbles": [{"tag": p, "reason": why} for p in picks]}


__all__ = ["MockLLM", "theme_for", "KEYWORDS"]
