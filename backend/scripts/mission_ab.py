"""Blind A/B of the model that writes the full missions (`quest_details`), rated by people (DECISIONS #129).

Fixed inputs, only the writer changes: the same cards (picked from earlier live harvests, no new card calls) and the same
research sources (gathered once, frozen) go to every model. The missions are shown to the raters under shuffled labels
A, B, C… per card; the key that unblinds them is kept apart.

    cd backend
    LLM_MOCK=0 python scripts/mission_ab.py build [--cards 15]          # pick cards + freeze sources (Wikipedia, free)
    LLM_MOCK=0 python scripts/mission_ab.py run --dry-run               # the cost estimate, no call
    LLM_MOCK=0 GEO_MOCK=0 python scripts/mission_ab.py run [--cap 3.0]  # REAL calls: missions + blind packet
    python scripts/mission_ab.py score docs/live_runs/mission_ab/ratings_*.csv   # unblind, write the report

Outputs in docs/live_runs/mission_ab/: cards.json (inputs), missions.json (every mission + cost/latency, names the
model: do not show raters), key.json (label -> model: raters must not open it), packet.md (what raters read),
ratings_template.csv (one copy per rater). `score` writes docs/LIVE_MISSIONS_REPORT.md.
Real calls go through LLMService (budget guard, usage log, prompt version); the run stops when its own spend reaches
--cap. A model that fails and falls back to LLM_FALLBACK_MODEL is recorded as failed and not shown as its mission.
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

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))

OUT = REPO / "docs" / "live_runs" / "mission_ab"
REPORT = REPO / "docs" / "LIVE_MISSIONS_REPORT.md"
HARVEST = REPO / "data" / "live_harvest"
# baseline first; ids and prices checked on OpenRouter's public model list (25 Nov 2026)
MODELS = ["google/gemini-3.8-flash", "anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5", "openai/gpt-5.6-terra"]
CRITERIA = {
    "tailored": "fits the traveller's interests: the place's real link to them, not a generic visit",
    "vivid": "makes me want to go: concrete, sensory, specific to this place",
    "doable": "the steps can really be done on site, in order, in a short visit",
    "honest": "claims are backed by the sources or hedged; nothing invented (5 = nothing suspicious)",
}
EST_TOKENS = (5000, 2500)  # prompt, completion (+ low thinking) per mission: for the estimate only
LABELS = "ABCDEFGH"
FIELDS = ["rater", "card_id", "label", *CRITERIA, "unsupported_claims", "favourite", "comment"]


# ---- pick the cards ----------------------------------------------------------------------------------
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def pick_cards(files: list[Path], n: int, seed: int = 7, per_interest: int = 3) -> list[dict]:
    """`n` harvested cards with interests, one per place, in a seeded order that mixes the harvest runs. At most
    `per_interest` cards share a main interest while other cards are left (so one film or style cannot fill the test)."""
    pool = []
    for f in sorted(files):
        for t in json.loads(f.read_text(encoding="utf-8")).get("templates", []):
            meta = t.get("_meta") or {}
            if meta.get("interests") and t.get("title") and t.get("place_query"):
                pool.append(dict(t, _file=f.name))
    order = [pool[int(i)] for i in np.random.default_rng(seed).permutation(len(pool))]
    out, seen, per = [], set(), {}
    for capped in (True, False):  # first pass keeps the cap; the second fills up if the cap left the test short
        for t in order:
            if len(out) == n:
                return out
            keys = {_norm(t["place_query"]), _norm((t.get("_meta") or {}).get("osm_name", ""))} - {""}
            main = _norm(t["_meta"]["interests"][0])
            if keys & seen or (capped and per.get(main, 0) >= per_interest):
                continue
            seen |= keys
            per[main] = per.get(main, 0) + 1
            out.append(t)
    return out


def card_fields(t: dict) -> dict:
    """The card as the app holds it (Candidate fields `mission_variables` reads). The harvest's own mission is dropped."""
    meta = t.get("_meta") or {}
    keep = ("title", "place_query", "neighborhood", "indoor", "social_level", "cost_tier", "badge_motto", "hook", "angle")
    return {**{k: t.get(k) for k in keep}, "osm_name": meta.get("osm_name"), "talk": False}


