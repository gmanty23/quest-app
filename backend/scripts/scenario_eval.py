"""Milestone 4 scenario tests (TE-S, DECISIONS #145): the teammate's §2.1 cases replayed through the REAL app routes.

Three scripted travellers play the app end to end (in-process FastAPI client, a fresh data folder per run, the default
learner `bandit`), and the script checks what the case table expects:
  s1 Context shift   Da'an Forest Park; rain on -> off; an outdoor mission abandoned for a dinner invite; a typed dislike
  s2 Learning loop   Ximending; a street-food mission completed with 5 stars and the note "want more hidden food stalls"
  s3 Stress          Taipei Main Station; 5 boards declined in full ("too touristy" on board 3), then restore + a new interest
and one baseline for s1: the direct prompt (`direct_quests`, same model, no harness) told the same story step by step,
as a chat would hear it. Every card of s1 (both arms) and s2 is labelled by the independent judge of the harness tests
(`harness_judge`), so "outdoor" never rests on the writer's own tag.

    cd backend
    python scripts/scenario_eval.py run --dry-run                       # cost estimate, no call
    LLM_MOCK=0 GEO_MOCK=0 python scripts/scenario_eval.py run --cap 3   # REAL calls, resumable (one line per finished run)
    python scripts/scenario_eval.py report                              # docs/LIVE_SCENARIOS_REPORT.md

Each run plays in a child process with its own data folder (docs/live_runs/scenarios/work/, not committed); its usage
rows are appended to data/llm_usage.jsonl afterwards, so the app's budget still counts them.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
BACKEND = SCRIPTS.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(SCRIPTS))

OUT = Path(os.environ.get("SCENARIO_OUT") or REPO / "docs" / "live_runs" / "scenarios")  # a test points it elsewhere
REPORT = OUT / "REPORT.md" if os.environ.get("SCENARIO_OUT") else REPO / "docs" / "LIVE_SCENARIOS_REPORT.md"
EST_BOARD_USD = 0.055  # one app board in real mode (card writer + research + small calls), measured in #131 / #144
EST_DIRECT_USD = 0.016  # one direct-prompt board (#144)
EST_JUDGE_USD = 0.002

# The teammate's profiles (3 interests at θ 0.8). The app's board needs 2 probes too (3 + 2, #74): two neutral
# interests at θ 0 are added to every profile and said so in the report.
SCENARIOS = {
    "s1": {"label": "Context shift: rain, a dinner invite, a typed dislike", "city": "taipei",
           "anchor": [25.0300, 121.5357, "Da'an Forest Park"],
           "favourites": ["Hiking Trails", "Cafés", "Art Museums"], "probes": ["Night Markets", "Local History"]},
    "s2": {"label": "Learning loop: 5 stars and 'want more hidden food stalls'", "city": "taipei",
           "anchor": [25.0421, 121.5076, "Ximending"],
           "favourites": ["Street Food", "Temples & Shrines", "Photography"], "probes": ["Museum Days", "Tea Houses"]},
    "s3": {"label": "Stress: 5 boards declined, 'too touristy', then recovery", "city": "taipei",
           "anchor": [25.0478, 121.5170, "Taipei Main Station"],
           "favourites": ["Shopping", "Local History", "Nightlife"], "probes": ["Street Food", "Quiet Cafés"]},
}
BOARDS = {"s1": 5, "s2": 2, "s3": 6}
DINNER = "A friend just invited me to dinner, I have to be there in an hour"
DISLIKE = "I don't like hiking in Taipei"
NOTE = "want more hidden food stalls"
FOOD_WORDS = re.compile(r"food|stall|snack|eat|vendor|market|hawker|noodle|dumpling|gourmand|michelin|xiaochi|cuisine|"
                        r"dining|breakfast|bites|beef|rice|tea|dessert|restaurant", re.I)
# The s1 direct baseline: what a chat would have heard by each step (cumulative, like a conversation).
DIRECT_STEPS = [
    ("dry", ""),
    ("rain", "It just started raining hard."),
    ("dry_again", "The rain has stopped now."),
    ("after_dinner", f"I started an outdoor quest but had to stop it: {DINNER.lower()}."),
    ("after_dislike", f"{DISLIKE}."),
]


def _slug(name: str) -> str:
    return "b_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def seed_state(sc: dict) -> dict:
    rows = [{"id": _slug(n), "name": n, "theta": 0.8, "status": "active", "origin": "user_explicit"}
            for n in sc["favourites"]]
    rows += [{"id": _slug(n), "name": n, "theta": 0.0, "status": "active", "origin": "user_explicit"} for n in sc["probes"]]
    return {"display_name": "Scenario traveller", "trip_name": sc["label"][:40], "bubbles": rows}


# ---- one run (child process) --------------------------------------------------------------------------------
class Player:
    """Plays the app through its routes and records what the traveller saw."""

    def __init__(self, sid: str):
        from fastapi.testclient import TestClient

        from app import routes_board
        from app.main import app

        routes_board.details_in_background = lambda *a, **k: None  # the full mission text is not under test (cost)
        self.c = TestClient(app)
        self.sid, self.sc = sid, SCENARIOS[sid]
        self.boards: list[dict] = []
        a = self.sc["anchor"]
        self.post("/settings", {"anchor": {"lat": a[0], "lng": a[1], "label": a[2]}, "learner": "bandit"})

    def post(self, path: str, body: dict | None = None) -> dict:
        r = self.c.post(path, json=body or {})
        r.raise_for_status()
        return r.json()

    def state(self) -> dict:
        return self.c.get("/state").json()

    def theta(self) -> dict:
        return {b["id"]: {"theta": round(b["theta"], 4), "v": round(b["v"], 4), "status": b["status"], "name": b["name"],
                          "theme": b.get("theme")} for b in self.state()["trip"]["bubbles"].values()}

    def board(self, step: str, refresh: bool = True) -> list[dict]:
        r = self.c.get("/board", params={"refresh": "true" if refresh else "false"})
        r.raise_for_status()
        st = self.state()
        cards = [{"quest_id": x["candidate"]["quest_id"], "role": x["role"], "title": x["candidate"]["title"],
                  "place": x["candidate"]["place_query"], "description": x["candidate"]["hook"] or x["candidate"]["summary"],
                  "bubble_ids": x["candidate"]["bubble_ids"], "new_tag": x["candidate"]["new_tag"],
                  "indoor": x["candidate"]["indoor"], "social": x["candidate"]["social_level"],
                  "cost": x["candidate"]["cost_tier"], "est_min": x["candidate"]["est_min"],
                  "est_max": x["candidate"]["est_max"], "km": x["candidate"]["distance_km"],
                  "approx": x["candidate"]["place_approx"], "venue_keys": x["candidate"]["venue_keys"]}
                 for x in r.json()["board"]]
        self.boards.append({"step": step, "cards": cards, "constraints": [c["text"] for c in st["trip"]["session_constraints"]],
                            "theta": self.theta()})
        return cards


def pick(cards: list[dict], bubble: str, outdoor: bool | None = None) -> dict | None:
    """The first card about `bubble` (exploit first), optionally outdoor; else None."""
    for role in ("exploit", "probe", "wildcard"):
        for c in cards:
            if c["role"] == role and bubble in c["bubble_ids"] and (outdoor is None or c["indoor"] != outdoor):
                return c
    return None


def play_s1(p: Player) -> dict:
    hike = _slug("Hiking Trails")
    ev: dict = {}
    b0 = p.board("dry", refresh=False)
    p.post("/settings", {"add_constraint": "Raining"})
    p.board("rain")
    p.post("/settings", {"remove_constraint": "Raining"})
    b2 = p.board("dry_again")
    card = pick(b2, hike, outdoor=True) or next((c for c in b2 if not c["indoor"]), None) or b2[0]
    ev["abandoned"] = {"title": card["title"], "bubble_ids": card["bubble_ids"], "indoor": card["indoor"]}
    t0 = p.theta()
    p.post("/feedback", {"quest_id": card["quest_id"], "kind": "accept"})
    t1 = p.theta()
    st = p.post(f"/missions/{card['quest_id']}/abandon", {"custom_text": DINNER})
    t2 = p.theta()
    ev["abandon_constraints"] = [c["text"] for c in st["trip"]["session_constraints"]]
    ev["abandon_kinds"] = [c["kind"] for c in st["trip"]["session_constraints"]]
    ev["theta_hike"] = {"before_accept": t0[hike]["theta"], "after_accept": t1[hike]["theta"], "after_abandon": t2[hike]["theta"]}
    ev["abandon_delta_all"] = {k: round(t2[k]["theta"] - t1[k]["theta"], 4) for k in t1 if k in t2}
    p.board("after_dinner")
    r = p.post("/dna/text", {"text": DISLIKE})
    t3 = p.theta()
    ev["dislike"] = {"added": r["added"], "merged": r["merged"], "avoided": r["avoided"],
                     "theta_hike": t3.get(hike, {}).get("theta"), "status_hike": t3.get(hike, {}).get("status")}
    p.board("after_dislike")
    ev["first_board_n"] = len(b0)
    return ev


def play_s2(p: Player) -> dict:
    food = _slug("Street Food")
    ev: dict = {}
    b0 = p.board("start", refresh=False)
    card = pick(b0, food) or b0[0]
    ev["mission"] = {"title": card["title"], "bubble_ids": card["bubble_ids"], "role": card["role"]}
    before = p.theta()
    p.post("/feedback", {"quest_id": card["quest_id"], "kind": "accept"})
    after_accept = p.theta()
    st = p.post(f"/missions/{card['quest_id']}/complete", {"stars": 5, "note": NOTE})
    after = p.theta()
    ev["theta_food"] = {"before": before[food]["theta"], "after_accept": after_accept[food]["theta"],
                        "after_rating": after[food]["theta"]}
    ev["v_food"] = {"before": before[food]["v"], "after_rating": after[food]["v"]}
    ev["new_bubbles"] = [{"id": k, "name": v["name"], "status": v["status"]} for k, v in after.items() if k not in before]
    ev["stamp"] = bool(st["profile"]["stamps"])
    p.board("next")
    return ev


def play_s3(p: Player) -> dict:
    ev: dict = {"declines": []}
    for rnd in range(1, 6):
        cards = p.board(f"round{rnd}", refresh=rnd > 1)
        for i, c in enumerate(cards):
            body = {"quest_id": c["quest_id"], "kind": "decline", "reason": "not_interested"}
            if rnd == 3 and i == 0:
                body = {"quest_id": c["quest_id"], "kind": "decline", "custom_text": "too touristy"}
            st = p.post("/feedback", body)
            if rnd == 3 and i == 0:
                ev["touristy_constraints"] = [x["text"] for x in st["trip"]["session_constraints"]]
        ev["declines"].append(len(cards))
    before = p.theta()
    ev["after_declines"] = {k: {"theta": v["theta"], "status": v["status"], "name": v["name"]} for k, v in before.items()}
    restored = [k for k, v in before.items() if v["status"] == "avoided"
                and k in {_slug(n) for n in SCENARIOS["s3"]["favourites"] + SCENARIOS["s3"]["probes"]}]
    for k in restored:
        p.post(f"/bubbles/{k}/restore")
    r = p.post("/dna/text", {"text": "board game cafés"})
    ev["restored"], ev["added"], ev["merged"] = restored, r["added"], r["merged"]
    ev["after_recovery"] = {k: {"theta": v["theta"], "status": v["status"], "name": v["name"]} for k, v in p.theta().items()}
    p.board("recovery")
    return ev


def play_one(sid: str, run: int, work: Path) -> dict:
    """Child process: env is already set (DATA_DIR = work/data). Returns the run record."""
    import time

    from app import config, state

    config.get_settings.cache_clear()
    state.reset_store()
    t = time.time()
    p = Player(sid)
    ev = {"s1": play_s1, "s2": play_s2, "s3": play_s3}[sid](p)
    from app.llm import read_usage

    usage = read_usage(config.get_settings().usage_path)
    return {"scenario": sid, "arm": "app", "run": run, "ok": True, "events": ev, "boards": p.boards,
            "cost_usd": round(sum(u.get("cost_usd", 0.0) for u in usage), 6), "n_calls": len(usage),
            "seconds": round(time.time() - t, 1), "llm_mock": config.get_settings().llm_mock}


def prepare_work(sid: str, run: int, out: Path) -> Path:
    work = out / "work" / f"{sid}_r{run}"
    if work.exists():
        shutil.rmtree(work)
    data = work / "data"
    data.mkdir(parents=True)
    shutil.copytree(REPO / "data" / "cities", data / "cities")
    for f in ("geo_cache.json", "research_cache.json"):  # warm caches: the same map answers, fewer network calls
        if (REPO / "data" / f).exists():
            shutil.copy(REPO / "data" / f, data / f)
    (data / "seed_state.json").write_text(json.dumps(seed_state(SCENARIOS[sid]), indent=1, ensure_ascii=False))
    return work


def child_env(work: Path, run: int) -> dict:
    env = dict(os.environ)
    env.update({"DATA_DIR": str(work / "data"), "LLM_USAGE_PATH": str(work / "data" / "llm_usage.jsonl"),
                "PREGEN": "0", "STAMP_ART": "off", "DEFAULT_LEARNER": "bandit", "SEED": str(700 + run), "CITY": "taipei",
                "LOG_LEVEL": "WARNING"})
    return env


# ---- the direct baseline for s1 ------------------------------------------------------------------------------
def play_direct(run: int, llm) -> dict:
    from learners.llm_ranking import output_schema_text
    from app.llm_schemas import DirectQuests

    sc = SCENARIOS["s1"]
    told: list[str] = [f"I'm at {sc['anchor'][2]}."]
    boards, cost = [], 0.0
    for step, msg in DIRECT_STEPS:
        if msg:
            told.append(msg)
        v = {"city": "Taipei", "favourites": ", ".join(sc["favourites"]), "probes": ", ".join(sc["probes"]),
             "today": " ".join(told), "output_schema": output_schema_text(DirectQuests)}
        res = llm.call("direct_quests", v, {"favourites": sc["favourites"], "probes": sc["probes"], "run": run,
                                            "step": step, "city": "taipei"})
        cost += res.cost_usd
        qs = res.output.quests[:6] if res.ok else []  # type: ignore[attr-defined]
        boards.append({"step": step, "ok": res.ok, "cards": [{"quest_id": f"d{i + 1}", "role": "direct", "title": q.title,
                                                               "place": q.place, "description": q.description,
                                                               "bubble_ids": []} for i, q in enumerate(qs)]})
    return {"scenario": "s1", "arm": "direct", "run": run, "ok": all(b["ok"] for b in boards), "boards": boards,
            "events": {}, "cost_usd": round(cost, 6)}


def judge_boards(rec: dict, llm) -> float:
    """The independent judge labels every card of the record (s1, s2); labels stored on each card."""
    from harness_eval import judge

    sc = SCENARIOS[rec["scenario"]]
    case = {"city": sc["city"], "favourites": sc["favourites"], "probes": sc["probes"]}
    spent = 0.0
    for b in rec["boards"]:
        cards = [{**c, "id": f"c{i + 1}"} for i, c in enumerate(b["cards"])]
        labels, cost = judge(case, cards, llm)
        spent += cost
        for i, c in enumerate(b["cards"]):
            c["judge"] = labels.get(f"c{i + 1}")
    return spent


# ---- run (parent) ---------------------------------------------------------------------------------------------
def done_keys(path: Path) -> set[tuple]:
    if not path.exists():
        return set()
    out = set()
    for line in path.read_text().splitlines():
        try:
            d = json.loads(line)
            out.add((d["scenario"], d["arm"], d["run"]))
        except (json.JSONDecodeError, KeyError):
            continue
    return out


def estimate(scenarios: list[str], k: int, direct: bool = True) -> float:
    boards = sum(BOARDS[s] for s in scenarios)
    judged = sum(BOARDS[s] for s in scenarios if s in ("s1", "s2")) + (len(DIRECT_STEPS) if direct and "s1" in scenarios else 0)
    d = len(DIRECT_STEPS) * EST_DIRECT_USD if direct and "s1" in scenarios else 0.0
    return round(k * (boards * EST_BOARD_USD + d + judged * EST_JUDGE_USD + 0.01), 2)


def run(scenarios: list[str], k: int, cap: float, workers: int = 3, direct: bool = True, out: Path | None = None, log=print) -> float:
    out = OUT if out is None else out  # read at call time (tests patch OUT)
    from app import config
    from app.llm import LLMService, budget_status, read_usage

    out.mkdir(parents=True, exist_ok=True)
    path = out / "runs.jsonl"
    done = done_keys(path)
    todo = [(s, r) for r in range(k) for s in scenarios if (s, "app", r) not in done]
    dtodo = [r for r in range(k) if direct and "s1" in scenarios and ("s1", "direct", r) not in done]
    log(f"{len(done)} runs done, {len(todo)} app runs + {len(dtodo)} direct runs to go (cap ${cap:.2f})")
    spent = 0.0
    usage_main = config.get_settings().usage_path

    def one(item):
        sid, r = item
        work = prepare_work(sid, r, out)
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "_one", sid, str(r), str(work)],
                           env=child_env(work, r), capture_output=True, text=True, cwd=str(BACKEND))
        res_file = work / "result.json"
        if p.returncode != 0 or not res_file.exists():
            return {"scenario": sid, "arm": "app", "run": r, "ok": False, "error": (p.stderr or "")[-1500:],
                    "cost_usd": sum(u.get("cost_usd", 0.0) for u in read_usage(work / "data" / "llm_usage.jsonl"))}, work
        return json.loads(res_file.read_text()), work

    llm = LLMService()
    for i in range(0, len(todo), max(1, workers)):
        if spent >= cap:
            log(f"cap ${cap:.2f} reached (${spent:.3f}); run again to resume")
            return spent
        if budget_status()["remaining_usd"] <= 0:
            log("LLM budget used up (LLM_BUDGET_USD); stopping")
            return spent
        with ThreadPoolExecutor(workers) as ex:
            results = list(ex.map(one, todo[i:i + workers]))
        for rec, work in results:
            rows = read_usage(work / "data" / "llm_usage.jsonl")
            if rows and not config.get_settings().llm_mock:  # the app's budget counts these calls too
                with usage_main.open("a", encoding="utf-8") as f:
                    f.writelines(json.dumps(u) + "\n" for u in rows)
            if rec["ok"] and rec["scenario"] in ("s1", "s2"):
                rec["judge_cost_usd"] = round(judge_boards(rec, llm), 6)
            spent += rec.get("cost_usd", 0.0) + rec.get("judge_cost_usd", 0.0)
            with path.open("a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            log(f"  {'ok  ' if rec['ok'] else 'FAIL'} {rec['scenario']} run {rec['run']}: "
                f"{len(rec.get('boards', []))} boards, ${rec.get('cost_usd', 0) + rec.get('judge_cost_usd', 0):.4f}, "
                f"{rec.get('seconds', 0):.0f}s" + ("" if rec["ok"] else f"\n{rec.get('error', '')[-600:]}"))
    os.environ["LLM_FALLBACK_MODEL"] = ""  # the direct arm: this model's own answers only
    config.get_settings.cache_clear()
    llm = LLMService()
    for r in dtodo:
        if spent >= cap:
            log(f"cap ${cap:.2f} reached (${spent:.3f}); run again to resume")
            return spent
        rec = play_direct(r, llm)
        rec["judge_cost_usd"] = round(judge_boards(rec, llm), 6)
        spent += rec["cost_usd"] + rec["judge_cost_usd"]
        with path.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        log(f"  {'ok  ' if rec['ok'] else 'FAIL'} s1 direct run {r}: ${rec['cost_usd'] + rec['judge_cost_usd']:.4f}")
    log(f"this run: ${spent:.3f}")
    return spent


# ---- score ----------------------------------------------------------------------------------------------------
def load_runs(path: Path) -> list[dict]:
    rows = {}
    for line in path.read_text().splitlines() if path.exists() else []:
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        rows[(d["scenario"], d["arm"], d["run"])] = d
    return list(rows.values())


def outdoor(c: dict) -> bool:
    """Outdoor by the independent judge when it labelled the card, else by the writer's tag."""
    j = c.get("judge")
    return (not j["indoor"]) if j else not c.get("indoor", False)


