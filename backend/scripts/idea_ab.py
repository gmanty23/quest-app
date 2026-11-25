"""Blind A/B of the model that finds the quest IDEAS (`quest_batch`, the card writer), rated by people (DECISIONS #130).

The mission A/B (`mission_ab.py`, #129) keeps the card fixed and changes only the full-mission writer. This one changes
the step before: given a traveller's interests (bubbles), which place and idea does each model come up with: a niche
find, a generic headline sight, a boring or a wrong one? Every model gets the same 5 travellers (3 favourites + 2 probes
each, broad to niche) with the same frozen prompt: the same Wikipedia research, city guide and wildcard themes. Each model
writes one `quest_batch` (12 cards); the 10 exploit + probe cards (wildcards are about NEW interests, so they are left
out) are checked by the app's verifier (map lookup, business rules) and shown to the raters under shuffled labels A-D.
The page reveals which model wrote each list once the rater has picked a favourite (the owner's choice, 26 Nov 2026).

    cd backend
    LLM_MOCK=0 python scripts/idea_ab.py build                  # freeze the 5 prompts (Wikipedia research, ~$0.01)
    LLM_MOCK=0 python scripts/idea_ab.py run --dry-run          # the cost estimate, no call
    LLM_MOCK=0 GEO_MOCK=0 python scripts/idea_ab.py run [--cap 3.0]   # REAL calls: 5 travellers x 4 models
    python scripts/idea_ab.py page                              # rate.html + data.json (published as an Artifact)
    python scripts/idea_ab.py score <ratings.csv | ratings.json>       # unblind, write docs/LIVE_IDEAS_REPORT.md

Outputs in docs/live_runs/idea_ab/: prompts.json (inputs), ideas.json (every model's cards + verifier verdicts, cost,
latency), key.json (label -> model). The models are called with no fallback model (a failure counts as failed, not as
someone else's cards) and with quest_batch's max_tokens raised for this run only (Claude used the app's 6 000 up, #112).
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
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parent
BACKEND = SCRIPTS.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(SCRIPTS))

from mission_ab import LABELS, MODELS, blind_key, wilson  # noqa: E402  (the same 4 models, labels and statistics)

OUT = REPO / "docs" / "live_runs" / "idea_ab"
REPORT = REPO / "docs" / "LIVE_IDEAS_REPORT.md"
CITY = "taipei"
MAX_TOKENS = 12000  # quest_batch's output cap for this run only (app: 6 000); thinking + 12 cards must fit for every model
EST_TOKENS = (10000, 8000)  # prompt, completion per call: for the estimate only (Claude used ~9-11k / 6-8k in #112)
# 5 travellers from broad to niche. Favourites = the 3 interests the model must serve; probes = 2 it should test.
TRAVELLERS = [
    {"id": "q1", "label": "Classic first-timer", "favourites": ["Temples & shrines", "Museum days", "Quiet cafés"],
     "probes": ["Scenic walks", "Street food"]},
    {"id": "q2", "label": "Taiwanese film and stories", "favourites": ["Edward Yang films", "Detention (video game)",
                                                                       "Jimmy Liao picture books"],
     "probes": ["Colonial architecture", "Speakeasy bars"]},
    {"id": "q3", "label": "Indie culture", "favourites": ["Indie music venues", "Vintage clothing", "Zines & small press"],
     "probes": ["Skateboarding", "Natural wine"]},
    {"id": "q4", "label": "Nature and slow travel", "favourites": ["Birdwatching", "Hot springs", "Tea farming"],
     "probes": ["Botany", "Old railways"]},
    {"id": "q5", "label": "Design nerd", "favourites": ["Typography & old signage", "Brutalist buildings", "Retro arcades"],
     "probes": ["Puppet theatre", "Night photography"]},
]
CRITERIA = {
    "original": "1 = the obvious tourist spots, 5 = finds I would never have thought of",
    "fit": "the ideas really connect to the interests (not a loose excuse to visit a sight)",
}
FIELDS = ["rater", "q_id", "label", *CRITERIA, "boring", "wrong", "favourite", "comment"]
GENERIC_TITLE = re.compile(r"^(explore|visit|discover|experience|wander|stroll|savor|savour|relax|unwind|enjoy|chill|hike|dive)\b",
                           re.I)


def _slug(name: str) -> str:
    return "b_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def make_trip(t: dict, city: str = CITY):
    """The traveller as the app holds it: favourites active with a high fit, probes active and untested, so
    `select_prompt_bubbles` puts exactly these 3 + 2 in the prompt."""
    from app.models import Bubble, Trip

    bubbles = {}
    for name, theta in [*((n, 1.0) for n in t["favourites"]), *((n, 0.0) for n in t["probes"])]:
        bubbles[_slug(name)] = Bubble(id=_slug(name), name=name, theta=theta, v=1.0 if theta else 0.5, status="active",
                                      origin="user_explicit")
    return Trip(trip_id=f"idea-ab-{t['id']}", city=city, bubbles=bubbles, social_battery=2, mobility="city")


# ---- build: freeze each traveller's prompt -----------------------------------------------------------
def build_prompts(travellers: list[dict] = TRAVELLERS, city: str = CITY) -> list[dict]:
    from app import config, research
    from app import wildcard as wc
    from app.board import prompt_variables
    from app.llm import LLMService
    from app.models import Profile
    from app.selection import select_prompt_bubbles

    city_cfg = config.load_city(city)
    r = research.make_research()  # None in mock mode (no network)
    out = []
    for t in travellers:
        trip = make_trip(t, city)
        pb = select_prompt_bubbles(trip, 0)
        assert sorted(b.name for b in pb.favourites) == sorted(t["favourites"]) and sorted(b.name for b in pb.probes) == sorted(t["probes"])
        sources = []
        if r is not None:
            sources, _ = research.gather_board(r, LLMService(), city_cfg, [(b.id, b.name) for b in pb.favourites + pb.probes],
                                               web=False)
        themes = wc.target_themes(trip, [], 0)
        variables = prompt_variables(city, pb, trip, dict(Profile().helpful_counts), [], themes, [],
                                     research.render(sources, {b.id: b.name for b in pb.favourites + pb.probes}), "",
                                     config.city_guide(city_cfg))
        ctx = {"city": city, "favourites": [{"id": b.id, "name": b.name} for b in pb.favourites],
               "probes": [{"id": b.id, "name": b.name} for b in pb.probes], "avoid_themes": [], "constraints": [],
               "social_battery": trip.social_battery, "existing_names": wc.known_names(trip), "dropped_slugs": [],
               "wildcard_themes": themes, "anchor": None, "radius_km": None, "seed": 7000, "do_not_reuse": []}
        out.append({**t, "trip": trip.model_dump(), "variables": variables, "context": ctx,
                    "sources": [dataclasses.asdict(s) for s in sources]})
    return out


# ---- run: every model writes ideas for every traveller -----------------------------------------------
def estimate(n: int, models: list[str]) -> dict[str, float]:
    from app import config

    out = {}
    for m in models:
        p, c = config.LLM_PRICES.get(m, config.UNKNOWN_MODEL_PRICE)
        out[m] = round(n * (EST_TOKENS[0] * p + EST_TOKENS[1] * c) / 1e6, 4)
    return out


def idea_rows(q: dict, output, geocoder, city_cfg: dict) -> list[dict]:
    """The model's exploit + probe cards, each with the interests it serves, whether it cites a source, whether it is at a
    headline sight of the city file and the verifier's verdict (kept / dropped + why)."""
    from app.board import to_candidates
    from app.models import Trip
    from app.verifier import Pool, landmark_key, verify

    trip = Trip.model_validate(q["trip"])
    names = {b.id: b.name for b in trip.bubbles.values()}
    pool = Pool({_slug(n) for n in q["favourites"]}, {_slug(n) for n in q["probes"]}, trip=trip)
    pairs = [(rq, c) for rq, c in zip(output.quests, to_candidates(output, pool, trip.bubbles))  # 1:1, same order
             if c.place_query and c.llm_role != "wildcard"]
    verdict = {a["quest_id"]: a for a in verify([c for _, c in pairs], pool, trip, geocoder).audit}
    src_ids = {s["id"] for s in q["sources"]}
    rows = []
    for rq, c in pairs:
        a = verdict.get(c.quest_id) or {}
        place = a.get("osm_name") or c.place_query
        rows.append({
            "role": c.llm_role, "title": c.title, "place": c.place_query, "found_as": a.get("osm_name"),
            "neighborhood": c.neighborhood, "hook": c.hook, "angle": c.angle,
            "interests": [names.get(b, b) for b in c.bubble_ids],
            "kept": a.get("status") != "dropped", "reason": a.get("reason") if a.get("status") == "dropped" else None,
            "headline": bool(landmark_key(city_cfg, c.place_query) or landmark_key(city_cfg, place or "")),
            "generic_title": bool(GENERIC_TITLE.match(c.title)),
            "cites": bool({i.strip("[] ") for i in rq.source_ids} & src_ids),
        })
    return rows


