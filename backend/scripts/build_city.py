"""Team tool (needs network, NOT run in CI): build data/cities/<key>.json for a curated city.

    python backend/scripts/build_city.py tokyo             # cities listed in backend/scripts/cities.json
    python backend/scripts/build_city.py --all
    python backend/scripts/build_city.py tokyo --dry-run   # print the landmarks, write nothing
    python backend/scripts/build_city.py taipei tokyo --photos   # only add / refresh the landmark photos

For each city: the centre from a map lookup (Photon, or the manifest's `center`); the map box = centre ± radius_km.
Landmarks come from two sources:
  - `include` (hand-picked, kept first, in order): a Wikipedia title, or an object {wiki?, name?, query?, local?,
    aliases?, indoor?, lat?, lng?}. Coordinates: hand-checked `lat`/`lng`, else Wikipedia (primary or secondary), else
    a map search of `query`/`name` inside the box; the local-language title (Wikipedia langlinks) or `local` becomes an alias.
  - `auto_picks` (default 30 without `include`, 0 with it): Wikipedia's nearby search over a grid covering the box,
    only real places inside the box (stations, streets, districts, schools... are filtered out by their description),
    ranked by article length (a proxy for how notable a place is), minus the titles in `exclude`.
Each landmark gets an `indoor` flag (keyword rule unless given), a neighbourhood (reverse map lookup), aliases, and a
`photo`: the free lead image of its Wikipedia article with its Commons credit, kept only when the article is in the city
. Facts, coordinates and photos come from code and open data, never from the AI.

Wikipedia and Photon need a User-Agent with contact details: it is read from NOMINATIM_USER_AGENT (backend/.env),
the same setting the app's research uses. Check the result by hand (scripts/check_landmarks.py) before committing.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.city_builder import (  # noqa: E402, F401  (shared with the app's city search; tests use them from here)
    N_LANDMARKS, add_photos, box_from_center, build, build_includes, city_json, clean_name, fetch_photos, grid_points, in_box,
    include_entries, include_row, is_indoor, is_place, landmark_titles, pick_landmarks)

MANIFEST = Path(__file__).resolve().parent / "cities.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("keys", nargs="*", help="city keys from backend/scripts/cities.json")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="print the landmarks, write nothing")
    ap.add_argument("--photos", action="store_true",
                    help="only add or refresh the landmark photos of existing city files (any city file, hand-written too)")
    args = ap.parse_args(argv)
    from app import config  # the User-Agent with contact details lives in backend/.env

    headers = {"User-Agent": config.get_settings().nominatim_user_agent}
    out_dir = config.REPO_DIR / "data" / "cities"
    if args.photos:
        existing = config.list_cities(config.REPO_DIR / "data")
        keys = existing if args.all else args.keys
        if not keys or [k for k in keys if k not in existing]:
            ap.error(f"unknown or no city files {keys}; known: {existing}")
        with httpx.Client(headers=headers, timeout=30.0) as c:
            for k in keys:
                path = out_dir / f"{k}.json"
                data = json.loads(path.read_text(encoding="utf-8"))
                n = add_photos(data, c)
                missing = [lm["name"] for lm in data["landmarks"] if "photo" not in lm]
                print(f"{k}: {n}/{len(data['landmarks'])} landmarks have a photo; none for: {', '.join(missing)}")
                if not args.dry_run:
                    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return 0

    manifest = {e["key"]: e for e in json.loads(MANIFEST.read_text(encoding="utf-8"))["cities"]}
    keys = list(manifest) if args.all else args.keys
    unknown = [k for k in keys if k not in manifest]
    if not keys or unknown:
        ap.error(f"unknown or no city keys {unknown}; known: {sorted(manifest)}")
    with httpx.Client(headers=headers, timeout=30.0) as c:
        for k in keys:
            data = build(manifest[k], c, date.today().isoformat())
            names = [lm["name"] for lm in data["landmarks"]]
            print(f"{k}: centre {data['center']}, {len(names)} landmarks: {', '.join(names)}")
            if not args.dry_run:
                (out_dir / f"{k}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