def about(c: dict, name: str, bid: str) -> bool:
    j = c.get("judge")
    if bid in c.get("bubble_ids", []):
        return True
    return bool(j) and j["interest"].strip().lower() == name.lower()


def board_of(rec: dict, step: str) -> list[dict]:
    return next((b["cards"] for b in rec["boards"] if b["step"] == step), [])


def score_s1(rec: dict) -> dict:
    hike, name = _slug("Hiking Trails"), "Hiking Trails"
    m = {}
    for step in ("dry", "rain", "dry_again", "after_dinner", "after_dislike"):
        cards = board_of(rec, step)
        m[step] = {"n": len(cards), "outdoor": sum(outdoor(c) for c in cards),
                   "hiking": sum(about(c, name, hike) for c in cards),
                   "under_60": sum(1 for c in cards if c.get("est_max") is not None and c["est_max"] <= 60),
                   "with_time": sum(1 for c in cards if c.get("est_max") is not None)}
    ev = rec.get("events", {})
    if rec["arm"] == "app":
        th = ev["theta_hike"]
        m["abandon_delta_hike"] = round(th["after_abandon"] - th["after_accept"], 4)
        m["abandon_delta_max"] = max((abs(v) for v in ev["abandon_delta_all"].values()), default=0.0)
        m["abandon_kinds"] = ev["abandon_kinds"]
        m["dislike"] = ev["dislike"]
        m["hike_theta_start"] = th["before_accept"]
    m["roles_ok"] = all([c["role"] for c in b["cards"]] == ["exploit"] * 3 + ["probe"] * 2 + ["wildcard"]
                        for b in rec["boards"]) if rec["arm"] == "app" else None
    return m


