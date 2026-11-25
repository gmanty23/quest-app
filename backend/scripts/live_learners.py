"""Live learner run: EVERY learner with REAL OpenRouter calls, a simulated traveller, mission-quality checks and a harvest of
real missions for the mock bank. Costs money (about $0.06-0.10 for 9 learners x 4 boards); announce it before running.

    cd backend && python scripts/live_learners.py [--learners bandit fewshot] [--boards 4] [--harvest 10] [--no-write]
    cd backend && python scripts/live_learners.py --promote ../data/live_harvest/taipei-<stamp>.json --pick 0 3 5

Per learner, on a TEMPORARY copy of the state (the test seed with 9 interests; the real data/events.jsonl is never touched):
  1. the learner is selected (as in Developer Mode), the anchor is set to Taipei 101
  2. `build_board` -> a simulated traveller answers every learner card (accept / decline "not interested" / no answer)
     from hidden tastes over the seed interests -> the next board, --boards times. Wildcards are not answered (that would
     create interests and call the bubble judge).
Then it checks the missions in code (repeated places, near-duplicate titles, too-broad places, interest ids, coverage), shows
the learning signal (simulation, one run: not evidence), lists every card with its interests for a hand review, and writes
docs/LIVE_LEARNERS_REPORT.md. With --harvest N it opens the full mission of N varied cards and saves them, in the mock bank's
template shape, to data/live_harvest/ (gitignored); --promote appends the picked ones to tests/fixtures/mock_quests_<city>.json
after checks (known theme, place in the city's landmark list so GEO_MOCK=1 finds it, no duplicate title).
Usage goes to the REAL data/llm_usage.jsonl, so it counts against LLM_BUDGET_USD. No key is printed or written.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import shutil
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import live_smoke  # noqa: E402  (also puts backend/ on sys.path)

REPO = live_smoke.REPO
REPORT = REPO / "docs" / "LIVE_LEARNERS_REPORT.md"
HARVEST_DIR = REPO / "data" / "live_harvest"
FIXTURES = live_smoke.BACKEND / "tests" / "fixtures"

# The simulated traveller's hidden tastes over the test seed's interests (-1 dislike .. +1 like; missing = 0, indifferent).
TASTES: dict[str, float] = {
    "b_temples_shrines": 1.0, "b_museum_days": 1.0, "b_quiet_cafes": 0.8, "b_scenic_walks": 0.5,
    "b_night_markets": -1.0, "b_street_food": -1.0, "b_local_markets": -0.5,
}
# A traveller with SPECIFIC interests (films, a game, books, architecture, secret bars), to test tailored missions
# (`--traveller specific`, seed in scripts/seeds/specific_interests.json).
SPECIFIC_TASTES: dict[str, float] = {
    "b_edward_yang_films": 1.0, "b_detention_game": 1.0, "b_jimmy_liao_books": 0.8, "b_colonial_architecture": 0.8,
    "b_speakeasy_bars": -0.5, "b_night_markets": -1.0, "b_bubble_tea_history": -0.5,
}
TRAVELLERS = {"generic": (live_smoke.TEST_SEED, dict(TASTES)),
              "specific": (SCRIPTS / "seeds" / "specific_interests.json", SPECIFIC_TASTES)}
ACCEPT_ABOVE, DECLINE_BELOW, NOISE = 0.35, -0.25, 0.15
# Card-writing checks (DECISIONS #110): "Explore / Visit X" titles and stock phrases are what the live run read as generic.
GENERIC_TITLE = r"^(explore|visit|discover|experience|wander|stroll|savor|savour|relax|unwind|enjoy|chill|hike|dive)\b"
STOCK_PHRASES = ("immerse yourself", "perfect escape", "hidden gem", "vibrant atmosphere", "feast for the senses",
                 "something for everyone", "must-see", "must visit", "step back in time", "bustling", "!")
NEAR_DUP_RATIO = 0.8
BROAD_NAMES = ("taipei", "taipei city", "臺北市", "台北市", "新北市", "new taipei")  # the whole city, not a venue
BROAD_ENDINGS = (" district", "區", " area")  # a district, not a venue


# ---- pure helpers (unit-tested) ---------------------------------------------------------------------
def utility(bubble_ids: list[str], tastes: dict[str, float] = TASTES) -> float:
    """The traveller's hidden liking of a quest: the mean taste of its interests (0 when it has none)."""
    return float(np.mean([tastes.get(b, 0.0) for b in bubble_ids])) if bubble_ids else 0.0


