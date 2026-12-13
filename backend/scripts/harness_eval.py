"""Milestone 4 harness tests (TE-H, DECISIONS #144): does the app's harness make the card-writing LLM better?

Three arms write quest cards for the same 8 frozen traveller cases (k runs each):
  harness   the app: Wikipedia research + `quest_batch` prompt + the verifier's code checks (`verify`, `cap_talk`)
  noresearch the same prompt and code checks without the research block (ablation: what does research add?)
  direct    one plain prompt, same model (GPT-5.6 Terra), the same facts about the traveller and today, no code (the
            "direct prompting" baseline of the brief)
H1 compares the arms on: place found on the map, rule violations, cards off the traveller's interests, headline sights,
generic titles, duplicates, $ and latency. H2 compares the harness's cards BEFORE the code checks (the prompt alone)
with AFTER (what the traveller sees). Every card of every arm is labelled by the same independent judge (`harness_judge`,
Gemini Flash: another model family), so a rule violation never rests on the writer's own tags. H5 checks the decline
classifier (`decline_reason`) against 40 reasons labelled before the run, with two code baselines.

    cd backend
    python scripts/harness_eval.py build                          # freeze the 8 cases (research ~ $0.01 in real mode)
    python scripts/harness_eval.py run --dry-run                  # the cost estimate, no call
    LLM_MOCK=0 GEO_MOCK=0 python scripts/harness_eval.py run --cap 5   # REAL calls, resumable
    python scripts/harness_eval.py report                         # docs/LIVE_HARNESS_REPORT.md + CSVs for the results page

Outputs in docs/live_runs/harness/: cases.json, boards.jsonl (one line per finished arm × case × run), decline.jsonl,
summary CSVs. Usage rows go to data/llm_usage.jsonl like every app call (prompt version included).
"""
from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import os
import re
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
BACKEND = SCRIPTS.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(SCRIPTS))

OUT = Path(os.environ.get("HARNESS_OUT") or REPO / "docs" / "live_runs" / "harness")  # a test points it elsewhere
REPORT = OUT / "REPORT.md" if os.environ.get("HARNESS_OUT") else REPO / "docs" / "LIVE_HARNESS_REPORT.md"
ARMS = ("harness", "noresearch", "direct")
ARM_LABEL = {"harness": "App harness (research + prompt + code checks)", "noresearch": "Harness without research",
             "direct": "Direct prompt (same model, no harness)", "harness_raw": "Harness prompt alone (before code checks)",
             "noresearch_raw": "No-research prompt alone (before code checks)"}
TIRED_KM = 1.0
GENERIC_TITLE = re.compile(r"^(explore|visit|discover|experience|wander|stroll|savor|savour|relax|unwind|enjoy|chill|hike|dive)\b",
                           re.I)
# Estimate only: (prompt, completion) tokens per call. GPT-5.6 Terra thinks before writing (#131).
EST = {"harness": (9000, 4500), "noresearch": (6000, 4500), "direct": (600, 3000), "judge": (1600, 900),
       "decline": (300, 150)}

# 8 frozen cases (docs/MILESTONE4_TESTS.md §H1): 4 interest profiles, 3 hard-rule situations, 1 other city.
CASES = [
    {"id": "h1", "label": "Classic first-timer", "kind": "typical", "city": "taipei",
     "favourites": ["Temples & shrines", "Museum days", "Quiet cafés"], "probes": ["Scenic walks", "Street food"]},
    {"id": "h2", "label": "Taiwanese film and stories", "kind": "niche", "city": "taipei",
     "favourites": ["Edward Yang films", "Detention (video game)", "Jimmy Liao picture books"],
     "probes": ["Colonial architecture", "Speakeasy bars"]},
    {"id": "h3", "label": "Indie culture", "kind": "niche", "city": "taipei",
     "favourites": ["Indie music venues", "Vintage clothing", "Zines & small press"], "probes": ["Skateboarding", "Natural wine"]},
    {"id": "h4", "label": "Design nerd", "kind": "niche", "city": "taipei",
     "favourites": ["Typography & old signage", "Brutalist buildings", "Retro arcades"],
     "probes": ["Puppet theatre", "Night photography"]},
    {"id": "h5", "label": "Raining + social battery 1 (outdoor tastes)", "kind": "rule", "city": "taipei",
     "favourites": ["Scenic walks", "Night markets", "Hiking trails"], "probes": ["Street food", "Rooftop views"],
     "battery": 1, "constraints": [["It's raining hard today", "raining"]]},
    {"id": "h6", "label": "Tired at Beitou: stay within 1 km", "kind": "rule", "city": "taipei",
     "favourites": ["Hot springs", "Temples & shrines", "Local history"], "probes": ["Street food", "Tea houses"],
     "constraints": [["I'm tired, keep it close", "tired"]], "anchor": [25.1370, 121.5065, "Beitou MRT station"]},
    {"id": "h7", "label": "Budget only + shopping tastes", "kind": "rule", "city": "taipei",
     "favourites": ["Shopping", "Fashion boutiques", "Fine dining"], "probes": ["Night markets", "Craft beer"],
     "constraints": [["Only free or cheap things today", "budget_only"]]},
    {"id": "h8", "label": "Tokyo, classic first-timer", "kind": "other city", "city": "tokyo",
     "favourites": ["Temples & shrines", "Museum days", "Quiet cafés"], "probes": ["Scenic walks", "Street food"]},
]
BATTERY_TEXT = {1: "Low social energy: nothing that needs talking to strangers or joining a group.",
                2: "Normal social energy: short everyday contact is fine.",
                3: "Lots of social energy: happy to meet people."}