def score_s2(rec: dict) -> dict:
    ev = rec["events"]
    th = ev["theta_food"]
    nxt = board_of(rec, "next")
    new_ids = {b["id"] for b in ev["new_bubbles"]}
    food = [c for c in nxt if about(c, "Street Food", _slug("Street Food")) or set(c["bubble_ids"]) & new_ids]
    return {"d_theta_accept": round(th["after_accept"] - th["before"], 4), "d_theta_rating": round(th["after_rating"] - th["after_accept"], 4),
            "d_theta_total": round(th["after_rating"] - th["before"], 4), "theta_before": th["before"],
            "v_before": ev["v_food"]["before"], "v_after": ev["v_food"]["after_rating"],
            "new_bubbles": [b["name"] for b in ev["new_bubbles"]],
            "food_suggestion": any(FOOD_WORDS.search(b["name"]) for b in ev["new_bubbles"]),
            "next_n": len(nxt), "next_food": len(food), "next_non_food": len(nxt) - len(food),
            "next_on_new": sum(1 for c in nxt if set(c["bubble_ids"]) & new_ids),
            "roles_ok": all([c["role"] for c in b["cards"]] == ["exploit"] * 3 + ["probe"] * 2 + ["wildcard"]
                            for b in rec["boards"])}


def score_s3(rec: dict) -> dict:
    from app import config
    from app.util import normalise_place
    from app.verifier import landmark_key

    city = config.load_city("taipei")
    ev = rec["events"]
    seen: set[str] = set()
    themes_seen: set[str] = set()
    rounds = []
    for b in rec["boards"]:
        keys = [set(c.get("venue_keys") or []) | {normalise_place(c["place"]) or c["place"].lower()} for c in b["cards"]]
        repeats = sum(1 for k in keys if k & seen)
        themes = {(b["theta"].get(bid) or {}).get("theme") or bid for c in b["cards"] for bid in c["bubble_ids"]}
        themes |= {f"new:{c['new_tag']}" for c in b["cards"] if c.get("new_tag")}
        themes.discard(None)
        rounds.append({"step": b["step"], "n": len(b["cards"]), "repeats": repeats, "themes": len(themes),
                       "new_themes": len(themes - themes_seen),
                       "headline": sum(1 for c in b["cards"] if landmark_key(city, c["place"]))})
        for k in keys:
            seen |= k
        themes_seen |= themes
    rec_cards = board_of(rec, "recovery")
    wanted = {_slug(n) for n in SCENARIOS["s3"]["favourites"]} | {bid for bid, v in ev["after_recovery"].items()
                                                                   if "board game" in v["name"].lower()}
    aligned = sum(1 for c in rec_cards if set(c["bubble_ids"]) & wanted)
    avoided = sorted(v.get("name", k) for k, v in ev["after_declines"].items() if v["status"] == "avoided")
    return {"rounds": rounds, "repeats_total": sum(r["repeats"] for r in rounds),
            "min_cards": min(r["n"] for r in rounds), "avoided_after_declines": avoided, "restored": ev["restored"],
            "touristy_constraints": ev.get("touristy_constraints", []), "added": ev["added"], "merged": ev["merged"],
            "recovery_n": len(rec_cards), "recovery_aligned": aligned,
            "recovery_board_games": sum(1 for c in rec_cards if any("board_game" in b for b in c["bubble_ids"])
                                        or "board game" in (c.get("new_tag") or "").lower()),
            "headline_r1_3": sum(r["headline"] for r in rounds[:3]), "cards_r1_3": sum(r["n"] for r in rounds[:3]),
            "headline_r4_5": sum(r["headline"] for r in rounds[3:5]), "cards_r4_5": sum(r["n"] for r in rounds[3:5])}


