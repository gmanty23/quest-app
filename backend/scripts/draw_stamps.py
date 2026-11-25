"""Draw the AI pictures of the latest stamps with the REAL image model (DECISIONS #126, #127). Costs money.

    cd backend && LLM_MOCK=0 python scripts/draw_stamps.py --stamps 3 [--image-model <id>] [--dry-run]

Works on the REAL state (data/events.jsonl): each picture is a STAMP_ART_ADDED event, exactly as the journal's "Draw
again" button would add it. STOP THE BACKEND FIRST (the running server keeps its own copy of the state in memory and
would not see these events), then start it again and open Passport. About $0.04 per picture (STAMP_IMAGE_MODEL); usage
goes to data/llm_usage.jsonl and counts against LLM_BUDGET_USD. Stops after the first picture if that one fails, so a
wrong reply format costs one call, not all of them. No key or .env value other than the model id is printed.

`--image-model` A/Bs another image model for this run only (STAMP_IMAGE_MODEL). A redraw replaces the stamp's variant in
the app, but the earlier picture file stays in data/photos/<trip_id>/ (content-addressed), and every file name drawn is
printed so both models' pictures can be compared side by side. The Developer Mode switch (#128) is ignored: running
this script is the explicit choice to draw.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

PRICE_PER_PICTURE = 0.04  # gemini-3.1-flash-lite-image, OpenRouter, checked 23 Nov 2026 (for the estimate only)


def last_usage_row(path: Path) -> dict:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {}
    return json.loads(lines[-1]) if lines else {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stamps", type=int, default=3, help="how many of the latest stamps (default 3)")
    ap.add_argument("--modes", nargs="+", default=["full"], choices=["full"], help="only full since #131")
    ap.add_argument("--image-model", help="the image model for this run only (STAMP_IMAGE_MODEL); A/B tests")
    ap.add_argument("--price", type=float, default=PRICE_PER_PICTURE, help="$ per picture, for the estimate only")
    ap.add_argument("--dry-run", action="store_true", help="list what would be drawn and the estimate; no call")
    args = ap.parse_args(argv)

    import os

    if args.image_model:
        os.environ["STAMP_IMAGE_MODEL"] = args.image_model
    from app import config, state
    from app.llm import budget_status
    from app.stamp_art import generate_stamp_art

    config.get_settings.cache_clear()
    s = config.get_settings()
    store = state.get_store()
    stamps = store.state.profile.stamps[-args.stamps:]
    jobs = [(st, m) for st in stamps for m in args.modes]
    print(f"{len(jobs)} picture(s) for {len(stamps)} stamp(s) | model {s.stamp_image_model} | "
          f"estimate ~${len(jobs) * args.price:.2f}")
    for st, m in jobs:
        print(f"  - {m:6s} {st.title} ({st.city})")
    if args.dry_run or not jobs:
        return 0
    if s.llm_mock or not s.has_key:
        print("Refusing: real pictures need LLM_MOCK=0 and OPENROUTER_API_KEY in backend/.env")
        return 2
    before = budget_status(s)
    if before["remaining_usd"] < s.live_min_remaining_usd:
        print(f"Refusing: ${before['remaining_usd']:.2f} left is below LIVE_MIN_REMAINING_USD (${s.live_min_remaining_usd:.2f})")
        return 2

    ok = 0
    for i, (st, m) in enumerate(jobs):
        drawn = generate_stamp_art(store, st.quest_id, m, redraw=True)
        row = last_usage_row(s.usage_path)
        if drawn:
            ok += 1
            name = next(x for x in store.state.profile.stamps if x.quest_id == st.quest_id).art.get(m, "")
            print(f"  ok   {m:6s} {st.title}: {name}")
        else:
            print(f"  FAIL {m:6s} {st.title}: {row.get('error', 'no picture')}")
            if i == 0:
                print("Stopping after the first failure (see data/llm_usage.jsonl).")
                break
    after = budget_status(config.get_settings())
    print(f"{ok}/{len(jobs)} drawn | this run ${after['spent_usd'] - before['spent_usd']:.4f} | "
          f"budget left ${after['remaining_usd']:.4f}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
