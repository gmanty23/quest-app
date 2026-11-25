"""Live smoke run (Phase 2 P5): REAL OpenRouter calls (and real Nominatim if GEO_MOCK=0). Costs money, about $0.004.

    cd backend && python scripts/live_smoke.py [--boards 3] [--no-write]

What it does, on a TEMPORARY copy of the state (the real data/events.jsonl is never touched):
  1. board 1 (a fresh `build_board`)
  2. the traveller declines card 1 ("not interested"); the next board is PRE-GENERATED in the background, then served
     as on Refresh (measures what pre-generation saves)
  3. more boards with `build_board` until --boards is reached
  4. opens the full mission (`quest_details`) of one card
and prints / writes `docs/LIVE_RUN_REPORT.md`: cards per role, drops per funnel stage, retries, latency per step and per
call type, tokens and cost per call type, cost per board, budget left. Usage goes to the REAL data/llm_usage.jsonl, so it
counts against LLM_BUDGET_USD. No key, no .env values other than model ids and switches are printed or written.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
REAL_DATA = REPO / "data"
TEST_SEED = BACKEND / "tests" / "fixtures" / "seed_state.json"
REAL_USAGE = REAL_DATA / "llm_usage.jsonl"
REPORT = REPO / "docs" / "LIVE_RUN_REPORT.md"
sys.path.insert(0, str(BACKEND))


def prepare_temp_state(real_usage: bool = True) -> Path:
    tmp = Path(tempfile.mkdtemp(prefix="quest-smoke-")) / "data"
    tmp.mkdir(parents=True)
    shutil.copytree(REAL_DATA / "cities", tmp / "cities")
    shutil.copy(TEST_SEED, tmp / "seed_state.json")  # a trip with interests (the committed seed is blank, DECISIONS #89)
    if (REAL_DATA / "geo_cache.json").exists():  # the geocode cache is reused (read-only copy): fewer Nominatim calls
        shutil.copy(REAL_DATA / "geo_cache.json", tmp / "geo_cache.json")
    os.environ["DATA_DIR"] = str(tmp)
    global REAL_USAGE
    if real_usage:
        os.environ["LLM_USAGE_PATH"] = str(REAL_USAGE)
    else:  # tests: keep the usage of a mock run out of the real log
        REAL_USAGE = tmp / "llm_usage.jsonl"
        os.environ["LLM_USAGE_PATH"] = str(REAL_USAGE)
    return tmp


def keep_geo_cache(tmp: Path, real: Path | None = None) -> int:
    """Merge a live run's geocode lookups back into the real cache (DECISIONS #116): without it every run repeats the same
    Photon lookups, and bursts of them got our IP refused. Adds only what the real cache lacks or holds under older rules;
    failed lookups were never cached. Returns how many entries were added."""
    import json as _json

    from app.verifier import cache_valid

    real = real or REAL_DATA / "geo_cache.json"
    src = tmp / "geo_cache.json"
    if not src.exists():
        return 0
    try:
        new = _json.loads(src.read_text(encoding="utf-8"))
        old = _json.loads(real.read_text(encoding="utf-8")) if real.exists() else {}
    except (OSError, ValueError):
        return 0
    add = {k: v for k, v in new.items() if cache_valid(v) and (k not in old or not cache_valid(old[k]))}
    if add:
        part = real.with_suffix(".tmp")
        part.write_text(_json.dumps({**old, **add}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(part, real)
    return len(add)


class UsageWindow:
    """Rows appended to the real usage log since `start()`."""

    def __init__(self) -> None:
        self.offset = 0

    def start(self) -> None:
        self.offset = REAL_USAGE.stat().st_size if REAL_USAGE.exists() else 0

    def rows(self) -> list[dict]:
        if not REAL_USAGE.exists():
            return []
        with open(REAL_USAGE, "rb") as f:
            f.seek(self.offset)
            return [json.loads(x) for x in f.read().splitlines() if x.strip()]


def board_summary(ev, rows: list[dict], wall: float, label: str) -> dict:
    roles = Counter(c.role for c in ev.cards)
    drops = Counter(a["stage"] for a in ev.audit if a["status"] == "dropped")
    reasons = Counter(a["reason"] for a in ev.audit if a["status"] == "dropped")
    llm_lat = sum(r["latency_s"] for r in rows)
    return {
        "label": label, "cards": len(ev.cards), "roles": dict(roles), "written": len(ev.audit),
        "kept": sum(1 for a in ev.audit if a["status"] == "kept"), "drops": dict(drops), "reasons": dict(reasons),
        "not_found": [a["place_query"] for a in ev.audit if a["status"] == "dropped" and a["reason"] == "place not found"],
        "retry": ev.retry, "wildcard": next((c.candidate.new_tag for c in ev.cards if c.role == "wildcard"), None),
        "wildcard_note": ev.wildcard_note, "note": ev.note, "board_latency_s": round(ev.latency_s, 2),
        "wall_s": round(wall, 2), "llm_latency_s": round(llm_lat, 2), "other_latency_s": round(max(0.0, ev.latency_s - llm_lat), 2),
        "cost_usd": round(sum(r.get("cost_usd", 0.0) for r in rows), 6), "calls": [r["call_type"] for r in rows],
        "failed_attempts": sum(1 for r in rows if not r.get("ok")),
        "titles": [(c.role, c.candidate.title, c.candidate.osm_name or c.candidate.place_query) for c in ev.cards],
        "sources": dict(Counter(a.get("source") for a in ev.audit if a["status"] == "kept")),
        "inferred": sum(1 for c in ev.cards if c.candidate.inferred_bubble_ids),
        "interests_per_card": [len(c.candidate.bubble_ids) for c in ev.cards],
    }


def per_call(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = defaultdict(lambda: {"n": 0, "pt": 0, "ct": 0, "rt": 0, "cost": 0.0, "lat": [], "failed": 0})
    for r in rows:
        d = out[r["call_type"]]
        d["n"] += 1
        d["pt"] += r.get("prompt_tokens", 0)
        d["ct"] += r.get("completion_tokens", 0)
        d["rt"] += r.get("reasoning_tokens") or 0  # hidden thinking, part of the output tokens
        d["cost"] += r.get("cost_usd", 0.0)
        d["lat"].append(r.get("latency_s", 0.0))
        d["failed"] += 0 if r.get("ok") else 1
    return dict(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--boards", type=int, default=3)
    ap.add_argument("--no-write", action="store_true", help="print only, do not write docs/LIVE_RUN_REPORT.md")
    ap.add_argument("--mock-ok", action="store_true", help="(tests only) allow LLM_MOCK=1; never writes the report")
    ap.add_argument("--anchor", default="Taipei 101", help="set 'I'm near…' to this landmark (distances get checked); '' = none")
    ap.add_argument("--mobility", default="city", choices=["street", "neighbourhood", "city", "region"])
    args = ap.parse_args(argv)
    if args.mock_ok:
        args.no_write = True
    tmp = prepare_temp_state(real_usage=not args.mock_ok)

    from app import config, state
    from app.board import build_board
    from app.details import ensure_details
    from app.flows import record_feedback
    from app.llm import budget_status
    from app.pregen import pregenerate, take_pregenerated

    s = config.get_settings()
    if not args.mock_ok and (s.llm_mock or not s.has_key):
        print("Refusing: the smoke run needs LLM_MOCK=0 and OPENROUTER_API_KEY in backend/.env")
        return 2
    before = budget_status(s)
    if before["remaining_usd"] < s.live_min_remaining_usd:
        print(f"Refusing: ${before['remaining_usd']:.2f} left is below LIVE_MIN_REMAINING_USD (${s.live_min_remaining_usd:.2f})")
        return 2
    print(f"Smoke run: {args.boards} boards + 1 mission | cards {s.llm_card_model or s.llm_model}, missions {s.llm_mission_model or s.llm_model}, other {s.llm_model} "
          f"(fallback {s.llm_fallback_model}) | "
          f"GEO_MOCK={int(s.geo_mock)} | budget left ${before['remaining_usd']:.4f} | temp state {tmp}")

    store = state.get_store()
    from app.models import Anchor, SettingChangeEvent
    lm = next((x for x in config.load_city(s.city)["landmarks"] if x["name"] == args.anchor), None) if args.anchor else None
    if lm:
        store.emit(SettingChangeEvent(setting="anchor", value=Anchor(lat=lm["lat"], lng=lm["lng"], label=lm["name"]).model_dump()))
    if args.mobility != "city":
        store.emit(SettingChangeEvent(setting="mobility", value=args.mobility))
    win, all_win = UsageWindow(), UsageWindow()
    all_win.start()
    boards: list[dict] = []

    def timed_board(label: str) -> None:
        win.start()
        t0 = time.perf_counter()
        ev = build_board(store)
        boards.append(board_summary(ev, win.rows(), time.perf_counter() - t0, label))
        print(f"  {label}: {len(ev.cards)} cards in {boards[-1]['wall_s']} s, ${boards[-1]['cost_usd']}")

    timed_board("board 1 (fresh)")
    pregen = None
    if args.boards >= 2:  # the traveller answers, the next board is prepared in the background, then Refresh
        first = store.state.board[0].candidate.quest_id
        record_feedback(store, first, "decline", reason="not_interested")
        win.start()
        t0 = time.perf_counter()
        ok = pregenerate(store)
        prep_s = time.perf_counter() - t0
        rows = win.rows()
        t1 = time.perf_counter()
        ev = take_pregenerated(store) if ok else None
        serve_s = time.perf_counter() - t1
        if ev is None:
            timed_board("board 2 (pre-generation failed; fresh)")
        else:
            b = board_summary(ev, rows, prep_s, "board 2 (pre-generated)")
            b["served_in_s"] = round(serve_s, 4)
            boards.append(b)
            pregen = {"prepare_s": round(prep_s, 2), "serve_s": round(serve_s, 4)}
            print(f"  board 2: prepared in the background in {prep_s:.1f} s, served on Refresh in {serve_s * 1000:.1f} ms")
    for i in range(3, args.boards + 1):
        timed_board(f"board {i} (fresh)")

    target = next((c for c in store.state.board if c.role == "exploit"), store.state.board[0]).candidate
    win.start()
    t0 = time.perf_counter()
    dev = ensure_details(store, target.quest_id)
    det_s = time.perf_counter() - t0
    det_rows = win.rows()
    t1 = time.perf_counter()
    again = ensure_details(store, target.quest_id)
    cached_s = time.perf_counter() - t1
    d = dev.details if dev else None
    mission = {
        "title": target.title, "place": target.osm_name or target.place_query, "wall_s": round(det_s, 2),
        "cached_open_ms": round(cached_s * 1000, 2), "second_open_called_ai": again is not None,
        "cost_usd": round(sum(r.get("cost_usd", 0.0) for r in det_rows), 6), "steps": len(d.subquests) if d else 0,
        "notes": Counter(n.type for n in d.field_notes) if d else {}, "phrases": sum(1 for n in d.field_notes if n.phrase_zh) if d else 0,
        "lore": d.lore if d else "", "sample_notes": [(n.type, n.title, n.text, n.phrase_zh, n.phrase_pinyin, n.phrase_en) for n in d.field_notes] if d else [],
    }
    print(f"  mission: {mission['title']} in {mission['wall_s']} s, ${mission['cost_usd']}; second open {mission['cached_open_ms']} ms")

    rows = all_win.rows()
    after = budget_status(config.get_settings())
    anchor = store.state.trip.anchor
    report = render_report(s, boards, pregen, mission, per_call(rows), rows, before, after, store.state.trip.mobility,
                           anchor.label if anchor else None)
    print("\n" + report)
    if not args.mock_ok:
        print(f"geocode cache: {keep_geo_cache(tmp)} new entries kept in data/geo_cache.json")
    if not args.no_write:
        REPORT.write_text(report, encoding="utf-8")
        print(f"written: {REPORT.relative_to(REPO)}")
    return 0


def render_report(s, boards, pregen, mission, calls, rows, before, after, store_mobility="city", anchor_label=None) -> str:
    from app.llm import CALLS

    total = sum(r.get("cost_usd", 0.0) for r in rows)
    fresh = [b for b in boards if "pre-generated" not in b["label"]]
    L = [
        "# Live run report (Phase 2 P5)",
        "",
        f"> Generated by `backend/scripts/live_smoke.py` on {time.strftime('%d %b %Y %H:%M')} on branch `task/phase2-real-ai`. "
        "REAL OpenRouter calls on a temporary copy of the state; usage logged to `data/llm_usage.jsonl`. No secrets in this file.",
        "",
        "## Setup",
        f"- Models: cards `{s.llm_card_model or s.llm_model}`, missions `{s.llm_mission_model or s.llm_model}`, other calls `{s.llm_model}` (fallback `{s.llm_fallback_model}`); `GEO_MOCK={int(s.geo_mock)}` "
        f"({'landmark list only' if s.geo_mock else 'real OpenStreetMap Nominatim + cache'}); city `{s.city}`; learner `passthrough`.",
        f"- Place lookup: `GEOCODER={s.geocoder}` (parallel {s.geo_parallel}, Nominatim fallback budget {s.geo_fallback_budget_s:g} s); "
        f"\"How far will you go?\" = `{store_mobility}`; anchor = {anchor_label or 'none'}.",
        f"- Prompts: {', '.join(f'{k}.{v.version}' for k, v in CALLS.items() if k.startswith('quest'))}. Budget: ${before['spent_usd']:.4f} spent before, "
        f"${after['spent_usd']:.4f} after, of ${after['budget_usd']:.2f} (${after['remaining_usd']:.4f} left).",
        "",
        "## Summary",
        f"- **This run cost ${total:.4f}** over {len(rows)} LLM requests ({sum(1 for r in rows if not r.get('ok'))} failed attempts).",
    ]
    if fresh:
        L.append(f"- **A fresh board** took {min(b['wall_s'] for b in fresh)}–{max(b['wall_s'] for b in fresh)} s "
                 f"and cost ${min(b['cost_usd'] for b in fresh):.4f}–${max(b['cost_usd'] for b in fresh):.4f}.")
    if pregen:
        L.append(f"- **Pre-generation works**: the next board was prepared in the background in {pregen['prepare_s']} s and served on "
                 f"Refresh in {pregen['serve_s'] * 1000:.1f} ms.")
    L.append(f"- **A full mission** (`quest_details`) took {mission['wall_s']} s and ${mission['cost_usd']:.4f}; opening it again took "
             f"{mission['cached_open_ms']} ms {'with NO AI call' if not mission['second_open_called_ai'] else '(it called the AI again: a bug)'}.")
    L += ["", "## Boards", "",
          "| board | cards (exploit / probe / wildcard) | written → kept | dropped by stage | retry | wildcard | latency (LLM / rest) | places found via | interests per card (cards with matched ones) | cost |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for b in boards:
        r = b["roles"]
        retry = "no" if not b["retry"] else f"asked {b['retry'].get('missing')}, got {b['retry'].get('returned')}"
        drops = ", ".join(f"{k} {v}" for k, v in b["drops"].items()) or "none"
        lat = f"{b['wall_s']} s ({b['llm_latency_s']} / {b['other_latency_s']})"
        L.append(f"| {b['label']} | {b['cards']} ({r.get('exploit', 0)} / {r.get('probe', 0)} / {r.get('wildcard', 0)}) | "
                 f"{b['written']} → {b['kept']} | {drops} | {retry} | {b['wildcard'] or b['wildcard_note'] or '–'} | {lat} | "
                 f"{', '.join(f'{k} {v}' for k, v in b['sources'].items()) or '–'} | {b['interests_per_card']} ({b['inferred']}) | ${b['cost_usd']:.4f} |")
    L += ["", "\"rest\" = geocoding (Nominatim at ≤ 1 request/s, cached), distances, the learner and bookkeeping.", "",
          "Drop reasons:"]
    reasons = Counter()
    for b in boards:
        reasons.update(b["reasons"])
    L += [f"- {k}: {v}" for k, v in reasons.most_common()] or ["- none"]
    L += ["", "Cards shown:"]
    for b in boards:
        L.append(f"- {b['label']}: " + "; ".join(f"[{role}] {t} @ {p}" for role, t, p in b["titles"]))
    L += ["", "## Calls by type", "", "| call | requests | failed | prompt tokens | output tokens | latency mean / max | cost |", "|---|---|---|---|---|---|---|"]
    for k, d in sorted(calls.items()):
        lat = d["lat"]
        L.append(f"| {k} | {d['n']} | {d['failed']} | {d['pt']} | {d['ct']} | {sum(lat) / len(lat):.1f} / {max(lat):.1f} s | ${d['cost']:.5f} |")
    L += ["", "## The mission that was opened", "",
          f"**{mission['title']}** at {mission['place']}: {mission['steps']} steps, notes {dict(mission['notes'])}, "
          f"{mission['phrases']} with a Chinese phrase.", "", f"> {mission['lore']}", ""]
    for t, title, text, zh, py, en in mission["sample_notes"]:
        L.append(f"- **{t} · {title}**: {text}" + (f" — {zh} ({py}): “{en}”" if zh else ""))
    L += ["", "## Notes for the team", "",
          "- Every number above is from one run; latency varies with OpenRouter load. Re-run with `cd backend && python scripts/live_smoke.py`.",
          "- The content (titles, lore, notes) comes from DRAFT prompts; prompt review is a separate task.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    raise SystemExit(main())