def write_ideas(prompts: list[dict], models: list[str], cap: float, llm_for=None, geocoder=None, log=print) -> list[dict]:
    """Every traveller × every model through `quest_batch`, then the verifier. Stops when this run's spend reaches `cap`."""
    from app import config
    from app.llm import CALLS

    app_spec, env = CALLS["quest_batch"], {k: os.environ.get(k) for k in ("LLM_MODEL", "LLM_CARD_MODEL", "LLM_FALLBACK_MODEL")}
    CALLS["quest_batch"] = dataclasses.replace(app_spec, max_tokens=MAX_TOKENS)  # for this run only, restored below
    try:
        return _write_ideas(prompts, models, cap, llm_for, geocoder, log)
    finally:
        CALLS["quest_batch"] = app_spec
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        config.get_settings.cache_clear()


def _write_ideas(prompts, models, cap, llm_for, geocoder, log) -> list[dict]:
    from app import config
    from app.board import make_geocoder
    from app.llm import LLMService

    def default_llm(model: str):
        os.environ["LLM_MODEL"] = os.environ["LLM_CARD_MODEL"] = model  # quest_batch reads LLM_CARD_MODEL (#131)
        os.environ["LLM_FALLBACK_MODEL"] = ""  # a failure is this model's failure, never someone else's cards
        config.get_settings.cache_clear()
        return LLMService()

    llm_for = llm_for or default_llm
    geocoder = geocoder or make_geocoder(CITY)
    city_cfg = config.load_city(CITY)
    rows, spent = [], 0.0
    for m in models:
        llm = llm_for(m)
        for q in prompts:
            if spent >= cap:
                log(f"  cap ${cap:.2f} reached (${spent:.4f}): stopping")
                return rows
            res = llm.call("quest_batch", q["variables"], q["context"])
            spent += res.cost_usd
            ok = res.ok and (res.model == m or llm.s.llm_mock)
            ideas = idea_rows(q, res.output, geocoder, city_cfg) if ok else []
            rows.append({"q_id": q["id"], "model": m, "ok": ok, "model_used": res.model, "prompt_version": res.prompt_version,
                         "cost_usd": round(res.cost_usd, 6), "latency_s": round(res.latency_s, 2), "attempts": res.attempts,
                         "completion_tokens": res.completion_tokens, "errors": res.errors[-2:], "ideas": ideas})
            log(f"  {'ok  ' if ok else 'FAIL'} {m:30s} {q['id']} {len(ideas):2d} ideas "
                f"({sum(i['kept'] for i in ideas)} kept) ${res.cost_usd:.4f} {res.latency_s:.0f}s")
    return rows