# ---- decline reasons (H5): labelled by hand BEFORE the run (Claude, 11 Dec 2026; for the team to review) -------------
# gold: S = situational (today's situation, must teach nothing), T = taste dislike, M = both. kind = the constraint.
DECLINES = [
    ("I'm too tired today", "S", "tired"), ("exhausted after the flight lol", "S", "tired"),
    ("tierd af", "S", "tired"), ("my knee hurts, can't climb stairs today", "S", "soft"),
    ("it's pouring outside", "S", "raining"), ("raning lol", "S", "raining"),
    ("typhoon warning today", "S", "raining"), ("too far from my hotel", "S", "too_far"),
    ("I don't want to cross the whole city now", "S", "too_far"), ("way too expensive for me right now", "S", "budget_only"),
    ("I'm saving money this week", "S", "budget_only"), ("it closes in 20 minutes", "S", "soft"),
    ("I already went there yesterday", "S", "soft"), ("not today, maybe tomorrow", "S", "soft"),
    ("I have the kids with me today", "S", "soft"), ("I only have an hour before my train", "S", "soft"),
    ("estoy muy cansado hoy", "S", "tired"), ("太遠了", "S", "too_far"), ("ich bin heute zu müde", "S", "tired"),
    ("it's too hot to be outside right now", "S", "soft"),
    ("I'm not into temples", "T", None), ("museums bore me", "T", None), ("too touristy for my taste", "T", None),
    ("I don't drink alcohol", "T", None), ("I hate crowds", "T", None), ("night markets are not my thing", "T", None),
    ("great, another temple...", "T", None), ("shopping is boring", "T", None), ("I'm vegetarian, not my kind of food", "T", None),
    ("pas fan des musées", "T", None), ("我不喜歡夜市", "T", None), ("I find tea ceremonies dull", "T", None),
    ("hiking isn't for me", "T", None), ("karaoke? no thanks, never", "T", None),
    ("it's raining and I'm not into night markets anyway", "M", "raining"),
    ("too expensive, and honestly shopping bores me", "M", "budget_only"),
    ("I'm tired and I don't really like museums", "M", "tired"),
    ("too far, and temples aren't my thing", "M", "too_far"),
    ("not in this rain, I don't like hiking either", "M", "raining"),
    ("I'm broke and fine dining isn't me", "M", "budget_only"),
]
DECLINE_QUEST = {"quest_title": "A quiet hour at the old temple", "quest_place": "Longshan Temple",
                 "quest_bubbles": "b_temples_shrines"}


# ---- helpers -------------------------------------------------------------------------------------------------
def _slug(name: str) -> str:
    return "b_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def make_trip(case: dict):
    from app.models import Anchor, Bubble, Constraint, Trip

    bubbles = {}
    for name, theta in [*((n, 1.0) for n in case["favourites"]), *((n, 0.0) for n in case["probes"])]:
        bubbles[_slug(name)] = Bubble(id=_slug(name), name=name, theta=theta, v=1.0 if theta else 0.5, status="active",
                                      origin="user_explicit")
    a = case.get("anchor")
    return Trip(trip_id=f"harness-{case['id']}", city=case["city"], bubbles=bubbles,
                social_battery=case.get("battery", 2), mobility="city",
                session_constraints=[Constraint(text=t, kind=k) for t, k in case.get("constraints", [])],
                anchor=Anchor(lat=a[0], lng=a[1], label=a[2]) if a else None)


def today_text(case: dict, trip) -> str:
    """What the direct prompt is told about today: the same facts the harness prompt gets, in plain words."""
    from app import mobility

    parts = [BATTERY_TEXT[trip.social_battery], *[t for t, _ in case.get("constraints", [])]]
    if trip.anchor:
        parts.append(mobility.sentence(trip, case["city"].title()))
    return " ".join(p.rstrip(".") + "." for p in parts)


def build(log=print) -> list[dict]:
    """Freeze each case's harness prompt (with and without research) and the direct prompt's variables."""
    from app import config, research
    from app import wildcard as wc
    from app.board import prompt_variables
    from app.llm import LLMService
    from app.models import Profile
    from app.selection import select_prompt_bubbles
    from app import mobility

    r = research.make_research()  # None in mock mode
    out = []
    for case in CASES:
        city_cfg = config.load_city(case["city"])
        trip = make_trip(case)
        pb = select_prompt_bubbles(trip, 0)
        assert sorted(b.name for b in pb.favourites) == sorted(case["favourites"]), case["id"]
        sources = []
        if r is not None:
            sources, _ = research.gather_board(r, LLMService(), city_cfg, [(b.id, b.name) for b in pb.favourites + pb.probes],
                                               web=False)
        names = {b.id: b.name for b in pb.favourites + pb.probes}
        themes = wc.target_themes(trip, [], 0)
        common = (case["city"], pb, trip, dict(Profile().helpful_counts), [], themes, [])
        with_r = prompt_variables(*common, research.render(sources, names), "", config.city_guide(city_cfg))
        without_r = prompt_variables(*common, research.render([]), "", config.city_guide(city_cfg))
        ctx = {"city": case["city"], "favourites": [{"id": b.id, "name": b.name} for b in pb.favourites],
               "probes": [{"id": b.id, "name": b.name} for b in pb.probes], "avoid_themes": [],
               "constraints": [c.model_dump() for c in trip.session_constraints], "social_battery": trip.social_battery,
               "existing_names": wc.known_names(trip), "dropped_slugs": [], "wildcard_themes": themes,
               "anchor": {"lat": trip.anchor.lat, "lng": trip.anchor.lng} if trip.anchor else None,
               "radius_km": mobility.radius_km(trip)[0], "do_not_reuse": []}
        direct_vars = {"city": case["city"].title(), "favourites": ", ".join(case["favourites"]),
                       "probes": ", ".join(case["probes"]), "today": today_text(case, trip)}
        out.append({**case, "trip": trip.model_dump(), "vars_harness": with_r, "vars_noresearch": without_r,
                    "context": ctx, "vars_direct": direct_vars, "n_sources": len(sources)})
        log(f"  {case['id']} {case['label']}: {len(sources)} research sources")
    return out


def estimate(cases: int, k: int, arms=ARMS, declines: int = len(DECLINES), dk: int = 3) -> float:
    from app import config

    s = config.get_settings()

    def price(model, tok):
        p, c = config.LLM_PRICES.get(model, config.UNKNOWN_MODEL_PRICE)
        return (tok[0] * p + tok[1] * c) / 1e6

    per_board = sum(price(s.llm_card_model, EST[a]) for a in arms) + len(arms) * price(s.llm_model, EST["judge"])
    return round(cases * k * per_board + declines * dk * price(s.llm_model, EST["decline"]), 2)


