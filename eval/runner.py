"""One episode = one learner × one traveller × one seed × one condition, R rounds, called exactly as the app does
(`app/board.py`): prompt bubbles (`select_prompt_bubbles`) → candidates → learner.score → learner.select (the shared
`select_exploit_probe`) → the traveller answers → learner.update per answer, through `History(..., sink=None)`.
A new learner object per call, as in the app (state lives in the bubbles and `hist.past`).

The episode returns a compact record: per-round summaries (enough for every trial's metrics) + end-of-trip state.
"""
from __future__ import annotations

import math
import time
import zlib
from dataclasses import dataclass

import numpy as np

from app import config
from app.models import Bubble, Candidate, Card, Trip
from app.selection import select_exploit_probe, select_prompt_bubbles
from learners import make_learner
from learners.base import Feedback, History

from .sim import pool as poolmod
from .sim.catalogue import Catalogue
from .sim.traveller import Traveller, answer, signal_y

ORACLE = "oracle"
N_BINS = 10


@dataclass
class Condition:
    """How the traveller behaves in this run (overrides on top of the population's travellers)."""

    name: str
    rounds: int = 25
    eps: float | None = None
    m: float | None = None
    s: float | None = None
    b: float | None = None
    adaptability: str = "balanced"
    split: bool = True  # False (ablation, DECISIONS #143): situational declines reach the learner as "not interested"

    def apply(self, t: Traveller) -> Traveller:
        kw = {k: getattr(self, k) for k in ("eps", "m", "s", "b") if getattr(self, k) is not None}
        return t.with_(**kw) if kw else t


class Oracle:
    """The ceiling: knows θ* (and its drift). Its bubbles are set to the true taste before each board, so the prompt
    bubbles are the true top interests; it scores with p* and picks the highest p* for exploit and probe."""

    name = ORACLE

    def __init__(self, traveller: Traveller, rnd: int):
        self.t, self.rnd = traveller, rnd

    def sync(self, bubbles: dict[str, Bubble]) -> None:
        th = self.t.taste(self.rnd)
        for b in bubbles.values():
            b.theta = max(-2.0, min(2.0, th.get(b.id, 0.0)))
            b.status = "active" if b.theta >= config.PROMOTE_AT else ("avoided" if b.theta < config.AVOID_THETA else "suggested")

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        return {c.quest_id: self.t.p_star(c.bubble_ids, self.rnd) for c in cands}

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        def best(pool, rng, n):
            return sorted(pool, key=lambda c: -scores.get(c.quest_id, 0.0))
        return select_exploit_probe(cands, scores, best, hist.rng, hist.board_context())

    def update(self, fb: Feedback, hist: History) -> None:
        return None


def initial_bubbles(cat: Catalogue, t: Traveller) -> dict[str, Bubble]:
    out = {}
    for bid in t.typed:
        out[bid] = Bubble(id=bid, name=cat.name(bid), theta=config.INIT_THETA_USER, status="active", origin="user_explicit")
    for bid in t.suggested:
        if bid not in out:
            out[bid] = Bubble(id=bid, name=cat.name(bid), theta=config.INIT_THETA_AI, status="suggested", origin="ai_inferred")
    return out


def ndcg3(scores: list[float], gains: list[float]) -> float | None:
    """NDCG@3 of the learner's ranking against the true accept probabilities (gains)."""
    if len(scores) < 2 or len(set(scores)) == 1:
        return None
    order = sorted(range(len(scores)), key=lambda i: -scores[i])[:3]
    ideal = sorted(gains, reverse=True)[:3]
    dcg = sum(gains[i] / math.log2(k + 2) for k, i in enumerate(order))
    idcg = sum(g / math.log2(k + 2) for k, g in enumerate(ideal))
    return dcg / idcg if idcg > 0 else None


def best3(cat: Catalogue, t: Traveller, rnd: int) -> float:
    """Σ of the 3 highest p* among every catalogue quest inside the traveller's interest set (the regret reference)."""
    allowed = set(t.bubble_ids())
    ps = sorted((t.p_star(q.themes, rnd) for q in cat.within(allowed)), reverse=True)
    return float(sum(ps[:3]))