# ---- the rating page ---------------------------------------------------------------------------------
def page_data(prompts: list[dict], rows: list[dict], key: dict) -> dict:
    """Per traveller: the interests and each model's ideas under its label. `reveal` (label -> model, $ per call) is
    in the data on purpose: the page shows it only after the rater has picked a favourite."""
    by = {(r["q_id"], r["model"]): r for r in rows}
    qs = []
    for q in prompts:
        lists, reveal = {}, {}
        for label, model in key[q["id"]].items():
            r = by.get((q["id"], model))
            if r and r["ok"]:
                lists[label] = [{k: i[k] for k in ("role", "title", "place", "neighborhood", "hook", "interests", "kept",
                                                   "reason")} for i in r["ideas"]]
                reveal[label] = {"model": model, "cost_usd": r["cost_usd"]}
        qs.append({"id": q["id"], "label": q["label"], "favourites": q["favourites"], "probes": q["probes"],
                   "lists": lists, "reveal": reveal})
    return {"criteria": CRITERIA, "questions": qs}


def ratings_from_db(docs: dict[str, dict]) -> list[dict]:
    """The page's records ({rater: {"choices": {q_id: {fav, boring, wrong, notes, stars}}}}) as rating rows, one per
    list on a question the rater answered (a favourite is required)."""
    out = []
    for rater, doc in docs.items():
        for qid, ch in (doc.get("choices") or {}).items():
            fav = ch.get("fav")
            if not fav:
                continue
            labels = set(ch.get("seen") or []) | {fav}
            for label in sorted(labels):
                stars = (ch.get("stars") or {}).get(label) or {}
                out.append({"rater": rater, "q_id": qid, "label": label, "favourite": int(label == fav),
                            "boring": int(bool((ch.get("boring") or {}).get(label))),
                            "wrong": int(bool((ch.get("wrong") or {}).get(label))),
                            "comment": ((ch.get("notes") or {}).get(label) or "").strip(),
                            **{k: int(stars[k]) for k in CRITERIA if stars.get(k)}})
    return out


