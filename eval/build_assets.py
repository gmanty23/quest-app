"""Regenerate the generated test assets (deterministic, free, no network):

    python eval/build_assets.py            populations (test, tune) + the L9 frozen boards, after checking the catalogue
    python eval/build_assets.py --check    only check the catalogue and the actors

Hand-written assets (never generated): eval/assets/catalogue_<city>.json, eval/assets/actors/.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("LLM_MOCK", "1")
os.environ.setdefault("GEO_MOCK", "1")

from eval import ASSETS  # noqa: E402


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="taipei")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    from eval.sim import catalogue, population
    from eval.trials import actor, stability

    cat = catalogue.load(args.city)
    problems = catalogue.check_catalogue(cat) + actor.check_actors(cat)
    if problems:
        raise SystemExit("asset problems:\n  " + "\n  ".join(problems))
    print(f"catalogue OK: {len(cat.quests)} quests, {len(cat.interests)} interests; actors OK")
    if args.check:
        return
    for name in ("test", "tune"):
        pop = population.build(cat, name)
        p = ASSETS / f"population_{name}_{args.city}.json"
        p.write_text(json.dumps(pop, indent=0, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {p.relative_to(ASSETS.parent.parent)} ({len(pop['travellers'])} travellers)")
    boards = stability.build_boards(cat, population.load("test", args.city))
    p = ASSETS / f"boards_stability_{args.city}.jsonl"
    p.write_text("".join(json.dumps(b, ensure_ascii=False) + "\n" for b in boards), encoding="utf-8")
    print(f"wrote {p.relative_to(ASSETS.parent.parent)} ({len(boards)} boards)")


if __name__ == "__main__":
    main()