def build_items(cards: list[dict], city: str = "taipei") -> list[dict]:
    """Each card's prompt variables and its frozen sources (fetched now, once, for every model)."""
    from app import config, research
    from app.details import gather_sources, mission_variables

    try:
        city_cfg = config.load_city(city)
    except FileNotFoundError:
        city_cfg = {}
    items = []
    for i, t in enumerate(cards, 1):
        card = card_fields(t)
        interests = [i.rstrip("*") for i in (t.get("_meta") or {}).get("interests", [])]  # * = inferred (#81)
        variables, lang = mission_variables(card, city, city_cfg, interests)
        srcs = gather_sources([], card["osm_name"] or card["place_query"], variables["city"], interests)
        variables["sources"] = research.render(srcs)
        items.append({"card_id": f"c{i:02d}", "card": card, "interests": interests, "harvest": t.get("_file"),
                      "language": lang, "variables": variables, "sources": [dataclasses.asdict(s) for s in srcs]})
    return items


# ---- write the missions ------------------------------------------------------------------------------
def estimate(n_cards: int, models: list[str]) -> dict[str, float]:
    from app import config

    out = {}
    for m in models:
        p, c = config.LLM_PRICES.get(m, config.UNKNOWN_MODEL_PRICE)
        out[m] = round(n_cards * (EST_TOKENS[0] * p + EST_TOKENS[1] * c) / 1e6, 4)
    return out


def mission_dict(output) -> dict:
    d = output.model_dump()
    return {k: d.get(k) for k in ("lore", "main_mission", "subquests", "field_notes", "photo_prompts") if k in d}


def write_missions(items: list[dict], models: list[str], cap: float, llm_for=None, log=print) -> list[dict]:
    """Every card × every model through `quest_details`. Stops when this run's spend reaches `cap`. `llm_for(model)`
    returns an LLMService for that writer (tests inject one); by default LLM_MISSION_MODEL is set for the call."""
    from app import config
    from app.llm import LLMService

    def default_llm(model: str):
        os.environ["LLM_MISSION_MODEL"] = model
        config.get_settings.cache_clear()
        return LLMService()

    llm_for = llm_for or default_llm
    rows, spent = [], 0.0
    for m in models:
        llm = llm_for(m)
        for it in items:
            if spent >= cap:
                log(f"  cap ${cap:.2f} reached (${spent:.4f}): stopping")
                return rows
            t0 = time.monotonic()
            context = {"quest": it["card"], "city": it["variables"]["city"].lower(), "interests": it["interests"],
                       "language": it["language"], "sources": [{k: s[k] for k in ("id", "title", "url", "kind")}
                                                               for s in it["sources"]]}
            res = llm.call("quest_details", it["variables"], context)
            spent += res.cost_usd
            ok = res.ok and (res.model == m or llm.s.llm_mock)  # a fallback model's text is not this writer's
            rows.append({"card_id": it["card_id"], "model": m, "ok": ok, "model_used": res.model,
                         "prompt_version": res.prompt_version, "cost_usd": round(res.cost_usd, 6),
                         "latency_s": round(res.latency_s or time.monotonic() - t0, 2), "attempts": res.attempts,
                         "errors": res.errors[-2:], "mission": mission_dict(res.output) if ok else None})
            log(f"  {'ok  ' if ok else 'FAIL'} {m:32s} {it['card_id']} ${res.cost_usd:.4f} {res.latency_s:.1f}s"
                + ("" if ok else f" (answered by {res.model})"))
    return rows


# ---- the blind packet --------------------------------------------------------------------------------
def blind_key(card_ids: list[str], models: list[str], seed: int = 7) -> dict[str, dict[str, str]]:
    """card_id -> {label: model}, a fresh seeded order per card, so a label never means the same model twice in a row."""
    rng = np.random.default_rng(seed)
    return {cid: {LABELS[i]: models[int(j)] for i, j in enumerate(rng.permutation(len(models)))} for cid in card_ids}


def _mission_md(m: dict) -> list[str]:
    out = [f"**Lore.** {m.get('lore', '')}", "", f"**Main mission.** {m.get('main_mission', '')}", "", "**Steps**"]
    out += [f"{i}. {s}" for i, s in enumerate(m.get("subquests") or [], 1)]
    notes = m.get("field_notes") or []
    if notes:
        out += ["", "**Field notes**"]
        for n in notes:
            phrase = f" — *{n['phrase_local']}* ({n.get('phrase_romanised', '')}: {n.get('phrase_en', '')})" \
                if n.get("phrase_local") else ""
            src = f" [{', '.join(n.get('source_ids') or [])}]" if n.get("source_ids") else ""
            out.append(f"- **{n.get('type', '')} · {n.get('title', '')}**: {n.get('text', '')}{src}{phrase}")
    return out