def mirror_scores(cat: Catalogue, name: str, hist: History, rnd: int, t: Traveller) -> dict[str, float]:
    """The learner's view of each interest at the end: one single-interest card per interest, scored by the learner."""
    cands = []
    for bid in hist.bubbles:
        qs = cat.with_exact([bid])
        if qs:
            cands.append(poolmod.to_candidate(qs[0], 900 + rnd, "probe", [bid]))
    if not cands:
        return {}
    learner = Oracle(t, rnd) if name == ORACLE else make_learner(name)
    scores = learner.score(cands, hist) or {}
    return {c.bubble_ids[0]: round(float(scores[c.quest_id]), 4) for c in cands if c.quest_id in scores}


def run_episode(cat: Catalogue, learner_name: str, traveller: Traveller, seed: int, cond: Condition,
                cost_meter=None, trace: bool = False, board_answers=None, on_board=None) -> dict:
    """Play one trip. `cost_meter()` returns the real LLM spend so far (to attribute cost per board).
    `board_answers(cards, rnd)` replaces the simulated answers (L6: an LLM traveller); it returns, per card,
    None or (kind, reason) or (kind, reason, fit). `on_board(rnd, trip, past, cands, favs, probes)` is called before the
    learner scores (L9 snapshots)."""
    t = cond.apply(traveller)
    bubbles = initial_bubbles(cat, t)
    trip = Trip(trip_id=f"sim-{t.id}-{seed}", city=cat.city, bubbles=bubbles, adaptability=cond.adaptability,  # type: ignore[arg-type]
                learner=learner_name)
    past: list[tuple[Candidate, Feedback]] = []
    last_answered: dict[str, int] = {}
    shown_last: set[str] = set()
    rounds: list[dict] = []
    bins_n, bins_y, bins_p = [0] * N_BINS, [0] * N_BINS, [0.0] * N_BINS
    situational_dtheta, situational_n = 0.0, 0
    first_secret_accept: dict[str, int] = {}
    first_secret_active: dict[str, int] = {}
    tid = zlib.crc32(t.id.encode())
    traces: list[dict] = []
    for rnd in range(1, cond.rounds + 1):
        if learner_name == ORACLE:
            Oracle(t, rnd).sync(trip.bubbles)
        pb = select_prompt_bubbles(trip, rnd)
        favs, probes = [b.id for b in pb.favourites], [b.id for b in pb.probes]
        blocked = {q for q, r in last_answered.items() if rnd - r <= poolmod.COOLDOWN} | shown_last
        cands = poolmod.generate(cat, favs, probes, t.id, seed, rnd, blocked)
        hist = History(bubbles=trip.bubbles, trip=trip, past=past, rng=np.random.default_rng([seed, tid, rnd]),
                       favourite_ids=set(favs), probe_ids=set(probes), sink=None)
        if on_board is not None:
            on_board(rnd, trip, past, cands, favs, probes)
        learner = Oracle(t, rnd) if learner_name == ORACLE else make_learner(learner_name)
        c0 = cost_meter() if cost_meter else 0.0
        t0 = time.perf_counter()
        scores = learner.score(cands, hist) or {}
        cards = learner.select(cands, scores, hist)
        latency = time.perf_counter() - t0
        cost = (cost_meter() - c0) if cost_meter else 0.0
        explained = any(getattr(c, "why", "") and not c.why.startswith(("Because:", "Testing:", "Random pick"))
                        for c in cards)
        # ---- per-candidate quality of the scores (all candidates, not only shown)
        gains = [t.p_star(c.bubble_ids, rnd) for c in cands]
        nd = ndcg3([scores[c.quest_id] for c in cands], gains) if scores and all(c.quest_id in scores for c in cands) else None
        # ---- the traveller answers every card
        row = {"r": rnd, "ex_n": 0, "ex_acc": 0, "ex_ans": 0, "pr_n": 0, "pr_acc": 0, "pr_ans": 0, "pr_waste": 0,
               "ex_pstar": 0.0, "brier": 0.0, "logloss": 0.0, "n_cal": 0, "favs": favs, "probes": probes,
               "themes": sorted({b for c in cards for b in c.candidate.bubble_ids}), "scored": bool(scores),
               "ndcg": None if nd is None else round(nd, 4), "cost": round(cost, 6), "lat": round(latency, 4),
               "explained": explained, "best3": round(best3(cat, t, rnd), 4), "secret_shown": 0, "fit_sum": 0, "fit_n": 0}
        shown_now = {poolmod.base_id(c.candidate.quest_id) for c in cards}
        answers = []
        given = board_answers(cards, rnd) if board_answers is not None else None
        for i, card in enumerate(cards):
            c = card.candidate
            ps = t.p_star(c.bubble_ids, rnd)
            role = card.role
            if given is not None:
                ans = given[i]
                if ans is not None and len(ans) == 3:
                    row["fit_sum"] += int(ans[2])
                    row["fit_n"] += 1
                    ans = (ans[0], ans[1]) if ans[0] != "skip" else None
            else:
                ans = answer(t, c.bubble_ids, rnd, seed, poolmod.base_id(c.quest_id))
            row[f"{role[:2]}_n"] += 1
            if role == "exploit":
                row["ex_pstar"] += ps
            if role == "probe":
                tested = next((b for b in c.bubble_ids if b not in favs), c.bubble_ids[0])
                if t.taste(rnd).get(tested, 0.0) < config.AVOID_THETA:
                    row["pr_waste"] += 1
            if any(b in t.secret for b in c.bubble_ids):
                row["secret_shown"] += 1
            if ans is None:
                continue
            kind, reason = ans
            y = signal_y(kind, reason)  # the true signal: every metric uses it
            situational = kind == "decline" and y is None
            if y is not None:
                row[f"{role[:2]}_ans"] += 1
                if kind == "accept":
                    row[f"{role[:2]}_acc"] += 1
                if card.p is not None:
                    p = min(1 - 1e-6, max(1e-6, float(card.p)))
                    row["brier"] += (p - y) ** 2
                    row["logloss"] += -(y * math.log(p) + (1 - y) * math.log(1 - p))
                    row["n_cal"] += 1
                    k = min(N_BINS - 1, int(p * N_BINS))
                    bins_n[k] += 1
                    bins_y[k] += int(y)
                    bins_p[k] += p
            if kind == "accept":
                for b in c.bubble_ids:
                    if b in t.secret and b not in first_secret_accept:
                        first_secret_accept[b] = rnd
            answers.append((card, kind, reason, y, situational))
            last_answered[poolmod.base_id(c.quest_id)] = rnd
        for card, kind, reason, y, situational in answers:
            c = card.candidate
            seen = 0.0 if situational and not cond.split else y  # what the learner is told (ablation: a taste decline)
            fb = Feedback(c.quest_id, list(c.bubble_ids), kind, seen, [x.candidate.quest_id for x in cards])
            if learner_name != ORACLE:
                before = {b: trip.bubbles[b].theta for b in c.bubble_ids if b in trip.bubbles}
                make_learner(learner_name).update(fb, hist)
                if situational:
                    situational_n += 1
                    situational_dtheta += sum(abs(trip.bubbles[b].theta - th) for b, th in before.items())
            past.append((c, fb))
        for b in t.secret:
            if b in trip.bubbles and trip.bubbles[b].status == "active" and b not in first_secret_active:
                first_secret_active[b] = rnd
        shown_last = shown_now
        row["ex_pstar"] = round(row["ex_pstar"], 4)
        row["brier"], row["logloss"] = round(row["brier"], 5), round(row["logloss"], 5)
        rounds.append(row)
        if trace:
            traces.append({"r": rnd, "cards": [{"q": x.candidate.quest_id, "role": x.role, "p": x.p,
                                                 "themes": list(x.candidate.bubble_ids)} for x in cards],
                           "answers": [{"q": a[0].candidate.quest_id, "kind": a[1], "reason": a[2], "y": a[3]} for a in answers]})
    end = cond.rounds
    if learner_name == ORACLE:
        Oracle(t, end).sync(trip.bubbles)
    hist = History(bubbles=trip.bubbles, trip=trip, past=past, rng=np.random.default_rng([seed, tid, 999]),
                   favourite_ids=set(), probe_ids=set(), sink=None)
    rec = {
        "learner": learner_name, "traveller": t.id, "stratum": t.stratum, "seed": seed, "condition": cond.name,
        "rounds": rounds,
        "theta_end": {b.id: round(b.theta, 4) for b in trip.bubbles.values()},
        "status_end": {b.id: b.status for b in trip.bubbles.values()},
        "mirror": mirror_scores(cat, learner_name, hist, end, t),
        "true_end": {b: round(t.taste(end).get(b, 0.0), 4) for b in trip.bubbles},
        "secret": list(t.secret), "secret_accept": first_secret_accept, "secret_active": first_secret_active,
        "situational_n": situational_n, "situational_dtheta": round(situational_dtheta, 6),
        "cal_bins_n": bins_n, "cal_bins_y": bins_y, "cal_bins_p": [round(x, 4) for x in bins_p], "drift_round": t.drift_round,
    }
    if trace:
        rec["trace"] = traces
    return rec