def answer(bubble_ids: list[str], rng: np.random.Generator, tastes: dict[str, float] = TASTES) -> tuple[str, str | None] | None:
    """(kind, reason) the simulated traveller gives a card, or None (no answer). Seeded noise only."""
    u = utility(bubble_ids, tastes) + float(rng.normal(0.0, NOISE))
    if u > ACCEPT_ABOVE:
        return "accept", None
    if u < DECLINE_BELOW:
        return "decline", "not_interested"
    return None


def norm(s: str) -> str:
    return " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in s or "").split())


def near_duplicates(titles: list[str], ratio: float = NEAR_DUP_RATIO) -> list[tuple[str, str, float]]:
    """Pairs of different titles that read almost the same (difflib ratio on normalised text)."""
    out = []
    t = list(dict.fromkeys(titles))
    for i in range(len(t)):
        for j in range(i + 1, len(t)):
            r = difflib.SequenceMatcher(None, norm(t[i]), norm(t[j])).ratio()
            if r >= ratio:
                out.append((t[i], t[j], round(r, 2)))
    return out


def repeated(places: list[str]) -> dict[str, int]:
    """Places (normalised) shown more than once."""
    c = Counter(norm(p) for p in places if p)
    return {p: n for p, n in c.items() if n > 1}


def repeats_after_answer(boards: list[list[dict]]) -> list[str]:
    """Places shown again after the traveller answered them on an earlier board (should never happen: seen_places)."""
    answered: set[str] = set()
    out = []
    for cards in boards:
        out += [c["place"] for c in cards if norm(c["place"]) in answered or norm(c["place_query"]) in answered]
        answered |= {x for c in cards if c.get("answer") for x in (norm(c["place"]), norm(c["place_query"]))}
    return out


def too_broad(osm_name: str | None, city: str = "taipei") -> bool:
    """The geocoder matched an area (a city or district), not a venue."""
    n = (osm_name or "").strip().lower()
    if not n:
        return False
    return n in (city, f"{city} city", *BROAD_NAMES) or n.endswith(BROAD_ENDINGS)


def learning_signal(cards: list[dict]) -> dict:
    """Share of the learner's cards the traveller likes / dislikes, and the mean fit estimate on each side."""
    own = [c for c in cards if c["role"] != "wildcard"]
    liked = [c for c in own if c["u"] > 0]
    disliked = [c for c in own if c["u"] < 0]
    mean_p = lambda xs: round(float(np.mean([c["p"] for c in xs])), 2) if xs and all(c["p"] is not None for c in xs) else None  # noqa: E731
    n = max(1, len(own))
    return {"liked": round(len(liked) / n, 2), "disliked": round(len(disliked) / n, 2), "p_liked": mean_p(liked),
            "p_disliked": mean_p(disliked)}


def generic_title(title: str) -> bool:
    """'Explore the National Palace Museum': a verb that says nothing, then the place."""
    import re

    return bool(re.match(GENERIC_TITLE, (title or "").strip().lower()))


def stock_phrases(text: str) -> list[str]:
    low = (text or "").lower()
    return [p for p in STOCK_PHRASES if p in low]


def to_template(cand: dict, bubble_names: list[str], bank: dict, meta: dict) -> dict:
    """A harvested mission in the mock bank's template shape (+ `source` and `_meta` for the hand review)."""
    from app.mock_llm import theme_for

    theme = next((t for t in (theme_for(n, bank) for n in bubble_names) if t), None)
    notes = []
    for n in cand.get("field_notes", []):
        note = {"type": n["type"], "title": n["title"], "text": n["text"]}
        if n.get("phrase_zh") and n.get("phrase_pinyin") and n.get("phrase_en"):
            note.update(phrase_local=n["phrase_zh"], phrase_romanised=n["phrase_pinyin"], phrase_en=n["phrase_en"])
        notes.append(note)
    return {
        "theme": theme, "title": cand["title"], "place_query": cand["place_query"], "neighborhood": cand.get("neighborhood", ""),
        "indoor": cand.get("indoor", False), "social_level": cand.get("social_level", 2), "cost_tier": cand.get("cost_tier", "budget"),
        "badge_motto": cand.get("badge_motto", ""), "hook": cand.get("hook", ""), "angle": cand.get("angle", ""),
        "lore": cand.get("lore", ""), "main_mission": cand.get("main_mission", ""), "subquests": list(cand.get("subquests", [])),
        "field_notes": notes, "source": f"live {meta.get('date', '')}".strip(), "_meta": meta,
    }


