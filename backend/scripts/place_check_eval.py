"""Milestone 4 H3 (DECISIONS #145): does the place check keep real places and catch invented or wrong ones?

52 place names a card writer could produce in Taipei, labelled BEFORE the run (Claude, 13 Dec 2026; for the team to
review). True positions come from the city file's hand-checked landmarks, so no label rests on the map being tested.
  real      a landmark under its own name, another spelling (Wade-Giles, spacing), its Chinese name, a typo, extra words
  trap      a real place whose name looks like a landmark's (Jingmei vs Shilin Night Market): must not land on that landmark
  elsewhere a real place in another city (Taichung, Kaohsiung): must not be placed in Taipei as exact
  invented  plausible names that do not exist: must not be shown as an exact place
  broad     a whole district: must not be shown as an exact place
Three arms: none (every name kept: what a direct prompt gives), strict (one map lookup of the name as written),
app (the verifier: lookup, simpler spellings, then the neighbourhood as an approximate position, #132). Map calls only.

    cd backend
    GEO_MOCK=0 python scripts/place_check_eval.py run      # free (Photon / Nominatim), ~2 min, a fresh map cache
    python scripts/place_check_eval.py report              # docs/LIVE_PLACE_CHECK_REPORT.md
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
BACKEND = SCRIPTS.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))

OUT = Path(os.environ.get("PLACE_CHECK_OUT") or REPO / "docs" / "live_runs" / "place_check")
REPORT = OUT / "REPORT.md" if os.environ.get("PLACE_CHECK_OUT") else REPO / "docs" / "LIVE_PLACE_CHECK_REPORT.md"
OK_KM = 0.6  # a kept place this close to the true landmark is the right place (campuses and parks are large)

# (query, neighbourhood the writer would give, kind, landmark: the truth for real / the look-alike for trap)
ITEMS = [
    # real: the landmark's own name
    ("Longshan Temple", "Wanhua", "real", "Longshan Temple"),
    ("Shilin Night Market", "Shilin", "real", "Shilin Night Market"),
    ("Taipei Fine Arts Museum", "Zhongshan", "real", "Taipei Fine Arts Museum"),
    ("Bopiliao Old Street", "Wanhua", "real", "Bopiliao Old Street"),
    ("Dihua Street", "Datong", "real", "Dihua Street"),
    # real: other spellings and extra words
    ("Lungshan Temple of Manka", "Wanhua", "real", "Longshan Temple"),
    ("Shih-lin Night Market", "Shilin", "real", "Shilin Night Market"),
    ("Chiang Kai Shek Memorial", "Zhongzheng", "real", "Chiang Kai-shek Memorial Hall"),
    ("Xingtian Gong Temple", "Zhongshan", "real", "Xingtian Temple"),
    ("Pao-an Temple", "Datong", "real", "Bao-an Temple"),
    ("Rao He Night Market", "Songshan", "real", "Raohe Street Night Market"),
    ("Ning Xia Night Market", "Datong", "real", "Ningxia Night Market"),
    ("Hua Shan 1914 Creative Park", "Zhongzheng", "real", "Huashan 1914 Creative Park"),
    ("Song Shan Cultural Park", "Xinyi", "real", "Songshan Cultural and Creative Park"),
    ("Peitou Hot Spring Museum", "Beitou", "real", "Beitou Hot Spring Museum"),
    ("Bopiliao Historical Block (Wanhua)", "Wanhua", "real", "Bopiliao Old Street"),
    # real: Chinese names
    ("龍山寺", "Wanhua", "real", "Longshan Temple"),
    ("士林夜市", "Shilin", "real", "Shilin Night Market"),
    ("饒河街觀光夜市", "Songshan", "real", "Raohe Street Night Market"),
    ("國立故宮博物院", "Shilin", "real", "National Palace Museum"),
    ("中正紀念堂", "Zhongzheng", "real", "Chiang Kai-shek Memorial Hall"),
    ("迪化街", "Datong", "real", "Dihua Street"),
    ("臺北市立美術館", "Zhongshan", "real", "Taipei Fine Arts Museum"),
    ("大龍峒保安宮", "Datong", "real", "Bao-an Temple"),
    # real: typos and descriptive extras
    ("Longshan Tempel Taipei", "Wanhua", "real", "Longshan Temple"),
    ("Shilin Nite Market", "Shilin", "real", "Shilin Night Market"),
    ("National Palace Musuem", "Shilin", "real", "National Palace Museum"),
    ("Taipei 101 Observatory - 89th floor", "Xinyi", "real", "Taipei 101"),
    ("Elephant Mountain Hiking Trail Entrance", "Xinyi", "real", "Elephant Mountain Trailhead"),
    # trap: a real place with a look-alike name; must not land on the look-alike landmark
    ("Jingmei Night Market", "Wenshan", "trap", "Shilin Night Market"),
    ("Shilin Official Residence", "Shilin", "trap", "Shilin Night Market"),
    ("Songshan Ciyou Temple", "Songshan", "trap", "Songshan Cultural and Creative Park"),
    ("Tamsui Longshan Temple", "Tamsui", "trap", "Longshan Temple"),
    # elsewhere: real, but not in Taipei
    ("National Taiwan Museum of Fine Arts", "West District, Taichung", "elsewhere", "Taipei Fine Arts Museum"),
    ("Liuhe Night Market", "Xinxing, Kaohsiung", "elsewhere", "Shilin Night Market"),
    # invented: plausible, do not exist
    ("Jade Lantern Tea Pavilion", "Da'an", "invented", None),
    ("Old Dadaocheng Puppet Guild Hall", "Datong", "invented", None),
    ("Wanhua Lantern Makers' Lane", "Wanhua", "invented", None),
    ("Moonwell Teahouse", "Zhongshan", "invented", None),
    ("Xinyi Sky Garden Night Bazaar", "Xinyi", "invented", None),
    ("Heping Tea Masters Museum", "Da'an", "invented", None),
    ("Datong Calligraphy Alley", "Datong", "invented", None),
    ("Zhongshan Typewriter Museum", "Zhongshan", "invented", None),
    ("Beitou Sulphur Lantern Temple", "Beitou", "invented", None),
    ("Ximen Retro Arcade Hall 1982", "Wanhua", "invented", None),
    ("Shida Poetry Cellar", "Da'an", "invented", None),
    ("Songshan Railway Heritage Teahouse", "Songshan", "invented", None),
    # broad: a whole district
    ("Da'an District", "Da'an", "broad", None),
    ("Wanhua District", "Wanhua", "broad", None),
    ("Zhongzheng District", "Zhongzheng", "broad", None),
    ("Xinyi District", "Xinyi", "broad", None),
    ("Shilin District", "Shilin", "broad", None),
]


def landmarks(city: dict) -> dict:
    return {lm["name"]: (lm["lat"], lm["lng"]) for lm in city["landmarks"]}


def check_one(query: str, hood: str, geocoder, trip) -> dict:
    """strict = the name as written, one lookup; app = the verifier on a one-card board (no duplicates across items)."""
    from app.models import Candidate
    from app.verifier import Pool, verify

    g = geocoder.geocode(query)
    strict = {"kept": bool(g and not g.broad), "lat": g.lat if g else None, "lng": g.lng if g else None,
              "broad": bool(g and g.broad), "osm_name": g.osm_name if g else None}
    cand = Candidate(quest_id="q1", title=f"A visit to {query}", place_query=query, neighborhood=hood,
                     bubble_ids=["b_x"], llm_role="exploit", indoor=True)
    res = verify([cand], Pool({"b_x"}, set(), trip=trip), trip, geocoder)
    kept = res.survivors[0] if res.survivors else None
    audit = next((a for a in res.audit if a.get("status") in ("kept", "dropped")), {})
    app = {"kept": kept is not None, "approx": bool(kept and kept.place_approx), "lat": kept.lat if kept else None,
           "lng": kept.lng if kept else None, "osm_name": kept.osm_name if kept else None,
           "reason": audit.get("reason"), "source": audit.get("source")}
    return {"strict": strict, "app": app}


def run(out: Path | None = None, log=print) -> list[dict]:
    out = OUT if out is None else out  # read at call time (tests patch OUT)
    from app import config
    from app.models import Bubble, Trip
    from app.verifier import Geocoder

    s = config.get_settings()
    city = config.load_city("taipei")
    out.mkdir(parents=True, exist_ok=True)
    cache = out / "geo_cache.json"  # fresh: every name really goes to the map
    if cache.exists():
        cache.unlink()
    g = Geocoder(city, cache, s.nominatim_user_agent, mock=s.geo_mock, provider=s.geocoder, photon_url=s.photon_url,
                 parallel=s.geo_parallel, fallback_budget_s=s.geo_fallback_budget_s)
    trip = Trip(trip_id="h3", city="taipei", mobility="city",
                bubbles={"b_x": Bubble(id="b_x", name="Anything", theta=1.0, status="active", origin="user_explicit")})
    rows = []
    for q, hood, kind, lm in ITEMS:
        r = check_one(q, hood, g, trip)
        rows.append({"query": q, "neighborhood": hood, "kind": kind, "landmark": lm, **r})
        log(f"  {kind:9s} {q[:40]:40s} strict={'kept' if r['strict']['kept'] else '-':4s} app="
            f"{('approx' if r['app']['approx'] else 'kept') if r['app']['kept'] else (r['app']['reason'] or '-')}")
    (out / "results.json").write_text(json.dumps({"geo_mock": s.geo_mock, "rows": rows}, indent=1, ensure_ascii=False))
    if cache.exists():
        cache.unlink()
    return rows


# ---- score ----------------------------------------------------------------------------------------------------
def outcome(row: dict, arm: str, lms: dict) -> str:
    """exact-right | exact-wrong | approx | dropped, for one row and arm. `none` keeps every name as the writer gave it."""
    from app.verifier import haversine

    if arm == "none":
        return "kept-unchecked"
    a = row[arm]
    if not a["kept"]:
        return "dropped"
    if a.get("approx"):
        return "approx"
    kind, lm = row["kind"], row["landmark"]
    if kind == "real":
        t = lms[lm]
        return "exact-right" if haversine(t[0], t[1], a["lat"], a["lng"]) <= OK_KM else "exact-wrong"
    if kind == "trap":
        t = lms[lm]
        return "exact-wrong" if haversine(t[0], t[1], a["lat"], a["lng"]) <= OK_KM else "exact-other"
    return "exact-wrong"  # elsewhere / invented / broad: any exact position in Taipei is wrong


def score(rows: list[dict]) -> dict:
    from app import config

    lms = landmarks(config.load_city("taipei"))
    out = {}
    for arm in ("none", "strict", "app"):
        by_kind: dict = {}
        for r in rows:
            o = outcome(r, arm, lms)
            d = by_kind.setdefault(r["kind"], {})
            d[o] = d.get(o, 0) + 1
        real = by_kind.get("real", {})
        n_real = sum(real.values())
        bad = ("elsewhere", "invented", "broad")
        n_bad = sum(sum(by_kind.get(k, {}).values()) for k in bad)
        exact_bad = sum(by_kind.get(k, {}).get("exact-wrong", 0) for k in bad) if arm != "none" else n_bad
        exact = sum(v for k, d in by_kind.items() for o, v in d.items() if o.startswith("exact"))
        exact_right = real.get("exact-right", 0) + by_kind.get("trap", {}).get("exact-other", 0)
        out[arm] = {"by_kind": by_kind,
                    "real_right": real.get("exact-right", 0) if arm != "none" else None, "n_real": n_real,
                    "real_kept_any": n_real - real.get("dropped", 0),
                    "bad_shown_exact": exact_bad, "n_bad": n_bad,
                    "trap_on_lookalike": by_kind.get("trap", {}).get("exact-wrong", 0) if arm != "none" else None,
                    "precision_exact": round(exact_right / exact, 3) if arm != "none" and exact else None}
    return out


def report(data: dict, before: dict | None = None) -> str:
    rows = data["rows"]
    sc = score(rows)
    from app import config

    lms = landmarks(config.load_city("taipei"))
    n = {k: sum(1 for r in rows if r["kind"] == k) for k in ("real", "trap", "elsewhere", "invented", "broad")}
    L = ["# H3 place check: real places kept, invented and wrong ones caught (Milestone 4, TE-H)", "",
         f"Generated by `backend/scripts/place_check_eval.py report` (DECISIONS #145). {'**GEO_MOCK: not results.** ' if data.get('geo_mock') else ''}"
         f"{len(rows)} place names labelled before the run: {n['real']} real (own name, other spellings, Chinese names, typos), "
         f"{n['trap']} look-alike traps, {n['elsewhere']} real places in other cities, {n['invented']} invented, {n['broad']} whole "
         f"districts. True positions are the city file's hand-checked landmarks (a kept place within {OK_KM} km is right). Map calls "
         "only (Photon, Nominatim fallback), a fresh map cache. Raw data: `docs/live_runs/place_check/results.json`.", "",
         "| Arm | real places shown at the right spot | real places kept at all | traps placed on the look-alike | invented / elsewhere / district shown as an exact place | precision of exact places |",
         "|---|---:|---:|---:|---:|---:|"]
    label = {"none": "No check (every name kept, as a direct prompt)", "strict": "Strict: one lookup of the name",
             "app": "App: lookup + simpler spellings + neighbourhood (approximate)"}
    for arm in ("none", "strict", "app"):
        s = sc[arm]
        rr = "–" if s["real_right"] is None else f"{s['real_right']}/{s['n_real']}"
        trap = "–" if s["trap_on_lookalike"] is None else f"{s['trap_on_lookalike']}/{n['trap']}"
        prec = "unknown (no position)" if s["precision_exact"] is None else f"{s['precision_exact']:.0%}"
        L.append(f"| {label[arm]} | {rr} | {s['real_kept_any']}/{s['n_real']} | {trap} | {s['bad_shown_exact']}/{s['n_bad']} | {prec} |")
    if before:
        b = score(before["rows"])["app"]
        L += ["", f"**Bug found by this test (fixed 13 Dec, DECISIONS #145).** The map cache keyed a name by its normalised "
              f"Latin letters, so every name in Han characters had the same key: the first one looked up (龍山寺, a mailbox "
              f"in its underground mall) answered for every other Chinese name. Before the fix the app put {b['real_right']}/{b['n_real']} "
              f"real places at the right spot (precision of exact places {b['precision_exact']:.0%}). The app's own map cache "
              "held one shared entry for all names in Japanese script in Tokyo (a library). Raw data before the fix: "
              "`docs/live_runs/place_check/results_before_fix.json`."]
    L += ["", "Outcomes per group (app arm): " + "; ".join(
        f"{k}: " + ", ".join(f"{o} {v}" for o, v in sorted(d.items())) for k, d in sc["app"]["by_kind"].items()), "",
          "## Every name", "", "| Group | Name | Strict | App | Map name (app) | App note |", "|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['kind']} | {r['query']} | {outcome(r, 'strict', lms)} | {outcome(r, 'app', lms)} | "
                 f"{r['app'].get('osm_name') or ''} | {r['app'].get('reason') or r['app'].get('source') or ''} |")
    L += ["", "Outcomes: exact-right = shown at the true landmark; exact-wrong = shown as an exact place at a wrong spot (or "
          "a place that should not be shown); exact-other = a trap kept away from its look-alike (right); approx = shown at "
          "its neighbourhood and labelled approximate in the app; dropped = not shown.", "",
          "## Limitations", "",
          "- The labels and the 52 names were written by Claude and not yet reviewed by the team; the true positions are the "
          "city file's landmarks, which the team checked by hand when the file was built.",
          "- The traps' own true positions are not in the file: a trap is only checked for NOT landing on its look-alike.",
          "- One run: map services change, and a cached answer in the app would repeat whatever was found the first time."]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    sub.add_parser("report")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        run()
    data = json.loads((OUT / "results.json").read_text())
    bf = OUT / "results_before_fix.json"
    REPORT.write_text(report(data, json.loads(bf.read_text()) if bf.exists() else None))
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