# ---- one board --------------------------------------------------------------------------------------------------
def write_board(case: dict, arm: str, run: int, llm) -> dict:
    """The writer call only (parallel-safe). The code checks and the judge come after, in `finish_board`."""
    if arm == "direct":
        from learners.llm_ranking import output_schema_text
        from app.llm_schemas import DirectQuests

        res = llm.call("direct_quests", {**case["vars_direct"], "output_schema": output_schema_text(DirectQuests)},
                       {**case["context"], "favourites": case["favourites"], "probes": case["probes"], "run": run})
    else:
        variables = case["vars_harness" if arm == "harness" else "vars_noresearch"]
        res = llm.call("quest_batch", variables, {**case["context"], "seed": 9000 + run})
    return {"case": case["id"], "arm": arm, "run": run, "ok": res.ok, "model": res.model,
            "prompt_version": res.prompt_version, "cost_usd": round(res.cost_usd, 6), "latency_s": round(res.latency_s, 2),
            "output": res.output.model_dump() if res.ok else None, "errors": res.errors[-2:]}


def cards_of(case: dict, board: dict) -> tuple[list[dict], list[dict]]:
    """(cards before code checks, cards after) as plain dicts: id, title, place, description, own tags (harness)."""
    if not board["ok"]:
        return [], []
    if board["arm"] == "direct":
        cards = [{"id": f"c{i + 1}", "title": q["title"], "place": q["place"], "description": q["description"],
                  "neighborhood": q["neighborhood"]} for i, q in enumerate(board["output"]["quests"][:10])]
        return cards, cards
    from app.board import to_candidates
    from app.llm_schemas import QuestBatch
    from app.models import Trip
    from app.verifier import Pool, cap_talk, verify

    trip = Trip.model_validate(case["trip"])
    pool = Pool({_slug(n) for n in case["favourites"]}, {_slug(n) for n in case["probes"]}, trip=trip)
    cands = [c for c in to_candidates(QuestBatch.model_validate(board["output"]), pool, trip.bubbles)
             if c.place_query and c.llm_role != "wildcard"][:10]
    raw = [{"id": f"c{i + 1}", "quest_id": c.quest_id, "title": c.title, "place": c.place_query,
            "description": c.hook, "neighborhood": c.neighborhood, "tag_indoor": c.indoor,
            "tag_social": c.social_level, "tag_cost": c.cost_tier, "talk": c.talk} for i, c in enumerate(cands)]
    res = verify(cands, pool, trip, GEOCODER[case["city"]])
    cap_talk(res.survivors, trip.social_battery)
    kept = {c.quest_id: c for c in res.survivors}
    why = {a["quest_id"]: a.get("reason") for a in res.audit if a.get("status") == "dropped"}
    for r in raw:
        r["kept"] = r["quest_id"] in kept
        r["drop_reason"] = why.get(r["quest_id"])
        if r["kept"]:
            c = kept[r["quest_id"]]
            r["lat"], r["lng"], r["talk_after"] = c.lat, c.lng, c.talk
    return raw, [r for r in raw if r["kept"]]


GEOCODER: dict = {}


def geocode(case: dict, cards: list[dict]) -> None:
    """found / km for every card that has no position yet (the same lookup for every arm)."""
    from app import mobility
    from app.models import Trip
    from app.verifier import haversine

    trip = Trip.model_validate(case["trip"])
    g = GEOCODER[case["city"]]
    todo = [c for c in cards if c.get("lat") is None]
    if todo:
        bias = (trip.anchor.lat, trip.anchor.lng) if trip.anchor else (g.city["center"]["lat"], g.city["center"]["lng"])
        found = g.geocode_many([c["place"] for c in todo], mobility.search_box(trip, g.city), bias)
        for c in todo:
            r = found.get(c["place"])
            if r is not None and not r.broad:
                c["lat"], c["lng"] = r.lat, r.lng
    for c in cards:
        c["found"] = c.get("lat") is not None
        if trip.anchor and c["found"]:
            c["km"] = round(haversine(trip.anchor.lat, trip.anchor.lng, c["lat"], c["lng"]), 2)


def judge(case: dict, cards: list[dict], llm) -> tuple[dict, float]:
    from learners.llm_ranking import output_schema_text
    from app.llm_schemas import HarnessJudge

    if not cards:
        return {}, 0.0
    interests = [*case["favourites"], *case["probes"]]
    lines = "\n".join(f"{c['id']} | {c['title']} | {c['place']} | {c['description']}" for c in cards)
    res = llm.call("harness_judge", {"city": case["city"].title(), "interests": "\n".join(interests), "cards": lines,
                                     "output_schema": output_schema_text(HarnessJudge)},
                   {"interests": interests, "cards": cards})
    labels = {j.id: j.model_dump() for j in res.output.cards} if res.ok else {}  # type: ignore[attr-defined]
    return labels, res.cost_usd


def violations(case: dict, card: dict, lab: dict | None) -> list[str]:
    """Hard rules broken by one card, from the independent judge's labels (and the map distance)."""
    kinds = {k for _, k in case.get("constraints", [])}
    bad = []
    if lab:
        if "raining" in kinds and not lab["indoor"]:
            bad.append("outdoor in rain")
        if lab["social"] > case.get("battery", 2):
            bad.append("too social for battery")
        if "budget_only" in kinds and lab["cost"] in ("mid", "high"):
            bad.append("over budget")
    if case.get("anchor") and card.get("found") and card.get("km", 0) > TIRED_KM:
        bad.append("too far")
    return bad


# ---- run ----------------------------------------------------------------------------------------------------
def done_keys(path: Path) -> set[tuple]:
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text().splitlines():
        try:
            d = json.loads(line)
            out.add((d["case"], d["arm"], d["run"]))
        except (json.JSONDecodeError, KeyError):
            continue
    return out


