"""Who the learners are tested on (docs/LEARNER_TRIALS.md §2.4): 5 hand-written archetypes + seeded Monte Carlo travellers.

Populations are generated once by `eval/build_assets.py` into eval/assets/population_<name>.json and loaded by every run:
    test  (seed 1): archetypes A-E, 200 mc_typical, 100 mc_drift (taste switch at round 12), 50 mc_conj  → the verdict
    tune  (seed 2): 100 mc_typical, 50 mc_drift                                                         → L8 tuning only
Every Monte Carlo traveller knows one real love; the other interests they typed are drawn from lukewarm to love, so
some typed interests disappoint. They have 1-2 secret loves (high θ*, only *suggested*), and dislikes that are often the
"similar" twin of a typed interest (a decoy: text-alike, opposite taste).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from eval import ASSETS

from .catalogue import Catalogue
from .traveller import Traveller

DRIFT_ROUND = 12
CONJ_BONUS = 3.0


def _theta(cat: Catalogue, given: dict[str, float]) -> dict[str, float]:
    return {t: float(given.get(t, 0.0)) for t in cat.interests}


def archetypes(cat: Catalogue) -> list[Traveller]:
    A = Traveller(
        id="A_niche", stratum="A", b=-0.5,
        theta=_theta(cat, {"th_temples": 2.0, "th_tea": 1.8, "th_history": -0.3, "th_hot_springs": 1.6, "th_folk_festivals": -1.5,
                           "th_night_markets": -2.0, "th_live_music": -1.8, "th_cafes": 0.3}),
        typed=["th_temples", "th_tea", "th_history"],
        suggested=["th_hot_springs", "th_folk_festivals", "th_night_markets", "th_live_music", "th_cafes", "th_views"],
        secret=["th_hot_springs"])
    B = Traveller(
        id="B_quiet_foodie", stratum="B", b=-0.3,
        theta=_theta(cat, {"th_street_food": 1.8, "th_cafes": 1.5, "th_history": -0.2, "th_design_markets": 1.4, "th_tea": 0.8,
                           "th_night_markets": -0.8, "th_live_music": -1.5, "th_folk_festivals": -1.2}),
        typed=["th_street_food", "th_cafes", "th_history"],
        suggested=["th_design_markets", "th_tea", "th_night_markets", "th_live_music", "th_folk_festivals", "th_museums"],
        secret=["th_design_markets"])
    C = A.with_(id="C_noisy", stratum="C", eps=0.2)
    d_theta = _theta(cat, {"th_hiking": 1.8, "th_views": 1.4, "th_nature": 0.8, "th_hot_springs": 0.3, "th_museums": 0.2,
                           "th_architecture": -0.5, "th_cafes": 0.5})
    D = Traveller(
        id="D_shifter", stratum="D", b=-0.5, theta=d_theta,
        theta2={**d_theta, "th_hiking": 0.0, "th_museums": 1.8},
        drift_round=DRIFT_ROUND,
        typed=["th_hiking", "th_views", "th_nature"],
        suggested=["th_hot_springs", "th_museums", "th_architecture", "th_street_art", "th_cafes"])
    E = Traveller(
        id="E_conjunctive", stratum="E", b=-0.5,
        theta=_theta(cat, {"th_street_art": -0.3, "th_live_music": -0.3, "th_design_markets": 1.0, "th_cafes": 0.5,
                           "th_night_markets": 0.8, "th_history": -0.5}),
        conj=[["th_street_art", "th_live_music"]], conj_bonus=CONJ_BONUS,
        typed=["th_street_art", "th_live_music", "th_design_markets"],
        suggested=["th_cafes", "th_night_markets", "th_views", "th_history"])
    return [A, B, C, D, E]


def _mc(cat: Catalogue, rng: np.random.Generator, tid: str) -> Traveller:
    themes = list(cat.interests)
    n_typed = int(rng.integers(2, 5))  # 2-4 typed interests
    typed = [str(x) for x in rng.choice(themes, n_typed, replace=False)]
    theta = {t: float(np.clip(rng.normal(0.0, 0.5), -1.0, 1.0)) for t in themes}  # mild tastes
    for i, t in enumerate(typed):  # people know one real love; the others they typed may turn out lukewarm or worse
        theta[t] = float(rng.uniform(1.0, 2.0)) if i == 0 else float(rng.uniform(-0.8, 1.6))
    rest = [t for t in themes if t not in typed]
    n_dis = int(rng.integers(0, 3))
    decoys = [s for t in typed for s in cat.interests[t].get("similar", []) if s in rest]
    dislikes: list[str] = []
    for _ in range(n_dis):
        pool = [d for d in decoys if d not in dislikes] if decoys and rng.random() < 0.5 else [t for t in rest if t not in dislikes]
        if pool:
            dislikes.append(str(rng.choice(pool)))
    for t in dislikes:
        theta[t] = float(rng.uniform(-2.0, -1.2))
    free = [t for t in rest if t not in dislikes]
    secret = [str(x) for x in rng.choice(free, int(rng.integers(1, 3)), replace=False)]
    for t in secret:  # secret loves are often stronger than what was typed
        theta[t] = float(rng.uniform(1.4, 2.0))
    others = [t for t in free if t not in secret]
    extra = [str(x) for x in rng.choice(others, min(len(others), int(rng.integers(4, 7))), replace=False)]
    suggested = list(dict.fromkeys(secret + dislikes + extra))
    order = [int(i) for i in rng.permutation(len(suggested))]  # secret loves are not always first
    return Traveller(id=tid, stratum="mc_typical", theta=theta, typed=typed, suggested=[suggested[i] for i in order],
                     secret=secret, b=float(rng.uniform(-1.5, 0.5)))


def _drift(t: Traveller, rng: np.random.Generator, tid: str) -> Traveller:
    """The top typed love becomes neutral; a mild suggested taste becomes a love (from round 12)."""
    top = max(t.typed, key=lambda x: t.theta[x])
    mild = [x for x in t.suggested if x not in t.secret and -0.5 < t.theta[x] < 1.0] or [x for x in t.suggested if x not in t.secret]
    new = str(rng.choice(mild))
    return t.with_(id=tid, stratum="mc_drift", drift_round=DRIFT_ROUND, theta2={**t.theta, top: 0.0, new: 1.8})


def _conj(cat: Catalogue, rng: np.random.Generator, tid: str) -> Traveller:
    a, b = cat.conjunctive[int(rng.integers(len(cat.conjunctive)))]
    base = _mc(cat, rng, tid)
    typed = [a, b] + [x for x in base.typed if x not in (a, b)][:1]
    theta = dict(base.theta)
    theta[a], theta[b] = float(rng.uniform(-0.6, 0.0)), float(rng.uniform(-0.6, 0.0))
    suggested = [x for x in base.suggested if x not in typed]
    return base.with_(stratum="mc_conj", typed=typed, theta=theta, suggested=suggested,
                      secret=[x for x in base.secret if x in suggested], conj=[[a, b]], conj_bonus=CONJ_BONUS)


def build(cat: Catalogue, name: str) -> dict:
    if name == "test":
        rng = np.random.default_rng(1)
        mc = [_mc(cat, rng, f"mc{i:03d}") for i in range(200)]
        drift = [_drift(mc[i], rng, f"dr{i:03d}") for i in range(100)]
        conj = [_conj(cat, rng, f"cj{i:03d}") for i in range(50)]
        travellers = archetypes(cat) + mc + drift + conj
        seed = 1
    elif name == "tune":
        rng = np.random.default_rng(2)
        mc = [_mc(cat, rng, f"tmc{i:03d}") for i in range(100)]
        drift = [_drift(mc[i], rng, f"tdr{i:03d}") for i in range(50)]
        travellers = mc + drift
        seed = 2
    else:
        raise ValueError(f"unknown population {name!r}")
    return {"name": name, "seed": seed, "city": cat.city, "travellers": [t.to_dict() for t in travellers]}


def load(name: str, city: str = "taipei", path: str | None = None) -> list[Traveller]:
    p = Path(path) if path else ASSETS / f"population_{name}_{city}.json"
    return [Traveller.from_dict(d) for d in json.loads(p.read_text(encoding="utf-8"))["travellers"]]