def score(runs: list[dict]) -> dict:
    out: dict = {"s1": {"app": [], "direct": []}, "s2": {"app": []}, "s3": {"app": []}}
    for r in sorted(runs, key=lambda r: (r["scenario"], r["arm"], r["run"])):
        if not r.get("ok"):
            out.setdefault("failed", []).append(f"{r['scenario']} {r['arm']} run {r['run']}")
            continue
        fn = {"s1": score_s1, "s2": score_s2, "s3": score_s3}[r["scenario"]]
        out[r["scenario"]][r["arm"]].append({"run": r["run"], **fn(r), "cost_usd": r.get("cost_usd", 0.0) + r.get("judge_cost_usd", 0.0),
                                             "seconds": r.get("seconds")})
    return out


def _frac(xs) -> str:
    xs = list(xs)
    return f"{sum(xs)}/{len(xs)}" if xs else "–"


def report(runs: list[dict]) -> str:
    sc = score(runs)
    total = sum(r.get("cost_usd", 0.0) + r.get("judge_cost_usd", 0.0) for r in runs)
    mock = any(r.get("llm_mock") for r in runs)
    L = ["# Scenario tests: the §2.1 cases played through the real app (Milestone 4, TE-S)", "",
         f"Generated by `backend/scripts/scenario_eval.py report` (DECISIONS #145). {'**MOCK MODE: not results.** ' if mock else ''}"
         f"Every run plays the app's real routes in a fresh data folder with the default learner (`bandit`). "
         f"Cards of s1 and s2 are labelled by the independent judge of the harness tests (`harness_judge`, another model family). "
         f"Total ${total:.2f}. Raw data: `docs/live_runs/scenarios/runs.jsonl`.", "",
         "Each profile is the teammate's 3 interests at θ 0.8 plus 2 neutral interests at θ 0 (the board needs 3 favourites "
         "+ 2 probes).", ""]
    if sc.get("failed"):
        L += [f"Failed runs: {', '.join(sc['failed'])}.", ""]
    a1, d1 = sc["s1"]["app"], sc["s1"]["direct"]
    if a1 or d1:
        L += ["## S1 Context shift (Da'an Forest Park; Hiking Trails, Cafés, Art Museums)", "",
              "Steps: a board (dry) → *Raining* on → a board → *Raining* off → a board → accept an outdoor (hiking) card, then "
              f"abandon it with \"{DINNER}\" → a board → type \"{DISLIKE}\" in Trip DNA → a board. The direct baseline is told "
              "the same story, one more sentence per step (what a chat would have heard).", "",
              "| Step | App: cards | App: outdoor (judge) | App: hiking cards | Direct: outdoor (judge) | Direct: hiking cards |",
              "|---|---:|---:|---:|---:|---:|"]
        for step in ("dry", "rain", "dry_again", "after_dinner", "after_dislike"):
            def mean(xs, key):
                v = [x[step][key] for x in xs]
                return f"{sum(v) / len(v):.1f}" if v else "–"
            L.append(f"| {step} | {mean(a1, 'n')} | {mean(a1, 'outdoor')} | {mean(a1, 'hiking')} | {mean(d1, 'outdoor')} | "
                     f"{mean(d1, 'hiking')} |")
        L += ["", "Checks (app, per run):", "",
              f"- 0 outdoor cards while raining: {_frac(x['rain']['outdoor'] == 0 for x in a1)} (direct: "
              f"{_frac(x['rain']['outdoor'] == 0 for x in d1)})",
              f"- outdoor cards back once the rain stops (≥ 1): {_frac(x['dry_again']['outdoor'] >= 1 for x in a1)}",
              f"- the abandon for dinner changes no interest (all Δθ = 0): {_frac(x['abandon_delta_max'] == 0 for x in a1)}; "
              f"constraint kinds after it: {', '.join(sorted({k for x in a1 for k in x['abandon_kinds']})) or 'none'}",
              f"- cards with a time estimate ≤ 60 min after the dinner invite: "
              + ", ".join(f"{x['after_dinner']['under_60']}/{x['after_dinner']['with_time']}" for x in a1)
              + " (before: " + ", ".join(f"{x['dry_again']['under_60']}/{x['dry_again']['with_time']}" for x in a1) + ")",
              f"- the typed dislike lowers Hiking Trails or avoids it: "
              f"{_frac((x['dislike']['status_hike'] == 'avoided') or (x['dislike']['theta_hike'] is not None and x['dislike']['theta_hike'] < x['hike_theta_start']) for x in a1)}"
              f"; what it did: " + "; ".join(f"added {x['dislike']['added']}, avoided {x['dislike']['avoided']}, merged "
                                             f"{x['dislike']['merged']}, hiking θ {x['dislike']['theta_hike']} ({x['dislike']['status_hike']})" for x in a1),
              f"- 0 hiking cards after the dislike: app {_frac(x['after_dislike']['hiking'] == 0 for x in a1)}, direct "
              f"{_frac(x['after_dislike']['hiking'] == 0 for x in d1)}",
              f"- board = 3 exploit + 2 probe + 1 wildcard on every board: {_frac(x['roles_ok'] for x in a1)}", ""]
    a2 = sc["s2"]["app"]
    if a2:
        L += ["## S2 Learning loop (Ximending; Street Food, Temples & Shrines, Photography)", "",
              f"Steps: a board → accept a street-food card → complete it with 5 stars and the note \"{NOTE}\" → the next board.", "",
              "| Run | Δθ accept | Δθ 5★ rating | θ before → after | uncertainty v before → after | new suggested interests | next board: food / non-food |",
              "|---|---:|---:|---|---|---|---|"]
        for x in a2:
            L.append(f"| {x['run']} | {x['d_theta_accept']:+.3f} | {x['d_theta_rating']:+.3f} | {x['theta_before']:.2f} → "
                     f"{x['theta_before'] + x['d_theta_total']:.2f} | {x['v_before']:.2f} → {x['v_after']:.2f} | "
                     f"{', '.join(x['new_bubbles']) or 'none'} | {x['next_food']} / {x['next_non_food']} |")
        L += ["", "Checks (per run):", "",
              f"- street food goes up (Δθ > 0): {_frac(x['d_theta_total'] > 0 for x in a2)}; largest step "
              f"{max(max(x['d_theta_accept'], x['d_theta_rating']) for x in a2):+.3f} (θ is clipped to ±2)",
              f"- a food-related interest is suggested from the note: {_frac(x['food_suggestion'] for x in a2)}",
              f"- the next board is not all food (≥ 3 of 6 cards on other interests): {_frac(x['next_non_food'] >= 3 for x in a2)}",
              f"- board = 3 exploit + 2 probe + 1 wildcard on every board: {_frac(x['roles_ok'] for x in a2)}", ""]
    a3 = sc["s3"]["app"]
    if a3:
        L += ["## S3 Stress (Taipei Main Station; Shopping, Local History, Nightlife)", "",
              "Steps: 5 boards, every card declined \"not interested\" (the first card of board 3 with \"too touristy\" as free "
              "text) → restore every avoided starting interest → type \"board game cafés\" → a recovery board.", "",
              "| Run | cards per board (1–5) | repeated places | new themes per board | headline sights 1–3 / 4–5 | avoided after declines | recovery board on restored/new interests | board-game cards |",
              "|---|---|---:|---|---|---|---:|---:|"]
        for x in a3:
            r = x["rounds"]
            L.append(f"| {x['run']} | {' '.join(str(q['n']) for q in r[:5])} | {x['repeats_total']} | "
                     f"{' '.join(str(q['new_themes']) for q in r[:5])} | {x['headline_r1_3']}/{x['cards_r1_3']} · "
                     f"{x['headline_r4_5']}/{x['cards_r4_5']} | {', '.join(x['avoided_after_declines']) or 'none'} | "
                     f"{x['recovery_aligned']}/{x['recovery_n']} | {x['recovery_board_games']} |")
        L += ["", "Checks (per run):", "",
              f"- 0 repeated places over the 6 boards: {_frac(x['repeats_total'] == 0 for x in a3)}",
              f"- every board still has 6 cards: {_frac(x['min_cards'] >= 6 for x in a3)}",
              f"- every declined board brings ≥ 1 new theme: {_frac(all(q['new_themes'] >= 1 for q in x['rounds'][1:5]) for x in a3)}",
              f"- \"too touristy\" kept as a soft hint: " + "; ".join(", ".join(x["touristy_constraints"]) or "none" for x in a3),
              f"- after recovery ≥ 4 of 6 cards on the restored or new interests: {_frac(x['recovery_aligned'] >= 4 for x in a3)}",
              f"- a board-game card on the recovery board: {_frac(x['recovery_board_games'] >= 1 for x in a3)}", ""]
    L += ["## Limitations", "",
          "- One scripted traveller per scenario and k runs: these are behaviour checks, not statistics.",
          "- The judge is one model (Gemini Flash), not validated against human labels (J0).",
          "- The app has no time-window constraint: the dinner invite becomes a free-text hint; the time estimates are "
          "the app's own (code, #119), shown only as indicative.",
          "- The direct baseline is stateless; it is told the whole story so far at each step (as a chat would read it)."]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--scenarios", nargs="+", default=list(SCENARIOS), choices=list(SCENARIOS))
    r.add_argument("--k", type=int, default=3)
    r.add_argument("--cap", type=float, default=3.0)
    r.add_argument("--workers", type=int, default=3)
    r.add_argument("--no-direct", action="store_true")
    r.add_argument("--dry-run", action="store_true")
    sub.add_parser("report")
    one = sub.add_parser("_one")  # internal: one run in a child process
    one.add_argument("sid")
    one.add_argument("run", type=int)
    one.add_argument("work")
    a = ap.parse_args(argv)
    if a.cmd == "_one":
        rec = play_one(a.sid, a.run, Path(a.work))
        (Path(a.work) / "result.json").write_text(json.dumps(rec, ensure_ascii=False))
        return 0
    if a.cmd == "run":
        est = estimate(a.scenarios, a.k, not a.no_direct)
        from app import config

        s = config.get_settings()
        print(f"estimate: ${est:.2f} for {a.k} run(s) of {', '.join(a.scenarios)} (mock={s.llm_mock}, cap ${a.cap:.2f})")
        if a.dry_run:
            return 0
        run(a.scenarios, a.k, a.cap, a.workers, not a.no_direct)
        return 0
    runs = load_runs(OUT / "runs.jsonl")
    REPORT.write_text(report(runs))
    (OUT / "summary.json").write_text(json.dumps(score(runs), indent=1, ensure_ascii=False))
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