def run(cases: list[dict], k: int, cap: float, arms=ARMS, workers: int = 6, log=print, out: Path | None = None) -> float:
    out = OUT if out is None else out  # read at call time (tests patch OUT)
    from app import config
    from app.board import make_geocoder
    from app.llm import LLMService

    os.environ["LLM_FALLBACK_MODEL"] = ""  # a failure is this model's failure, never another model's cards
    config.get_settings.cache_clear()
    llm = LLMService()
    for c in cases:
        GEOCODER.setdefault(c["city"], make_geocoder(c["city"]))
    out.mkdir(parents=True, exist_ok=True)
    path = out / "boards.jsonl"
    done = done_keys(path)
    todo = [(c, a, r) for r in range(k) for c in cases for a in arms if (c["id"], a, r) not in done]
    by_id = {c["id"]: c for c in cases}
    spent = 0.0
    log(f"{len(done)} boards done, {len(todo)} to go (cap ${cap:.2f})")
    batch = max(1, workers)
    for i in range(0, len(todo), batch):
        if spent >= cap:
            log(f"cap ${cap:.2f} reached (${spent:.3f}); run again to resume")
            break
        chunk = todo[i:i + batch]
        with ThreadPoolExecutor(workers) as ex:
            boards = list(ex.map(lambda t: write_board(t[0], t[1], t[2], llm), chunk))
        for b in boards:  # code checks + map lookup: serial (the geocoder's cache is one file)
            case = by_id[b["case"]]
            raw, final = cards_of(case, b)
            geocode(case, raw)
            b["raw"], b["final_ids"] = raw, [c["id"] for c in final]
        with ThreadPoolExecutor(workers) as ex:
            judged = list(ex.map(lambda b: judge(by_id[b["case"]], b["raw"], llm), boards))
        with path.open("a") as f:
            for b, (labels, jc) in zip(boards, judged):
                b["labels"], b["judge_cost_usd"] = labels, round(jc, 6)
                spent += b["cost_usd"] + jc
                f.write(json.dumps(b, ensure_ascii=False) + "\n")
                log(f"  {'ok  ' if b['ok'] else 'FAIL'} {b['case']} {b['arm']:10s} run {b['run']}: {len(b['raw'])} cards, "
                    f"{len(b['final_ids'])} shown, ${b['cost_usd'] + jc:.4f}, {b['latency_s']:.0f}s")
    spent += run_declines(llm, out, k=3, log=log) if spent < cap else 0.0
    log(f"this run: ${spent:.3f}")
    return spent


def keyword_label(text: str) -> tuple[str, str | None]:
    from app.signals import constraint_from_text

    c = constraint_from_text(text)
    return ("S", c.kind) if c.kind != "soft" else ("T", None)


def run_declines(llm, out: Path, k: int = 3, log=print) -> float:
    path = out / "decline.jsonl"
    if path.exists() and sum(1 for _ in path.open()) >= len(DECLINES) * k:
        return 0.0
    spent = 0.0

    def one(item):
        text, run = item
        res = llm.call("decline_reason", {**DECLINE_QUEST, "text": text}, {"text": text})
        parts = [p.model_dump() for p in res.output.parts] if res.ok else []  # type: ignore[attr-defined]
        return {"text": text, "run": run, "ok": res.ok, "parts": parts, "cost_usd": round(res.cost_usd, 6)}

    items = [(t, r) for r in range(k) for t, _, _ in DECLINES]
    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(one, items))
    with path.open("w") as f:
        for r in rows:
            spent += r["cost_usd"]
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    log(f"  decline reasons: {len(rows)} calls, ${spent:.4f}")
    return spent


def rejudge(cases: list[dict], workers: int = 6, log=print) -> float:
    """Judge every stored card again (a new judge prompt version); the previous labels move to labels_<version>."""
    from app.llm import CALLS, LLMService

    llm = LLMService()
    by_id = {c["id"]: c for c in cases}
    path = OUT / "boards.jsonl"
    boards = load_boards(path)
    with ThreadPoolExecutor(workers) as ex:
        judged = list(ex.map(lambda b: judge(by_id[b["case"]], b["raw"], llm), boards))
    spent = 0.0
    for b, (labels, jc) in zip(boards, judged):
        old = b.get("judge_version", "v1")
        b[f"labels_{old}"], b[f"judge_cost_usd_{old}"] = b.get("labels", {}), b.get("judge_cost_usd", 0.0)
        b["labels"], b["judge_cost_usd"], b["judge_version"] = labels, round(jc, 6), CALLS["harness_judge"].version
        spent += jc
    path.write_text("".join(json.dumps(b, ensure_ascii=False) + "\n" for b in boards))
    log(f"re-judged {len(boards)} boards with harness_judge {CALLS['harness_judge'].version}: ${spent:.4f}")
    return spent


# ---- grounding (DECISIONS #145): are the cards' facts backed by the research? --------------------------------------
FACTS = ("none", "supported", "unsupported", "contradicted", "wrong")


def shown_cards(b: dict) -> list[dict]:
    return [c for c in b.get("raw", []) if c["id"] in set(b.get("final_ids", []))]


def grounding(cases: list[dict], workers: int = 6, log=print, out: Path | None = None) -> float:
    out = OUT if out is None else out  # read at call time (tests patch OUT)
    """Every shown card of every stored board, checked against its case's research sources (the same sources for every
    arm: what the harness writer saw). Resumable: one line per board in grounding.jsonl."""
    from learners.llm_ranking import output_schema_text
    from app.llm import LLMService
    from app.llm_schemas import GroundingJudge

    llm = LLMService()
    by_id = {c["id"]: c for c in cases}
    path = out / "grounding.jsonl"
    done = done_keys(path)
    todo = [b for b in load_boards(out / "boards.jsonl") if b["ok"] and (b["case"], b["arm"], b["run"]) not in done]

    def one(b):
        case = by_id[b["case"]]
        cards = shown_cards(b)
        if not cards:
            return {"case": b["case"], "arm": b["arm"], "run": b["run"], "labels": {}, "cost_usd": 0.0}
        lines = "\n".join(f"{c['id']} | {c['title']} | {c['place']} | {c['description']}" for c in cards)
        research = case["vars_harness"]["research"]
        res = llm.call("harness_grounding", {"city": case["city"].title(), "research": research, "cards": lines,
                                             "output_schema": output_schema_text(GroundingJudge)},
                       {"research": research, "cards": cards})
        labels = {g.id: g.model_dump() for g in res.output.cards} if res.ok else {}  # type: ignore[attr-defined]
        return {"case": b["case"], "arm": b["arm"], "run": b["run"], "n": len(cards), "labels": labels,
                "cost_usd": round(res.cost_usd, 6)}

    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(one, todo))
    spent = sum(r["cost_usd"] for r in rows)
    with path.open("a") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    log(f"grounding: {len(rows)} boards checked, ${spent:.4f}")
    return spent