def strip_cites(t: dict) -> dict:
    """Drop the `[S1]` source markers: the mock bank has no sources for them to point to."""
    import re

    clean = lambda x: re.sub(r"\s*\[S\d+\]", "", x)  # noqa: E731
    t = dict(t, lore=clean(t.get("lore", "")), main_mission=clean(t.get("main_mission", "")),
             subquests=[clean(x) for x in t.get("subquests", [])])
    t["field_notes"] = [dict(n, text=clean(n["text"])) for n in t.get("field_notes", [])]
    return t


def promote_checks(t: dict, bank: dict, city_cfg: dict) -> str | None:
    """Why a harvested template cannot go into the mock bank (None = it can)."""
    from app.verifier import match_landmark

    if t.get("theme") not in bank["themes"]:
        return f"theme {t.get('theme')!r} is not one of the bank's themes"
    if not t.get("main_mission") or not t.get("lore"):
        return "no full mission (details were not written)"
    if match_landmark(city_cfg, t["place_query"]) is None:
        return "place is not in the city's landmark list (GEO_MOCK=1 would not find it)"
    if norm(t["title"]) in {norm(x["title"]) for x in bank["templates"]}:
        return "a template with this title already exists"
    return None


# ---- the run ----------------------------------------------------------------------------------------
def card_row(card, names: dict[str, str], tastes=TASTES) -> dict:
    c = card.candidate
    return {"quest_id": c.quest_id, "role": card.role, "llm_role": c.llm_role, "p": card.p, "title": c.title, "hook": c.hook,
            "place": c.osm_name or c.place_query, "place_query": c.place_query, "bubble_ids": list(c.bubble_ids),
            "interests": [names.get(b, b) + ("*" if b in c.inferred_bubble_ids else "") for b in c.bubble_ids],
            "new_tag": c.new_tag, "u": round(utility(list(c.bubble_ids), tastes), 2) if card.role != "wildcard" else 0.0,
            "angle": c.angle, "sources": len(c.sources), "venue_keys": list(c.venue_keys), "answer": None}


def carry_caches(src: Path | None, dst: Path) -> None:
    """Reuse the previous learner's geocode / research caches: fewer lookups, same results."""
    if src is None:
        return
    for f in ("geo_cache.json", "research_cache.json"):
        if (src / f).exists():
            shutil.copy(src / f, dst / f)