def render_packet(items: list[dict], rows: list[dict], key: dict) -> str:
    by = {(r["card_id"], r["model"]): r for r in rows}
    crit = "\n".join(f"- **{k}** (1–5): {v}" for k, v in CRITERIA.items())
    lines = [
        "# Mission writer test: blind rating packet", "",
        "Each card below was turned into a full mission by several AI writers. **You do not know which writer is which: "
        "please do not open `key.json` or `missions.json`.** Read each card's missions A, B, C… and fill one row per "
        "mission in your copy of `ratings_template.csv` (rename it `ratings_<your name>.csv`).", "",
        crit,
        "- **unsupported_claims**: how many specific claims (names, dates, \"filmed here\") you could NOT find in the "
        "sources listed under the card. Check at least 2 claims per mission.",
        "- **favourite**: 1 for the ONE mission per card you would open first, 0 for the others.", "",
        "Rate each mission on its own; length is not quality. About 2–3 minutes per card.", "",
    ]
    for it in items:
        c = it["card"]
        lines += ["---", "", f"## {it['card_id']}: {c['title']}", "",
                  f"*{c.get('osm_name') or c['place_query']}* · {c.get('neighborhood') or ''} · interests: "
                  f"{', '.join(it['interests'])}", "", f"> {c.get('hook') or ''}", ""]
        if c.get("angle"):
            lines += [f"Angle given to the writers: {c['angle']}", ""]
        lines += ["<details><summary>Sources the writers were given</summary>", ""]
        if it["sources"]:
            for s in it["sources"]:
                lines += [f"- **[{s['id']}] {s['title']}** ({s['url']}): {s['text'][:700]}"]
        else:
            lines += ["- (none: every claim with a name or date is unsupported)"]
        lines += ["", "</details>", ""]
        for label, model in key[it["card_id"]].items():
            r = by.get((it["card_id"], model))
            lines += [f"### Mission {label}", ""]
            lines += _mission_md(r["mission"]) if r and r["ok"] else ["*(this writer failed on this card: skip it)*"]
            lines += [""]
    return "\n".join(lines) + "\n"


def ratings_template(key: dict, rows: list[dict]) -> str:
    ok = {(r["card_id"], r["model"]) for r in rows if r["ok"]}
    out = [",".join(FIELDS)]
    for cid, labels in key.items():
        for label, model in labels.items():
            if (cid, model) in ok:
                out.append(",".join(["", cid, label] + [""] * (len(FIELDS) - 3)))
    return "\n".join(out) + "\n"


# ---- the rating page (DECISIONS #129) -------------------------------------------------------------------
def page_data(items: list[dict], rows: list[dict], key: dict) -> dict:
    """What the rating page shows: cards, sources and missions under the blind labels ONLY (no model, price or key)."""
    by = {(r["card_id"], r["model"]): r for r in rows}
    cards = []
    for it in items:
        c = it["card"]
        missions = {}
        for label, model in key[it["card_id"]].items():
            r = by.get((it["card_id"], model))
            if r and r["ok"]:
                missions[label] = r["mission"]
        cards.append({"id": it["card_id"], "title": c["title"], "place": c.get("osm_name") or c["place_query"],
                      "neighborhood": c.get("neighborhood") or "", "interests": it["interests"], "hook": c.get("hook") or "",
                      "angle": c.get("angle") or "",
                      "sources": [{"id": x["id"], "title": x["title"], "url": x["url"], "text": x["text"][:900]}
                                  for x in it["sources"]],
                      "missions": missions})
    return {"criteria": CRITERIA, "cards": cards}


def ratings_from_db(docs: dict[str, dict]) -> list[dict]:
    """The page's records ({rater: {"choices": {card_id: {fav, flags, notes, stars}}}}) as rating rows, one per mission
    the rater saw on a card they answered (a favourite is required to count a card)."""
    out = []
    for rater, doc in docs.items():
        for cid, ch in (doc.get("choices") or {}).items():
            fav = ch.get("fav")
            if not fav:
                continue
            labels = set(ch.get("seen") or []) | {fav} | set((ch.get("flags") or {})) | set((ch.get("stars") or {}))
            for label in sorted(labels):
                stars = (ch.get("stars") or {}).get(label) or {}
                out.append({"rater": rater, "card_id": cid, "label": label, "favourite": int(label == fav),
                            "unsupported_claims": int(bool((ch.get("flags") or {}).get(label))),
                            "comment": ((ch.get("notes") or {}).get(label) or "").strip(),
                            **{k: int(stars[k]) for k in CRITERIA if stars.get(k)}})
    return out