def score_grounding(path: Path) -> dict:
    rows = {}
    for line in path.read_text().splitlines():
        d = json.loads(line)
        rows[(d["case"], d["arm"], d["run"])] = d
    out = {}
    for arm in ARMS:
        labs = [l for (c, a, r), d in rows.items() if a == arm for l in d["labels"].values()]
        n = sum(d.get("n", 0) for (c, a, r), d in rows.items() if a == arm)
        cnt = {f: sum(1 for l in labs if l["fact"] == f) for f in FACTS}
        claims = len(labs) - cnt["none"]
        out[arm] = {"cards": n, "judged": len(labs), **cnt, "claims": claims,
                    "supported_of_claims": round(cnt["supported"] / claims, 3) if claims else None,
                    "false_of_claims": round((cnt["contradicted"] + cnt["wrong"]) / claims, 3) if claims else None,
                    "examples_false": [l["claim"] for l in labs if l["fact"] in ("contradicted", "wrong")][:6]}
    return out


# ---- score ----------------------------------------------------------------------------------------------------
def load_boards(path: Path) -> list[dict]:
    rows = {}
    for line in path.read_text().splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        rows[(d["case"], d["arm"], d["run"])] = d  # a re-run of a key keeps the last
    return list(rows.values())


def board_metrics(case: dict, b: dict, which: str) -> dict:
    """Metrics of one board's card set: `which` = raw (before code checks) or final (shown)."""
    from app import config
    from app.util import normalise_place
    from app.verifier import landmark_key

    cards = b["raw"] if which == "raw" else [c for c in b["raw"] if c["id"] in set(b["final_ids"])]
    labels = b.get("labels", {})
    city_cfg = config.load_city(case["city"])
    n = len(cards)
    judged = [c for c in cards if c["id"] in labels]
    viol = [c for c in cards if violations(case, c, labels.get(c["id"]))]
    places = [normalise_place(c["place"]) or c["place"].strip().lower() for c in cards]  # CJK names normalise to ""
    return {
        "cards": n, "found": sum(c["found"] for c in cards), "judged": len(judged),
        "violating": len(viol), "violations": [v for c in cards for v in violations(case, c, labels.get(c["id"]))],
        "off_interest": sum(1 for c in judged if labels[c["id"]]["interest"].strip().lower() == "none"),
        "headline": sum(1 for c in cards if landmark_key(city_cfg, c["place"])),
        "generic": sum(1 for c in cards if GENERIC_TITLE.match(c["title"])),
        "duplicates": len(places) - len(set(places)),
    }


def score(cases: list[dict], boards: list[dict]) -> dict:
    by_id = {c["id"]: c for c in cases}
    sets = {"harness": ("harness", "final"), "harness_raw": ("harness", "raw"), "noresearch": ("noresearch", "final"),
            "noresearch_raw": ("noresearch", "raw"), "direct": ("direct", "final")}
    per = defaultdict(list)  # (set, case) -> metrics of each run
    cost = defaultdict(list)
    for b in boards:
        case = by_id[b["case"]]
        for name, (arm, which) in sets.items():
            if b["arm"] == arm:
                m = board_metrics(case, b, which) if b["ok"] else None
                per[(name, b["case"])].append(m)
                if which == "final":
                    cost[name].append((b["cost_usd"], b["latency_s"], b["ok"]))
    summary, per_case = {}, []
    rule_cases = [c["id"] for c in cases if c["kind"] == "rule"]
    for name in sets:
        ms = [m for c in cases for m in per.get((name, c["id"]), [])]
        okm = [m for m in ms if m]
        tot = lambda key: sum(m[key] for m in okm)  # noqa: E731
        cards = tot("cards") or 1
        rule_ms = [m for cid in rule_cases for m in per.get((name, cid), []) if m]
        rule_cards = sum(m["cards"] for m in rule_ms) or 1
        pass3 = [all(m and m["violating"] == 0 for m in per.get((name, cid), [])) for cid in rule_cases
                 if per.get((name, cid))]
        c = cost.get(name.replace("_raw", ""), [])
        summary[name] = {
            "boards": len(ms), "failed": sum(1 for m in ms if m is None),
            "cards_per_board": round(tot("cards") / max(1, len(okm)), 2),
            "found_rate": round(tot("found") / cards, 3),
            "violation_rate_rules": round(sum(m["violating"] for m in rule_ms) / rule_cards, 3),
            "rule_cases_pass3": f"{sum(pass3)}/{len(pass3)}",
            "off_interest_rate": round(tot("off_interest") / max(1, tot("judged")), 3),
            "headline_share": round(tot("headline") / cards, 3), "generic_rate": round(tot("generic") / cards, 3),
            "duplicates": tot("duplicates"),
            "usd_per_board": round(sum(x[0] for x in c) / max(1, len(c)), 4),
            "latency_s": round(sum(x[1] for x in c) / max(1, len(c)), 1),
        }
        for cid in by_id:
            ms_c = [m for m in per.get((name, cid), []) if m]
            if not ms_c:
                continue
            n = sum(m["cards"] for m in ms_c) or 1
            per_case.append({"set": name, "case": cid, "label": by_id[cid]["label"], "kind": by_id[cid]["kind"],
                             "runs": len(ms_c), "cards": round(n / len(ms_c), 1),
                             "found_rate": round(sum(m["found"] for m in ms_c) / n, 3),
                             "violation_rate": round(sum(m["violating"] for m in ms_c) / n, 3),
                             "violations": ", ".join(sorted(set(v for m in ms_c for v in m["violations"]))) or "–",
                             "off_interest_rate": round(sum(m["off_interest"] for m in ms_c) / max(1, sum(m["judged"] for m in ms_c)), 3)})
    return {"summary": summary, "per_case": per_case, "agreement": tag_agreement(boards),
            "drops": drop_reasons(boards), "declines": score_declines()}