def run_learner(name: str, n_boards: int, seed: int, anchor: str, prev_tmp: Path | None, real_usage: bool,
                harvest_n: int, harvested_places: set[str], harvested_themes: set[str],
                seed_file: Path | None = None) -> tuple[dict, Path]:
    tmp = live_smoke.prepare_temp_state(real_usage=real_usage)
    if seed_file:
        shutil.copy(seed_file, tmp / "seed_state.json")
    carry_caches(prev_tmp, tmp)
    from app import config, state
    from app.board import build_board
    from app.details import ensure_details
    from app.flows import record_feedback
    from app.models import Anchor, MissionAcceptedEvent, SettingChangeEvent

    config.get_settings.cache_clear()
    state.reset_store()
    s = config.get_settings()
    store = state.get_store()
    store.emit(SettingChangeEvent(setting="learner", value=name))
    lm = next((x for x in config.load_city(s.city)["landmarks"] if x["name"] == anchor), None) if anchor else None
    if lm:
        store.emit(SettingChangeEvent(setting="anchor", value=Anchor(lat=lm["lat"], lng=lm["lng"], label=lm["name"]).model_dump()))
    rng = np.random.default_rng([seed, 1])
    win, all_win = live_smoke.UsageWindow(), live_smoke.UsageWindow()
    all_win.start()
    boards, errors = [], []
    t_start = time.perf_counter()
    for i in range(1, n_boards + 1):
        win.start()
        t0 = time.perf_counter()
        try:
            ev = build_board(store)
        except Exception as e:  # noqa: BLE001 - a failing learner is a finding, the run goes on
            errors.append(f"board {i}: {type(e).__name__}: {e}")
            print(f"    board {i}: FAILED {type(e).__name__}: {e}")
            break
        rows = win.rows()
        b = live_smoke.board_summary(ev, rows, time.perf_counter() - t0, f"board {i}")
        names = {k: v.name for k, v in store.state.trip.bubbles.items()}
        b["cards_full"] = [card_row(c, names) for c in ev.cards]
        from app.verifier import landmark_key

        city_cfg = config.load_city(s.city)
        for row in b["cards_full"]:  # at one of the city's listed landmarks = a headline sight (a proxy, DECISIONS #110)
            row["headline"] = bool(landmark_key(city_cfg, row["place_query"]) or landmark_key(city_cfg, row["place"]))
        b["scored"] = len(ev.scores)
        b["rank_cost"] = round(sum(r.get("cost_usd", 0.0) for r in rows if r["call_type"] in ("fewshot_rank", "cot_rank")), 6)
        b["rank_calls"] = sum(1 for r in rows if r["call_type"] in ("fewshot_rank", "cot_rank"))
        b["learner_notes"] = dict(ev.learner_notes or {})
        b["signal"] = learning_signal(b["cards_full"])
        for row in b["cards_full"]:  # the traveller answers every learner card
            if row["role"] == "wildcard":
                continue
            a = answer(row["bubble_ids"], rng)
            if a:
                record_feedback(store, row["quest_id"], a[0], reason=a[1])
                if a[0] == "accept":  # as the /feedback route does (it also writes the details; skipped here: cost)
                    store.emit(MissionAcceptedEvent(quest_id=row["quest_id"]))
                row["answer"] = a[0] if a[0] == "accept" else "decline"
        boards.append(b)
        print(f"    board {i}: {b['cards']} cards in {b['wall_s']} s, ${b['cost_usd']:.4f}; liked {b['signal']['liked']}, "
              f"disliked {b['signal']['disliked']}")

    bubbles = store.state.trip.bubbles
    theta = {k: round(v.theta, 2) for k, v in bubbles.items()}
    harvest = []
    if harvest_n > 0 and boards:
        from app.mock_llm import _bank, theme_for

        bank = _bank(s.city)
        pool = [r for b in reversed(boards) for r in b["cards_full"] if r["role"] != "wildcard"]
        for r in pool:
            if len(harvest) >= harvest_n:
                break
            theme = next((t for t in (theme_for(n.rstrip("*"), bank) for n in r["interests"]) if t), None)
            if norm(r["place"]) in harvested_places or (theme in harvested_themes and len(harvested_themes) < len(bank["themes"])):
                continue
            try:
                ensure_details(store, r["quest_id"])
            except Exception as e:  # noqa: BLE001
                errors.append(f"details for '{r['title']}': {type(e).__name__}: {e}")
                continue
            c = store.state.candidates[r["quest_id"]].model_dump()
            meta = {"learner": name, "role": r["role"], "interests": r["interests"], "osm_name": c.get("osm_name"),
                    "lat": c.get("lat"), "lng": c.get("lng"), "date": time.strftime("%Y-%m-%d")}
            harvest.append(to_template(c, [n.rstrip("*") for n in r["interests"]], bank, meta))
            harvested_places.add(norm(r["place"]))
            if theme:
                harvested_themes.add(theme)

    rows = all_win.rows()
    res = {"learner": name, "boards": boards, "errors": errors, "theta": theta,
           "names": {k: v.name for k, v in bubbles.items()}, "wall_s": round(time.perf_counter() - t_start, 1),
           "cost_usd": round(sum(r.get("cost_usd", 0.0) for r in rows), 6), "calls": live_smoke.per_call(rows),
           "failed": sum(1 for r in rows if not r.get("ok")), "harvest": harvest}
    print(f"  {name}: {len(boards)} boards, ${res['cost_usd']:.4f}, {res['wall_s']} s" + (f", {len(errors)} errors" if errors else ""))
    return res, tmp