def read_ratings(paths: list[Path]) -> list[dict]:
    """Rating rows from the page's CSV export(s) or from a JSON dump of its database ({rater: doc})."""
    out = []
    for p in paths:
        if p.suffix == ".json":
            out += ratings_from_db(json.loads(p.read_text(encoding="utf-8")))
            continue
        with open(p, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if not (row.get("favourite") or "").strip():
                    continue
                r = {"rater": (row.get("rater") or "").strip() or p.stem.removeprefix("ratings_"),
                     "q_id": row["q_id"].strip(), "label": row["label"].strip().upper(),
                     "favourite": int(row["favourite"]), "boring": int(row.get("boring") or 0),
                     "wrong": int(row.get("wrong") or 0), "comment": (row.get("comment") or "").strip()}
                for k in CRITERIA:
                    if (row.get(k) or "").strip():
                        v = int(row[k])
                        if not 1 <= v <= 5:
                            raise ValueError(f"{p.name}: {k} must be 1-5, got {v} ({r['q_id']} {r['label']})")
                        r[k] = v
                out.append(r)
    return out


# ---- score -------------------------------------------------------------------------------------------
def auto_measures(rows: list[dict]) -> dict[str, dict]:
    """What needs no rater, per model: share kept by the verifier, at a headline sight, with a generic title, citing a
    source; places only this model proposed for that traveller; $ per call and per kept idea; latency."""
    norm = lambda s: re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()  # noqa: E731
    places: dict[str, dict[str, set]] = {}
    for r in rows:
        places.setdefault(r["q_id"], {})[r["model"]] = {norm(i["place"]) for i in r["ideas"]}
    out = {}
    for m in dict.fromkeys(r["model"] for r in rows):
        mine = [r for r in rows if r["model"] == m]
        ideas = [i for r in mine for i in r["ideas"]]
        n = len(ideas)
        unique = sum(len(p - set().union(*(v for k, v in places[r["q_id"]].items() if k != m)))
                     for r in mine for p in [places[r["q_id"]][m]])
        share = lambda f: round(sum(1 for i in ideas if f(i)) / n, 2) if n else None  # noqa: E731
        kept = sum(i["kept"] for i in ideas)
        cost = sum(r["cost_usd"] for r in mine)
        oks = [r for r in mine if r["ok"]]
        out[m] = {"calls": len(mine), "failed": len(mine) - len(oks), "ideas": n, "kept": share(lambda i: i["kept"]),
                  "headline": share(lambda i: i["headline"]), "generic_title": share(lambda i: i["generic_title"]),
                  "cites": share(lambda i: i["cites"]), "unique_places": round(unique / n, 2) if n else None,
                  "cost_per_call": round(cost / len(mine), 4) if mine else None,
                  "cost_per_kept": round(cost / kept, 4) if kept else None,
                  "latency_s": round(float(np.median([r["latency_s"] for r in oks])), 1) if oks else None}
    return out


def score(ratings: list[dict], key: dict, rows: list[dict]) -> dict:
    """Unblind and aggregate per model: favourite share (+ Wilson interval), boring / wrong flags, optional stars, and the
    automatic measures."""
    for r in ratings:
        r["model"] = key[r["q_id"]][r["label"]]
    models = list(dict.fromkeys(m for labels in key.values() for m in labels.values()))
    answered = {(r["rater"], r["q_id"]) for r in ratings if r["favourite"]}
    stat = lambda v: (round(float(np.mean(v)), 2), len(v)) if v else (None, 0)  # noqa: E731
    per = {}
    for m in models:
        rs = [r for r in ratings if r["model"] == m and (r["rater"], r["q_id"]) in answered]
        wins = sum(r["favourite"] for r in rs)
        n = len({(r["rater"], r["q_id"]) for r in rs})
        per[m] = {"answered": n, "wins": wins, "win_share": round(wins / n, 3) if n else 0.0, "win_ci": wilson(wins, n),
                  "boring": sum(r["boring"] for r in rs), "wrong": sum(r["wrong"] for r in rs),
                  **{k: stat([r[k] for r in rs if k in r]) for k in CRITERIA},
                  "comments": [f"{r['q_id']}: {r['comment']}" for r in rs if r["comment"]]}
    auto = auto_measures(rows)
    ranking = sorted(models, key=lambda m: (-per[m]["win_share"], (auto.get(m) or {}).get("cost_per_call") or 9))
    return {"models": per, "auto": auto, "ranking": ranking, "raters": sorted({r["rater"] for r in ratings}),
            "questions": len({r["q_id"] for r in ratings})}


def render_report(s: dict, rows: list[dict]) -> str:
    pct = lambda v: "–" if v is None else f"{v:.0%}"  # noqa: E731
    spend = sum(r["cost_usd"] for r in rows)
    lines = [
        "# Idea finder A/B: which model turns interests into the best quest ideas", "",
        f"**Setup:** {len(TRAVELLERS)} travellers (3 favourite + 2 probe interests each, broad to niche), the same frozen "
        f"`quest_batch` prompt (Wikipedia research, city guide) for {len(s['ranking'])} models, no fallback model, max_tokens "
        f"{MAX_TOKENS}. The 10 exploit + probe cards of each model were shown side by side under shuffled labels; the rater "
        "picked the list they would rather get, and could flag a list as boring or wrong and add 1-5 stars (originality, "
        f"fit). {len(s['raters'])} rater(s), {s['questions']} travellers answered. Prompt "
        f"`{rows[0]['prompt_version'] if rows else '?'}`. Run spend: ${spend:.4f}. Inputs, ideas and key: "
        "`docs/live_runs/idea_ab/`. Script: `backend/scripts/idea_ab.py`.", "",
        "## Rater picks", "",
        "| model | favourite share (95% CI) | boring flags | wrong flags | originality | fit |", "|---|---|---|---|---|---|",
    ]
    for m in s["ranking"]:
        p = s["models"][m]
        star = lambda k: "–" if p[k][0] is None else f"{p[k][0]:.1f} (n={p[k][1]})"  # noqa: E731
        lines.append(f"| `{m}` | **{p['win_share']:.0%}** ({p['win_ci'][0]:.0%}–{p['win_ci'][1]:.0%}, {p['wins']}/"
                     f"{p['answered']}) | {p['boring']} | {p['wrong']} | {star('original')} | {star('fit')} |")
    lines += ["", "## Automatic measures (no rater needed)", "",
              "| model | ideas | kept by the map check | at a headline sight | generic title | cites a source | places no other "
              "model proposed | $ / call | $ / kept idea | latency | failed calls |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for m in s["ranking"]:
        a = s["auto"].get(m)
        if not a:
            continue
        money = lambda v: "–" if v is None else f"${v:.4f}"  # noqa: E731
        lines.append(f"| `{m}` | {a['ideas']} | {pct(a['kept'])} | {pct(a['headline'])} | {pct(a['generic_title'])} | "
                     f"{pct(a['cites'])} | {pct(a['unique_places'])} | {money(a['cost_per_call'])} | "
                     f"{money(a['cost_per_kept'])} | {'–' if a['latency_s'] is None else str(a['latency_s']) + ' s'} | "
                     f"{a['failed']} |")
    comments = [(m, c) for m in s["ranking"] for c in s["models"][m]["comments"]]
    if comments:
        lines += ["", "## Rater comments", ""] + [f"- `{m}`, {c}" for m, c in comments]
    lines += ["", "*Headline sight* = the place is one of the city file's landmarks (a proxy for generic, DECISIONS #110). "
              "*Places no other model proposed* = share of a model's places that no other model named for the same traveller "
              "(a proxy for niche). Few travellers and raters: the numbers show direction, not proof. The owner decides "
              "`LLM_MODEL`; the decision goes to `docs/DECISIONS.md`.", ""]
    return "\n".join(lines)


# ---- main --------------------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="freeze each traveller's prompt (Wikipedia research in real mode)")
    r = sub.add_parser("run", help="every model writes ideas for every traveller (REAL calls)")
    r.add_argument("--models", nargs="+", default=MODELS)
    r.add_argument("--cap", type=float, default=3.0, help="stop when this run has spent this many USD")
    r.add_argument("--seed", type=int, default=11, help="the blind labels' order")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--mock-ok", action="store_true", help="(tests only) allow LLM_MOCK=1")
    pg = sub.add_parser("page", help="write the rating page (rate.html + data.json)")
    sc = sub.add_parser("score", help="unblind the ratings (CSV export or JSON dump of the page's database), write the report")
    sc.add_argument("ratings", nargs="+", type=Path)
    sc.add_argument("--no-write", action="store_true")
    for p in (b, r, pg, sc):
        p.add_argument("--out-dir", type=Path, default=OUT)
    args = ap.parse_args(argv)
    out: Path = args.out_dir

    if args.cmd == "build":
        prompts = build_prompts()
        out.mkdir(parents=True, exist_ok=True)
        (out / "prompts.json").write_text(json.dumps(prompts, ensure_ascii=False, indent=1), encoding="utf-8")
        for q in prompts:
            print(f"  {q['id']} {q['label']}: {', '.join(q['favourites'])} | probes {', '.join(q['probes'])} | "
                  f"{len(q['sources'])} sources")
        print(f"{len(prompts)} prompts -> {out / 'prompts.json'}")
        return 0

    if args.cmd == "run":
        from app import config
        from app.llm import budget_status

        prompts = json.loads((out / "prompts.json").read_text(encoding="utf-8"))
        est = estimate(len(prompts), args.models)
        print(f"{len(prompts)} travellers × {len(args.models)} models = {len(prompts) * len(args.models)} calls | estimate "
              f"~${sum(est.values()):.2f} (" + ", ".join(f"{m} ${v:.2f}" for m, v in est.items()) + f") | cap ${args.cap:.2f}")
        if args.dry_run:
            return 0
        s = config.get_settings()
        if s.llm_mock and not args.mock_ok:
            print("Refusing: the A/B needs LLM_MOCK=0 (and the key in backend/.env)")
            return 2
        if not s.llm_mock:
            left = budget_status(s)["remaining_usd"]
            if left < max(args.cap, s.live_min_remaining_usd):
                print(f"Refusing: ${left:.2f} left in LLM_BUDGET_USD is below the cap / LIVE_MIN_REMAINING_USD")
                return 2
        rows = write_ideas(prompts, args.models, args.cap)
        key = blind_key([q["id"] for q in prompts], args.models, args.seed)
        (out / "ideas.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
        n_ok = sum(x["ok"] for x in rows)
        print(f"{n_ok}/{len(rows)} calls ok | run spend ${sum(x['cost_usd'] for x in rows):.4f} | -> {out / 'ideas.json'}")
        return 0 if n_ok else 1

    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    rows = json.loads((out / "ideas.json").read_text(encoding="utf-8"))
    if args.cmd == "page":
        prompts = json.loads((out / "prompts.json").read_text(encoding="utf-8"))
        data = page_data(prompts, rows, key)
        (out / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        (out / "rate.html").write_text((SCRIPTS / "idea_ab_page.html").read_text(encoding="utf-8"), encoding="utf-8")
        print(f"page -> {out / 'rate.html'} + data.json ({len(data['questions'])} travellers)")
        return 0
    stats = score(read_ratings(args.ratings), key, rows)
    md = render_report(stats, rows)
    print(md)
    if not args.no_write:
        REPORT.write_text(md, encoding="utf-8")
        print(f"-> {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