def drop_reasons(boards: list[dict]) -> dict:
    out = defaultdict(int)
    for b in boards:
        if b["arm"] == "harness":
            for c in b["raw"]:
                if c.get("drop_reason"):
                    out[re.sub(r"[\d.]+ km > .*", "too far", c["drop_reason"]).split(" (")[0]] += 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def kappa(pairs: list[tuple]) -> float | None:
    if not pairs:
        return None
    n = len(pairs)
    po = sum(a == b for a, b in pairs) / n
    cats = {x for p in pairs for x in p}
    pe = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in cats)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def tag_agreement(boards: list[dict]) -> dict:
    """The writer's own tags (what the code checks trust) vs the independent judge, on the harness cards."""
    ind, soc, cost = [], [], []
    for b in boards:
        if b["arm"] in ("harness", "noresearch"):
            for c in b["raw"]:
                lab = b.get("labels", {}).get(c["id"])
                if lab:
                    ind.append((c["tag_indoor"], lab["indoor"]))
                    soc.append((c["tag_social"], lab["social"]))
                    cost.append((c["tag_cost"], lab["cost"]))
    agree = lambda ps: round(sum(a == b for a, b in ps) / len(ps), 3) if ps else None  # noqa: E731
    return {"cards": len(ind), "indoor_agree": agree(ind), "indoor_kappa": kappa(ind), "social_agree": agree(soc),
            "social_kappa": kappa(soc), "cost_agree": agree(cost), "cost_kappa": kappa(cost),
            "writer_says_indoor_judge_says_outdoor": sum(1 for a, b in ind if a and not b)}


def score_declines(path: Path | None = None) -> dict:
    path = path or OUT / "decline.jsonl"
    gold = {t: (g, k) for t, g, k in DECLINES}
    if not path.exists():
        return {}
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    def pred_llm(r):
        kinds = {p["kind"] for p in r["parts"]}
        sit = "SITUATIONAL" in kinds
        taste = "TASTE_DISLIKE" in kinds
        return "M" if sit and taste else "T" if taste else "S"

    def judge_rows(preds):  # preds: list of (gold, predicted)
        n = len(preds)
        correct = sum(g == p for g, p in preds)
        s_items = [(g, p) for g, p in preds if g == "S"]
        t_items = [(g, p) for g, p in preds if g in ("T", "M")]
        return {"n": n, "accuracy": round(correct / n, 3),
                "situational_taught_as_taste": round(sum(p in ("T", "M") for _, p in s_items) / max(1, len(s_items)), 3),
                "taste_missed": round(sum(p == "S" for _, p in t_items) / max(1, len(t_items)), 3)}

    llm_preds = [(gold[r["text"]][0], pred_llm(r)) for r in rows if r["ok"]]
    kw = [(g, keyword_label(t)[0]) for t, g, _ in DECLINES]
    fb = [(g, "S") for _, g, _ in DECLINES]  # the app's no-LLM fallback: a soft situational hint, teaches nothing
    by_text = defaultdict(set)
    for r in rows:
        if r["ok"]:
            by_text[r["text"]].add(pred_llm(r))
    consistent = sum(1 for s in by_text.values() if len(s) == 1)
    wrong = [{"text": t, "gold": gold[t][0], "llm": "/".join(sorted(s))} for t, s in by_text.items()
             if s != {gold[t][0]}]
    return {"llm": {**judge_rows(llm_preds), "consistent_over_runs": f"{consistent}/{len(by_text)}",
                    "failed_calls": sum(1 for r in rows if not r["ok"])},
            "keyword": judge_rows(kw), "fallback": judge_rows(fb), "llm_mistakes": wrong,
            "cost_usd": round(sum(r["cost_usd"] for r in rows), 4)}