def quality(res: dict, city: str) -> dict:
    cards = [c for b in res["boards"] for c in b["cards_full"]]
    places = [c["place"] for c in cards]
    titles = [c["title"] for c in cards]
    own = [c for c in cards if c["role"] != "wildcard"]
    return {
        "repeated_places": repeated(places), "after_answer": repeats_after_answer([b["cards_full"] for b in res["boards"]]),
        "near_dups": near_duplicates(titles),
        "broad": [c["place"] for c in cards if too_broad(c["place"], city)],
        "bad_ids": sum(1 for c in own if not (1 <= len(c["bubble_ids"]) <= 3) or any(b not in res["names"] for b in c["bubble_ids"])),
        "inferred": sum(1 for c in own if any(i.endswith("*") for i in c["interests"])),
        "coverage": sorted({b for c in own for b in c["bubble_ids"]}),
        "full_boards": sum(1 for b in res["boards"] if b["cards"] == 6),
        "generic_titles": sum(1 for c in cards if generic_title(c["title"])),
        "stock": sum(len(stock_phrases(c["hook"])) for c in cards),
        "headline": sum(1 for c in cards if c.get("headline")),
        "cited": sum(1 for c in cards if c.get("sources")),
        "n_cards": len(cards),
    }


def photon_status() -> str:
    """Photon's health during the run: a run made while it refused us must say so (DECISIONS #116)."""
    from app.verifier import PHOTON_STATS

    n, bad, skip = PHOTON_STATS["lookups"], PHOTON_STATS["failed"], PHOTON_STATS["skipped"]
    if not n and not skip:
        return "Photon not used"
    if not bad and not skip:
        return f"Photon: up, {n} lookups"
    return f"**Photon: failed {bad} of {n} lookups, {skip} more sent straight to Nominatim** (down or refusing us)"