def write_ratings_csv(ratings: list[dict], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in ratings:
            w.writerow({k: r.get(k, "") for k in FIELDS})


# ---- score -------------------------------------------------------------------------------------------
def read_ratings(paths: list[Path]) -> list[dict]:
    """Every answered row of the raters' CSVs. The 1–5 criteria are optional: a favourite pick (and the invented-claim
    flag) is enough. A row without a rater takes the file's name (ratings_<name>.csv)."""
    out = []
    for p in paths:
        with open(p, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                has_stars = any((row.get(k) or "").strip() for k in CRITERIA)
                if not has_stars and not (row.get("favourite") or "").strip():
                    continue
                r = {"rater": (row.get("rater") or "").strip() or p.stem.removeprefix("ratings_"),
                     "card_id": row["card_id"].strip(), "label": row["label"].strip().upper(),
                     "unsupported_claims": int(row.get("unsupported_claims") or 0),
                     "favourite": int(row.get("favourite") or 0), "comment": (row.get("comment") or "").strip()}
                for k in CRITERIA:
                    if not (row.get(k) or "").strip():
                        continue
                    v = int(row[k])
                    if not 1 <= v <= 5:
                        raise ValueError(f"{p.name}: {k} must be 1–5, got {v} ({r['card_id']} {r['label']})")
                    r[k] = v
                out.append(r)
    return out


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval of a share k/n ((0, 0) when n = 0)."""
    if n == 0:
        return 0.0, 0.0
    ph = k / n
    d = 1 + z * z / n
    mid = (ph + z * z / (2 * n)) / d
    half = z * ((ph * (1 - ph) / n + z * z / (4 * n * n)) ** 0.5) / d
    return round(max(0.0, mid - half), 3), round(min(1.0, mid + half), 3)


def recommend(per: dict) -> tuple[str | None, list[str], str]:
    """The price-aware pick: the writers whose win share is within noise of the best (their Wilson interval reaches the
    best one's point share), then the fewest invented-claim flags per mission, then the cheapest."""
    rated = {m: p for m, p in per.items() if p["cards"] and p["cost_per_mission"] is not None}
    if not rated:
        return None, [], "no ratings yet"
    best = max(rated, key=lambda m: rated[m]["win_share"])
    top = rated[best]["win_share"]
    tied = [m for m, p in rated.items() if p["win_ci"][1] >= top]
    tied.sort(key=lambda m: (round(rated[m]["flags_per_mission"] or 0, 1), rated[m]["cost_per_mission"]))
    pick = tied[0]
    why = (f"`{best}` has the highest win share ({top:.0%}); within noise of it: "
           + ", ".join(f"`{m}`" for m in tied) + f". Among those, `{pick}` has the fewest invented-claim flags and then "
           f"the lowest price (${rated[pick]['cost_per_mission']:.4f} per mission).")
    return pick, tied, why


def score(ratings: list[dict], key: dict, rows: list[dict]) -> dict:
    """Unblind and aggregate per model: favourite win share (+ Wilson interval), invented-claim flags, optional 1–5
    criteria, $ per mission, wins per dollar, latency; how much the raters agree; and the price-aware recommendation."""
    for r in ratings:
        r["model"] = key[r["card_id"]][r["label"]]
        crit = [r[k] for k in CRITERIA if k in r]
        if crit:
            r["overall"] = float(np.mean(crit))
    models = list(dict.fromkeys(m for labels in key.values() for m in labels.values()))
    stat = lambda v: (round(float(np.mean(v)), 2), round(float(np.std(v)), 2)) if v else (None, None)  # noqa: E731
    answered = {(r["rater"], r["card_id"]) for r in ratings if r["favourite"]}
    per = {}
    for m in models:
        rs = [r for r in ratings if r["model"] == m]
        mine = [x for x in rows if x["model"] == m]
        oks = [x for x in mine if x["ok"]]
        cards = len({(r["rater"], r["card_id"]) for r in rs if (r["rater"], r["card_id"]) in answered})
        wins = sum(r["favourite"] for r in rs)
        cost = round(float(np.mean([x["cost_usd"] for x in oks])), 5) if oks else None
        share = round(wins / cards, 3) if cards else 0.0
        per[m] = {
            "n": len(rs), "cards": cards, "wins": wins, "win_share": share, "win_ci": wilson(wins, cards),
            **{k: stat([r[k] for r in rs if k in r]) for k in [*CRITERIA, "overall"]},
            "flags_per_mission": round(sum(r["unsupported_claims"] for r in rs) / len(rs), 2) if rs else None,
            "failed": len(mine) - len(oks), "cost_per_mission": cost,
            "cost_per_100": round(cost * 100, 2) if cost is not None else None,
            "wins_per_dollar": round(share / cost, 1) if cost else None,
            "latency_s": round(float(np.median([x["latency_s"] for x in oks])), 1) if oks else None,
        }
    by_mission: dict[tuple, list[dict]] = {}
    for r in ratings:
        by_mission.setdefault((r["card_id"], r["label"]), []).append(r)
    agree = {}
    for k in CRITERIA:
        pairs = [abs(a[k] - b[k]) <= 1 for rs in by_mission.values() for i, a in enumerate(rs) for b in rs[i + 1:]
                 if k in a and k in b]
        agree[k] = round(sum(pairs) / len(pairs), 2) if pairs else None
    # favourite agreement: per card answered by 2+ raters, the share of rater pairs that picked the same writer
    favs: dict[str, list[str]] = {}
    for r in ratings:
        if r["favourite"]:
            favs.setdefault(r["card_id"], []).append(r["model"])
    fav_pairs = [a == b for v in favs.values() for i, a in enumerate(v) for b in v[i + 1:]]
    pick, tied, why = recommend(per)
    ranking = sorted(models, key=lambda m: (-per[m]["win_share"], per[m]["cost_per_mission"] or 9))
    return {"models": per, "ranking": ranking, "agreement_within_1": agree,
            "favourite_agreement": round(sum(fav_pairs) / len(fav_pairs), 2) if fav_pairs else None,
            "recommendation": pick, "within_noise": tied, "why": why,
            "raters": sorted({r["rater"] for r in ratings}), "cards": len({r["card_id"] for r in ratings})}


def render_report(s: dict, rows: list[dict]) -> str:
    fmt = lambda t: "–" if t[0] is None else f"{t[0]:.2f} ± {t[1]:.2f}"  # noqa: E731
    spend = sum(r["cost_usd"] for r in rows)
    lines = [
        "# Mission writer A/B, blind human rating", "",
        f"**Setup:** {s['cards']} cards (from earlier live harvests, the same frozen sources for every writer), "
        f"{len(s['models'])} writers, {len(s['raters'])} rater(s). Each card's missions were shown under shuffled labels "
        f"on a rating page; raters picked the one they would open first, flagged anything that looked invented and could "
        f"add 1–5 stars. Prompt `{rows[0]['prompt_version'] if rows else '?'}`. Run spend: ${spend:.4f}. Inputs, missions "
        "and key: `docs/live_runs/mission_ab/`. Script: `backend/scripts/mission_ab.py`.", "",
        "| writer | win share (95% CI) | invented-claim flags / mission | $ / mission | $ / 100 missions | wins per $ | latency | failed |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for m in s["ranking"]:
        p = s["models"][m]
        cost = "–" if p["cost_per_mission"] is None else "$%.4f" % p["cost_per_mission"]
        c100 = "–" if p["cost_per_100"] is None else "$%.2f" % p["cost_per_100"]
        wpd = "–" if p["wins_per_dollar"] is None else str(p["wins_per_dollar"])
        lat = "–" if p["latency_s"] is None else "%s s" % p["latency_s"]
        flags = "–" if p["flags_per_mission"] is None else str(p["flags_per_mission"])
        lines.append(f"| `{m}` | **{p['win_share']:.0%}** ({p['win_ci'][0]:.0%}–{p['win_ci'][1]:.0%}, "
                     f"{p['wins']}/{p['cards']}) | {flags} | {cost} | {c100} | {wpd} | {lat} | {p['failed']} |")
    if any(s["models"][m]["overall"][0] is not None for m in s["models"]):
        lines += ["", "**Optional stars** (1–5, mean ± sd, only where raters gave them):", "",
                  "| writer | overall | " + " | ".join(CRITERIA) + " |", "|---|---|" + "---|" * len(CRITERIA)]
        for m in s["ranking"]:
            p = s["models"][m]
            lines.append(f"| `{m}` | {fmt(p['overall'])} | " + " | ".join(fmt(p[k]) for k in CRITERIA) + " |")
    fa = s["favourite_agreement"]
    lines += ["", "*win share* = share of the (rater, card) pairs in which that writer's mission was picked first (chance "
              f"= 1/{len(s['models'])}). *wins per $* = win share ÷ $ per mission.", "",
              "**Rater agreement:** same favourite on a card " + ("–" if fa is None else f"{fa:.0%}") + "; stars within 1 "
              "point: " + ", ".join(k + " " + ("–" if v is None else "%d%%" % round(v * 100))
                                    for k, v in s["agreement_within_1"].items()), "",
              "## Recommendation (price-aware rule)", "",
              "Rule: take every writer whose win share is within noise of the best one (its 95% Wilson interval reaches "
              "the best point share); among them, prefer the fewest invented-claim flags, then the lowest price. Pay for a "
              "pricier model only when it wins clearly.", "",
              f"**Pick: `{s['recommendation']}`.** {s['why']}" if s["recommendation"] else "No ratings yet.", "",
              "The owner decides; the decision (keep `LLM_MISSION_MODEL` or change it) goes to `docs/DECISIONS.md`.", ""]
    return "\n".join(lines)


# ---- main --------------------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="pick the cards and freeze their sources (no LLM call)")
    b.add_argument("--cards", type=int, default=15)
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--city", default="taipei")
    r = sub.add_parser("run", help="write every mission with every model (REAL calls), then the blind packet")
    r.add_argument("--models", nargs="+", default=MODELS)
    r.add_argument("--cap", type=float, default=3.0, help="stop when this run has spent this many USD")
    r.add_argument("--seed", type=int, default=7, help="the blind labels' order")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--mock-ok", action="store_true", help="(tests only) allow LLM_MOCK=1")
    pg = sub.add_parser("page", help="write the blind rating page (rate.html + data.json) from the run")
    sc = sub.add_parser("score", help="unblind the raters' CSVs and write the report")
    sc.add_argument("ratings", nargs="+", type=Path)
    sc.add_argument("--no-write", action="store_true")
    for p in (b, r, pg, sc):
        p.add_argument("--out-dir", type=Path, default=OUT)
    args = ap.parse_args(argv)
    out: Path = args.out_dir

    if args.cmd == "build":
        from app import config

        if config.get_settings().llm_mock:
            print("Note: mock mode gathers no sources (research is off). Use LLM_MOCK=0 for the real test (free: Wikipedia).")
        cards = pick_cards(list(HARVEST.glob("*.json")), args.cards, args.seed)
        items = build_items(cards, args.city)
        out.mkdir(parents=True, exist_ok=True)
        (out / "cards.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        for it in items:
            print(f"  {it['card_id']} {it['card']['title']} | {', '.join(it['interests'])} | {len(it['sources'])} sources")
        print(f"{len(items)} cards -> {out / 'cards.json'}")
        return 0

    if args.cmd == "run":
        from app import config
        from app.llm import budget_status

        items = json.loads((out / "cards.json").read_text(encoding="utf-8"))
        est = estimate(len(items), args.models)
        print(f"{len(items)} cards × {len(args.models)} writers = {len(items) * len(args.models)} missions | estimate "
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
        rows = write_missions(items, args.models, args.cap)
        key = blind_key([it["card_id"] for it in items], args.models, args.seed)
        (out / "missions.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
        (out / "packet.md").write_text(render_packet(items, rows, key), encoding="utf-8")
        (out / "ratings_template.csv").write_text(ratings_template(key, rows), encoding="utf-8")
        n_ok = sum(x["ok"] for x in rows)
        print(f"{n_ok}/{len(rows)} missions ok | run spend ${sum(x['cost_usd'] for x in rows):.4f} | packet -> {out / 'packet.md'}")
        return 0 if n_ok else 1

    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    rows = json.loads((out / "missions.json").read_text(encoding="utf-8"))
    if args.cmd == "page":
        items = json.loads((out / "cards.json").read_text(encoding="utf-8"))
        data = page_data(items, rows, key)
        (out / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        (out / "rate.html").write_text((Path(__file__).parent / "mission_ab_page.html").read_text(encoding="utf-8"),
                                       encoding="utf-8")
        print(f"page -> {out / 'rate.html'} + data.json ({len(data['cards'])} cards; blind: no model names or prices)")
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