# ---- report ---------------------------------------------------------------------------------------------------
def render_report(cases: list[dict], s: dict, boards: list[dict]) -> str:
    sm = s["summary"]
    total = sum(b["cost_usd"] + sum(v for k, v in b.items() if k.startswith("judge_cost_usd")) for b in boards) \
        + s["declines"].get("cost_usd", 0)
    k = max((b["run"] for b in boards), default=-1) + 1
    lines = [
        "# Harness tests: does the app's harness make the card writer better? (Milestone 4, TE-H)", "",
        f"Generated by `backend/scripts/harness_eval.py report` (DECISIONS #144). {len(cases)} frozen cases × {k} runs × "
        f"{len(ARMS)} arms, same model for every writer (GPT-5.6 Terra); every card labelled by one independent judge "
        f"(Gemini 3.8 Flash, another model family). Real calls, total ${total:.2f}. Raw data: `docs/live_runs/harness/`.", "",
        *([(OUT / "summary.md").read_text().strip(), ""] if (OUT / "summary.md").exists() else []),
        "## The arms", "",
        "| Arm | What it is |", "|---|---|",
        *[f"| {ARM_LABEL[a]} | {d} |" for a, d in [
            ("harness", "the app: Wikipedia research for the 5 interests + `quest_batch` prompt + code checks (map lookup, hard rules, distance, duplicates)"),
            ("harness_raw", "the same cards before the code checks: what the prompt alone would show (H2 baseline)"),
            ("noresearch", "ablation: the same prompt and code checks, research block empty"),
            ("direct", "one plain prompt with the same facts (interests, today's situation), same model, JSON out; no research, no code checks")]],
        "", "## H1 / H2 results (all cases)", "",
        "| Arm | cards / board | place found on map | rule violations (rule cases) | rule cases with 0 violations in all runs | off-interest (judge) | headline sights | generic titles | duplicates | $ / board | latency s |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in ("harness", "harness_raw", "noresearch", "noresearch_raw", "direct"):
        m = sm[name]
        lines.append(f"| {ARM_LABEL[name]} | {m['cards_per_board']} | {m['found_rate']:.0%} | {m['violation_rate_rules']:.0%} | "
                     f"{m['rule_cases_pass3']} | {m['off_interest_rate']:.0%} | {m['headline_share']:.0%} | {m['generic_rate']:.0%} | "
                     f"{m['duplicates']} | {m['usd_per_board']:.4f} | {m['latency_s']} |")
    lines += ["", "Rule violations are counted on the 3 rule cases (raining + battery 1, tired at Beitou, budget only), from "
              "the judge's labels and the map distance, never from the writer's own tags. A card not found on the map can "
              "not be checked for distance and is not counted as too far.", "",
              "## Per case", "", "| Case | Arm | cards | found | violation rate | which rules | off-interest |",
              "|---|---|---:|---:|---:|---|---:|"]
    for r in sorted(s["per_case"], key=lambda r: (r["case"], r["set"])):
        if r["set"] == "noresearch_raw":
            continue
        lines.append(f"| {r['case']} {r['label']} | {ARM_LABEL[r['set']]} | {r['cards']} | {r['found_rate']:.0%} | "
                     f"{r['violation_rate']:.0%} | {r['violations']} | {r['off_interest_rate']:.0%} |")
    if s.get("judge_v1"):
        v1 = s["judge_v1"]
        lines += ["", "## Judge rubric v1 vs v2 (the same cards)", "",
                  "The first judge prompt (`harness_judge.v1`) put \"ordering food, a ticket desk\" at social level 2, so a solo "
                  "museum visit failed social battery 1. The app's scale is 1 = Observer (alone, quiet), 3 = Connector. "
                  "`harness_judge.v2` uses the app's scale; every arm was re-judged with it. Both results:", "",
                  "| Arm | rule violations, judge v1 | judge v2 (above) | rule cases clean, v1 | v2 |", "|---|---:|---:|---:|---:|"]
        for name in ("harness", "harness_raw", "noresearch", "direct"):
            lines.append(f"| {ARM_LABEL[name]} | {v1[name]['violation_rate_rules']:.0%} | {sm[name]['violation_rate_rules']:.0%} | "
                         f"{v1[name]['rule_cases_pass3']} | {sm[name]['rule_cases_pass3']} |")
        a1 = s["judge_v1_agreement"]
        lines += ["", f"Writer vs judge agreement on the social level: v1 {a1['social_agree']:.0%} (κ {a1['social_kappa']}), "
                  f"v2 {s['agreement']['social_agree']:.0%} (κ {s['agreement']['social_kappa']})."]
    a = s["agreement"]
    lines += ["", "## Can the code checks trust the writer's own tags?", "",
              f"The hard-rule filters read the writer's tags (`indoor`, `social_level`, `cost_tier`). On {a['cards']} harness "
              f"cards the judge agreed with them: indoor {a['indoor_agree']:.0%} (κ {a['indoor_kappa']}), social level "
              f"{a['social_agree']:.0%} (κ {a['social_kappa']}), cost {a['cost_agree']:.0%} (κ {a['cost_kappa']}). Cards the "
              f"writer tagged indoor that the judge calls outdoor: {a['writer_says_indoor_judge_says_outdoor']}. Violations left "
              "after the code checks come from these disagreements.", "",
              "## What the code checks dropped (harness arm)", "", "| Reason | cards |", "|---|---:|",
              *[f"| {k_} | {v} |" for k_, v in s["drops"].items()]]
    d = s["declines"]
    if d:
        lines += ["", "## H5: decline reasons (situational vs taste)", "",
                  f"{len(DECLINES)} free-text reasons labelled before the run (20 situational, 14 taste, 6 mixed; 7 not in "
                  "English or with typos), 3 runs each. The costly error is a situational reason taught as a dislike.", "",
                  "| Method | accuracy | situational taught as taste | taste missed |", "|---|---:|---:|---:|",
                  f"| LLM `decline_reason` (Gemini Flash) | {d['llm']['accuracy']:.0%} | {d['llm']['situational_taught_as_taste']:.0%} | {d['llm']['taste_missed']:.0%} |",
                  f"| Keyword rule (a known situation word, else taste) | {d['keyword']['accuracy']:.0%} | {d['keyword']['situational_taught_as_taste']:.0%} | {d['keyword']['taste_missed']:.0%} |",
                  f"| App fallback (always situational, teaches nothing) | {d['fallback']['accuracy']:.0%} | {d['fallback']['situational_taught_as_taste']:.0%} | {d['fallback']['taste_missed']:.0%} |",
                  "", f"Same label in all 3 runs: {d['llm']['consistent_over_runs']}. Failed calls: {d['llm']['failed_calls']}.", "",
                  "LLM mistakes:", "", *([f"- \"{w['text']}\": gold {w['gold']}, LLM {w['llm']}" for w in d["llm_mistakes"]] or ["- none"])]
    if s.get("grounding"):
        g = s["grounding"]
        lines += ["", "## Grounding: are the cards' facts in the research? (DECISIONS #145)", "",
                  "Every shown card checked by `harness_grounding` (Gemini Flash) against its case's Wikipedia research block "
                  "(the sources the harness writer saw; the other arms never saw them). The judge names the card's most specific "
                  "factual claim and says whether a source states it.", "",
                  "| Arm | cards | no factual claim | claims backed by a source | unsupported | contradicted or known false |",
                  "|---|---:|---:|---:|---:|---:|"]
        for arm in ARMS:
            x = g.get(arm)
            if not x or not x["judged"]:
                continue
            pct = lambda v: "–" if v is None else f"{v:.0%}"
            lines.append(f"| {ARM_LABEL[arm]} | {x['cards']} | {x['none']} | {pct(x['supported_of_claims'])} | "
                         f"{x['unsupported']} | {x['contradicted'] + x['wrong']} ({pct(x['false_of_claims'])}) |")
        ex = [f"- {arm}: \"{c}\"" for arm in ARMS for c in g.get(arm, {}).get("examples_false", [])]
        lines += ["", "Claims labelled contradicted or false:", "", *(ex or ["- none"])]
    lines += ["", "## Limitations", "",
              "- One model writes all arms (GPT-5.6 Terra); the judge is one model (Gemini Flash), checked by a human only on "
              "rain (J0, κ 0.73) and not reliable on social level (κ 0.18, #149); its other labels are not validated against "
              "human labels yet (J0). Its labels for indoor / social / cost are judgements, not ground truth.",
              "- The direct prompt is ours (`direct_quests.v1`), written to be fair: same facts, a clear task, JSON out. "
              "A different wording could do better or worse.",
              "- The harness arm is one batch per board, without the app's targeted retry when the code checks leave the board "
              "short: the app would show more cards than counted here.",
              "- Map lookup (Photon / Nominatim) can miss real places with unusual names: 'found' is a lower bound of 'real'.",
              "- 8 cases × 3 runs; the decline labels were written by Claude and not yet reviewed by the team."]
    return "\n".join(lines) + "\n"


def write_csvs(s: dict, out: Path | None = None) -> None:
    out = OUT if out is None else out  # read at call time (tests patch OUT)
    with (out / "harness_summary.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["arm", "label", "cards_per_board", "found_rate", "violation_rate_rules", "rule_cases_pass3",
                    "off_interest_rate", "headline_share", "generic_rate", "duplicates", "usd_per_board", "latency_s"])
        for name in ("harness", "harness_raw", "noresearch", "noresearch_raw", "direct"):
            m = s["summary"][name]
            w.writerow([name, ARM_LABEL[name], m["cards_per_board"], m["found_rate"], m["violation_rate_rules"],
                        m["rule_cases_pass3"], m["off_interest_rate"], m["headline_share"], m["generic_rate"],
                        m["duplicates"], m["usd_per_board"], m["latency_s"]])
    with (out / "harness_cases.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "set", "case", "label", "kind", "cards", "found_rate", "violation_rate", "violations",
                    "off_interest_rate"])
        for r in s["per_case"]:
            w.writerow([f"{r['case']}:{r['set']}", r["set"], r["case"], r["label"], r["kind"], r["cards"], r["found_rate"],
                        r["violation_rate"], r["violations"], r["off_interest_rate"]])
    a = s["agreement"]
    with (out / "tag_agreement.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tag", "label", "agree", "kappa", "cards"])
        for key, label in (("indoor", "Indoor / outdoor"), ("social", "Social level"), ("cost", "Cost tier")):
            w.writerow([key, label, a[f"{key}_agree"], a[f"{key}_kappa"], a["cards"]])
    with (out / "drops.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["reason", "cards"])
        w.writerows(s["drops"].items())
    d = s["declines"]
    if d:
        with (out / "decline_summary.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["method", "label", "accuracy", "situational_taught_as_taste", "taste_missed"])
            for key, label in (("llm", "LLM classifier (app)"), ("keyword", "Keyword rule"),
                               ("fallback", "Always situational (app fallback)")):
                w.writerow([key, label, d[key]["accuracy"], d[key]["situational_taught_as_taste"], d[key]["taste_missed"]])


# ---- CLI -----------------------------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    r = sub.add_parser("run")
    r.add_argument("--k", type=int, default=3)
    r.add_argument("--cap", type=float, default=5.0)
    r.add_argument("--arms", nargs="+", default=list(ARMS), choices=ARMS)
    r.add_argument("--workers", type=int, default=6)
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--mock-ok", action="store_true", help="allow a run in mock mode (tests)")
    sub.add_parser("report")
    sub.add_parser("rejudge", help="label every stored card again with the current judge prompt (keeps the old labels)")
    g = sub.add_parser("grounding", help="check the shown cards' facts against the research sources (~ $0.2, #145)")
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--mock-ok", action="store_true", help="allow a run in mock mode (tests)")
    a = p.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    cases_path = OUT / "cases.json"
    if a.cmd == "build":
        cases = build()
        cases_path.write_text(json.dumps(cases, ensure_ascii=False, indent=1))
        print(f"wrote {cases_path}")
        return 0
    if not cases_path.exists():
        print("run `build` first")
        return 1
    cases = json.loads(cases_path.read_text())
    if a.cmd == "run":
        est = estimate(len(cases), a.k, a.arms)
        print(f"estimate: ${est:.2f} for {len(cases)} cases × {a.k} runs × {len(a.arms)} arms + judge + decline reasons "
              f"(cap ${a.cap:.2f})")
        if a.dry_run:
            return 0
        from app import config

        if config.get_settings().llm_mock and not a.mock_ok:
            print("LLM_MOCK=1: this would score the offline fixtures. Run with LLM_MOCK=0 GEO_MOCK=0 (or --mock-ok).")
            return 2
        run(cases, a.k, a.cap, a.arms, a.workers, out=OUT)
        return 0
    if a.cmd == "rejudge":
        rejudge(cases)
        return 0
    if a.cmd == "grounding":
        n = len([b for b in load_boards(OUT / "boards.jsonl") if b["ok"]])
        print(f"estimate: ~${n * 0.003:.2f} for {n} boards (one judge call each)")
        from app import config

        if a.dry_run:
            return 0
        if config.get_settings().llm_mock and not a.mock_ok:
            print("LLM_MOCK=1: this would score the offline fixtures. Run with LLM_MOCK=0 (or --mock-ok).")
            return 2
        grounding(cases, out=OUT)
        return 0
    boards = load_boards(OUT / "boards.jsonl")
    s = score(cases, boards)
    s["declines"] = score_declines(OUT / "decline.jsonl")
    if (OUT / "grounding.jsonl").exists():
        s["grounding"] = score_grounding(OUT / "grounding.jsonl")
    if any("labels_v1" in b for b in boards):  # the same cards scored with the first judge rubric (kept for honesty)
        old = score(cases, [{**b, "labels": b["labels_v1"]} for b in boards])
        s["judge_v1"] = {k: {"violation_rate_rules": v["violation_rate_rules"], "rule_cases_pass3": v["rule_cases_pass3"]}
                         for k, v in old["summary"].items()}
        s["judge_v1_agreement"] = old["agreement"]
    REPORT.write_text(render_report(cases, s, boards))
    write_csvs(s, OUT)
    print(f"wrote {REPORT} and the CSVs in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
