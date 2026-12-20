"""One-off helper (NOT run in CI, needs network): compare data/cities/<city>.json coordinates with Nominatim.

    python backend/scripts/check_landmarks.py taipei        # prints landmarks that differ by more than 1 km

Respects the 1 request/second Nominatim policy. Set NOMINATIM_USER_AGENT to a real contact first.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import load_city  # noqa: E402
from app.verifier import NOMINATIM_URL, haversine  # noqa: E402


def main(city_name: str) -> int:
    city = load_city(city_name)
    ua = os.environ.get("NOMINATIM_USER_AGENT", "quest-companion-class-project/0.1 (+https://github.com/gmanty23/quest-app)")
    vb = city["viewbox"]
    bad = 0
    with httpx.Client(headers={"User-Agent": ua}, timeout=10.0) as c:
        for lm in city["landmarks"]:
            params = {"q": f"{lm['name']}, {city['label']}", "format": "jsonv2", "limit": "1", "bounded": "1",
                      "viewbox": f"{vb['west']},{vb['north']},{vb['east']},{vb['south']}"}
            rows = c.get(NOMINATIM_URL, params=params).json()
            if not rows:
                print(f"NOT FOUND  {lm['name']}")
                bad += 1
            else:
                km = haversine(lm["lat"], lm["lng"], float(rows[0]["lat"]), float(rows[0]["lon"]))
                flag = "CHECK" if km > 1.0 else "ok"
                bad += km > 1.0
                print(f"{flag:9} {lm['name']}: {km:.2f} km from Nominatim ({rows[0].get('name')})")
            time.sleep(1.1)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "taipei"))