def render(s, results: list[dict], before: dict, after: dict, n_boards: int, harvest_path: Path | None, seed: int,
           traveller: str = "generic") -> str:
    from app.llm import CALLS

    total = sum(r["cost_usd"] for r in results)
    q = {r["learner"]: quality(r, s.city) for r in results}
    L = [
        "# Live learner report",
        "",
        f"> Generated by `backend/scripts/live_learners.py` on {time.strftime('%d %b %Y %H:%M')}. REAL OpenRouter calls on temporary "
        "copies of the state; usage logged to `data/llm_usage.jsonl`. The traveller is SIMULATED (hidden tastes below): the "
        "learning numbers are one run of a simulation, not evidence. No secrets in this file.",
        "",
        "## Setup",
        f"- Models: cards `{s.llm_card_model or s.llm_model}`, other calls `{s.llm_model}` (fallback `{s.llm_fallback_model}`), full missions `{s.llm_mission_model or s.llm_model}`; reasoning effort `{s.llm_reasoning_effort}`; `GEO_MOCK={int(s.geo_mock)}`, `GEOCODER={s.geocoder}` ({photon_status()}); "
        f"city `{s.city}`; seed {seed}; {n_boards} boards per learner; anchor Taipei 101; traveller `{traveller}` "
        f"(interests: {', '.join(results[0]['names'].values()) if results else '-'}).",
        f"- Prompts: {', '.join(f'{k}.{v.version}' for k, v in CALLS.items() if k.startswith(('quest', 'fewshot', 'cot')))}.",
        f"- Simulated traveller: likes {', '.join(f'{k[2:]} {v:+g}' for k, v in TASTES.items() if v > 0)}; dislikes "
        f"{', '.join(f'{k[2:]} {v:+g}' for k, v in TASTES.items() if v < 0)}; others 0. Accepts when the mean taste of a card's "
        f"interests + noise (sd {NOISE}) > {ACCEPT_ABOVE}, declines \"not interested\" below {DECLINE_BELOW}, else no answer. "
        "Wildcards are not answered.",
        f"- Budget: ${before['spent_usd']:.4f} spent before, ${after['spent_usd']:.4f} after, of ${after['budget_usd']:.2f}.",
        "",
        "## Summary",
        f"- **This run cost ${total:.4f}** for {len(results)} learners.",
        "",
        "| learner | boards (full) | errors | failed LLM attempts | ranking calls | cost | time |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        rc = sum(b["rank_calls"] for b in r["boards"])
        L.append(f"| {r['learner']} | {len(r['boards'])} ({q[r['learner']]['full_boards']}) | {len(r['errors'])} | {r['failed']} | "
                 f"{rc} | ${r['cost_usd']:.4f} | {r['wall_s']} s |")
    errs = [f"- {r['learner']}: {e}" for r in results for e in r["errors"]]
    if errs:
        L += ["", "Errors:"] + errs

    L += ["", "## Learning signal (simulation)", "",
          "Share of the learner's own cards (no wildcard) on interests the traveller likes / dislikes, first vs last board; "
          "mean fit estimate on liked vs disliked cards at the last board; mean θ of liked vs disliked interests at the end.", "",
          "| learner | board 1 liked / disliked | last board liked / disliked | last p liked / disliked | θ liked / disliked |",
          "|---|---|---|---|---|"]
    likes = [k for k, v in TASTES.items() if v > 0]
    dislikes = [k for k, v in TASTES.items() if v < 0]
    for r in results:
        if not r["boards"]:
            continue
        f, l = r["boards"][0]["signal"], r["boards"][-1]["signal"]
        th = lambda ks: round(float(np.mean([r["theta"].get(k, 0.0) for k in ks])), 2)  # noqa: E731
        p = f"{l['p_liked']} / {l['p_disliked']}" if l["p_liked"] is not None or l["p_disliked"] is not None else "– (no estimates)"
        L.append(f"| {r['learner']} | {f['liked']} / {f['disliked']} | {l['liked']} / {l['disliked']} | {p} | {th(likes)} / {th(dislikes)} |")

    L += ["", "## Mission checks (code)", "",
          "| learner | repeated after an answer (bug) | repeated, unanswered (allowed, #39) | near-duplicate titles | too-broad places | bad interest ids | cards with inferred ids | interests covered |",
          "|---|---|---|---|---|---|---|---|"]
    for name, x in q.items():
        L.append(f"| {name} | {len(x['after_answer'])} | {len(x['repeated_places']) - len(set(map(norm, x['after_answer'])))} | {len(x['near_dups'])} | {len(x['broad'])} | {x['bad_ids']} | {x['inferred']} | "
                 f"{len(x['coverage'])} / {len(results[0]['names'])} |")
    L += ["", "Card writing (DECISIONS #110): generic title = \"Explore / Visit / Discover … <place>\"; stock phrases in hooks "
          "(\"immerse yourself\", \"hidden gem\", \"!\"…); headline sight = the place is on the city's landmark list; cited = the "
          "card's angle cites a research source.", "",
          "| learner | cards | generic titles | stock phrases | at headline sights | cited a source |", "|---|---|---|---|---|---|"]
    for name, x in q.items():
        n = max(1, x["n_cards"])
        L.append(f"| {name} | {x['n_cards']} | {x['generic_titles']} ({x['generic_titles'] / n:.0%}) | {x['stock']} | "
                 f"{x['headline']} ({x['headline'] / n:.0%}) | {x['cited']} ({x['cited'] / n:.0%}) |")
    details = []
    for name, x in q.items():
        for p in x["after_answer"]:
            details.append(f"- {name}: **shown again after an answer**: {p}")
        for p, n in x["repeated_places"].items():
            details.append(f"- {name}: place shown {n}×: {p}")
        for a, b, ratio in x["near_dups"]:
            details.append(f"- {name}: near-duplicate titles ({ratio}): \"{a}\" / \"{b}\"")
        for p in x["broad"]:
            details.append(f"- {name}: too-broad place: {p}")
    L += [""] + (details or ["No repeats, near-duplicates or too-broad places."])
    across = Counter(norm(c["place"]) for r in results for b in r["boards"] for c in b["cards_full"])
    top = [(p, n) for p, n in across.most_common(12) if n > 1]
    L += ["", f"Across learners (each runs its own trip, so repeats here are expected): {len(across)} distinct places in "
          f"{sum(across.values())} cards. Most frequent: " + (", ".join(f"{p} ({n})" for p, n in top) or "none") + "."]
    drops = Counter()
    for r in results:
        for b in r["boards"]:
            drops.update(b["reasons"])
    L += ["", "Drop reasons over the whole run: " + (", ".join(f"{k} {v}" for k, v in drops.most_common()) or "none") + "."]
    missed = sorted({q for r in results for b in r["boards"] for q in b.get("not_found", [])})
    if missed:  # to tell an invented or vague place from a real one the geocoder missed (a hand review)
        L += ["", f"Places not found ({len(missed)} distinct): " + "; ".join(missed) + "."]

    calls: dict[str, dict] = defaultdict(lambda: {"n": 0, "pt": 0, "ct": 0, "rt": 0, "cost": 0.0, "lat": [], "failed": 0})
    for r in results:
        for k, d in r["calls"].items():
            for f in ("n", "pt", "ct", "cost", "failed"):
                calls[k][f] += d[f]
            calls[k]["rt"] += d.get("rt", 0)
            calls[k]["lat"] += d["lat"]
    L += ["", "## Calls by type", "", "| call | requests | failed | prompt tokens | output tokens (of which thinking) | latency mean / max | cost |",
          "|---|---|---|---|---|---|---|"]
    for k, d in sorted(calls.items()):
        lat = d["lat"] or [0.0]
        L.append(f"| {k} | {d['n']} | {d['failed']} | {d['pt']} | {d['ct']} ({d['rt']}) | {sum(lat) / len(lat):.1f} / {max(lat):.1f} s | ${d['cost']:.5f} |")

    L += ["", "## Every card (for the hand review)", "",
          "`role p% · title @ place [interests; * = matched by code] → answer` and the card's hook.", ""]
    for r in results:
        L.append(f"### {r['learner']}")
        for b in r["boards"]:
            retry = "" if not b["retry"] else f", retry asked {b['retry'].get('missing')}"
            L.append(f"- **{b['label']}** ({b['written']} written → {b['kept']} kept{retry}, ${b['cost_usd']:.4f}, {b['wall_s']} s)")
            for c in b["cards_full"]:
                p = f"{round(c['p'] * 100)}%" if c["p"] is not None else "–"
                tags = f"new: {c['new_tag']}" if c["role"] == "wildcard" else "; ".join(c["interests"])
                L.append(f"  - {c['role']} {p} · **{c['title']}** @ {c['place']} [{tags}]" + (f" → {c['answer']}" if c["answer"] else "")
                         + (f"<br>{c['hook']}" if c["hook"] else "") + (f"<br>*angle:* {c['angle']}" if c.get("angle") else ""))
            tm = b["learner_notes"].get("traveller_model")
            if tm:
                L.append(f"  - *learner reasoning:* {tm}")
        L.append("")
    if harvest_path:
        L += ["## Harvest", "", f"{sum(len(r['harvest']) for r in results)} full missions saved to `{harvest_path.relative_to(REPO)}` "
              "for review; promote with `--promote <file> --pick <idx...>`.", ""]
    L += ["## Findings (written by hand after reading the run)", "", "_To be written._", ""]
    return "\n".join(L)


def promote(path: Path, picks: list[int], city: str = "taipei", fixture: Path | None = None) -> list[str]:
    """Append the picked harvested templates to the mock bank; returns one line per pick (added / skipped: why)."""
    from app import config

    fixture = fixture or FIXTURES / f"mock_quests_{city}.json"
    bank = json.loads(fixture.read_text(encoding="utf-8"))
    city_cfg = config.load_city(city)
    harvest = json.loads(path.read_text(encoding="utf-8"))["templates"]
    out = []
    for i in picks:
        t = dict(harvest[i])
        why = promote_checks(t, bank, city_cfg)
        if why:
            out.append(f"{i} '{t['title']}': skipped, {why}")
            continue
        t.pop("_meta", None)
        bank["templates"].append(strip_cites(t))
        out.append(f"{i} '{t['title']}': added (theme {t['theme']})")
    fixture.write_text(json.dumps(bank, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    from learners import LEARNERS

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--learners", nargs="+", default=list(LEARNERS))
    ap.add_argument("--boards", type=int, default=4)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--anchor", default="Taipei 101")
    ap.add_argument("--harvest", type=int, default=10, help="full missions to save for the mock bank (0 = none)")
    ap.add_argument("--no-write", action="store_true", help="print only, do not write the report")
    ap.add_argument("--mock-ok", action="store_true", help="(tests only) allow LLM_MOCK=1; never writes the report")
    ap.add_argument("--harvest-dir", type=Path, default=HARVEST_DIR)
    ap.add_argument("--promote", type=Path, help="a harvest file to promote into the mock bank (no LLM calls)")
    ap.add_argument("--pick", type=int, nargs="*", default=[], help="with --promote: the harvest indices to add")
    ap.add_argument("--traveller", choices=sorted(TRAVELLERS), default="generic",
                    help="generic = the test seed (9 broad interests); specific = films, a game, books, architecture…")
    ap.add_argument("--model", help="the model that writes the quest cards, for this run only (LLM_CARD_MODEL); A/B tests")
    ap.add_argument("--mission-model", help="the model that writes the full missions (harvest), for this run only "
                                            "(LLM_MISSION_MODEL); A/B tests")
    ap.add_argument("--reasoning", choices=["low", "medium", "high", "none"],
                    help="thinking effort for models that think (LLM_REASONING_EFFORT), for this run only; A/B tests")
    ap.add_argument("--out", type=Path, default=REPORT, help="where to write the report")
    args = ap.parse_args(argv)
    if args.promote:
        for line in promote(args.promote, args.pick):
            print(line)
        return 0
    unknown = [n for n in args.learners if n not in LEARNERS]
    if unknown:
        print(f"Unknown learners: {unknown} (available: {sorted(LEARNERS)})")
        return 2
    if args.mock_ok:
        args.no_write = True
    seed_file, tastes = TRAVELLERS[args.traveller]
    TASTES.clear()
    TASTES.update(tastes)  # in place: the helpers' default argument is this dict
    if args.model:
        os.environ["LLM_CARD_MODEL"] = args.model
    if args.mission_model:
        os.environ["LLM_MISSION_MODEL"] = args.mission_model
    if args.reasoning:
        os.environ["LLM_REASONING_EFFORT"] = args.reasoning

    tmp = live_smoke.prepare_temp_state(real_usage=not args.mock_ok)
    from app import config
    from app.llm import budget_status

    config.get_settings.cache_clear()
    s = config.get_settings()
    if not args.mock_ok and (s.llm_mock or not s.has_key):
        print("Refusing: the live run needs LLM_MOCK=0 and OPENROUTER_API_KEY in backend/.env")
        return 2
    before = budget_status(s)
    if before["remaining_usd"] < s.live_min_remaining_usd:
        print(f"Refusing: ${before['remaining_usd']:.2f} left is below LIVE_MIN_REMAINING_USD (${s.live_min_remaining_usd:.2f})")
        return 2
    print(f"Live learner run: {len(args.learners)} learners x {args.boards} boards | cards {s.llm_card_model or s.llm_model} | GEO_MOCK={int(s.geo_mock)} | "
          f"budget left ${before['remaining_usd']:.4f}")

    per = -(-args.harvest // len(args.learners)) if args.harvest > 0 else 0  # spread the harvest over the learners
    results, prev = [], tmp
    places: set[str] = set()
    themes: set[str] = set()
    left = args.harvest
    for name in args.learners:
        print(f"- {name}")
        res, prev = run_learner(name, args.boards, args.seed, args.anchor, prev, not args.mock_ok, min(per, left), places, themes,
                                seed_file)
        left -= len(res["harvest"])
        results.append(res)

    harvest_path = None
    harvest = [t for r in results for t in r["harvest"]]
    if harvest:
        args.harvest_dir.mkdir(parents=True, exist_ok=True)
        harvest_path = args.harvest_dir / f"{s.city}-{time.strftime('%Y%m%d-%H%M')}.json"
        harvest_path.write_text(json.dumps({"city": s.city, "templates": harvest}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"harvest: {len(harvest)} missions -> {harvest_path}")
    if not args.mock_ok:
        print(f"geocode cache: {live_smoke.keep_geo_cache(prev)} new entries kept in data/geo_cache.json")
    config.get_settings.cache_clear()
    after = budget_status(config.get_settings())
    report = render(s, results, before, after, args.boards, harvest_path if harvest_path and harvest_path.is_relative_to(REPO) else None, args.seed, args.traveller)
    print("\n" + report)
    if not args.no_write:
        args.out.write_text(report, encoding="utf-8")
        print(f"written: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
