"""Fusion learner (`fusion`, task T7; LEARNING_METHODS §E, DECISIONS #140): the bandit (A) and the few-shot AI ranker (C).

On every board both score each candidate: p_B, u_B from the bandit (θ / v on the bubbles) and p_L from the few-shot
AI ranker (the same `fewshot_rank` prompt and call as `fewshot`; no new prompt). They are combined by `FUSION_RULE`:
    gated   (default)  w = 1 − min(u_B, 1)          p = w·p_B + (1 − w)·p_L
    linear             w = FUSION_W (0.5)           p = w·p_B + (1 − w)·p_L
    logit              w = FUSION_W                 p = σ(w·logit p_B + (1 − w)·logit p_L), p clipped to [0.01, 0.99]
Gated: while the bandit has little evidence (cold start, u = 1) the AI decides; as evidence grows the bandit takes over.
If the AI call fails or skips a card, that card uses p_B, so the board is always the bandit's at worst.
Probes: highest u_B · 4p(1 − p) (uncertain evidence and close to a coin flip). Update: the bandit's (θ, v, promotions).
Not built: rule 4 (learned w) and Hedge: both need each past card's p_B and p_L, which `hist.past` does not keep.
"""
from __future__ import annotations

import math

from app import config
from app.models import Candidate

from .bandit_ucb import BanditUCB, fit, known, sigmoid, uncertainty
from .base import History
from .fewshot import FewShot

CLIP = 0.01


def logit(p: float) -> float:
    p = min(1.0 - CLIP, max(CLIP, p))
    return math.log(p / (1.0 - p))


def fuse(p_b: float, u_b: float, p_l: float | None, rule: str, w_fixed: float) -> tuple[float, float]:
    """(fused p, bandit weight w). No AI estimate → (p_B, 1.0)."""
    if p_l is None:
        return p_b, 1.0
    w = 1.0 - min(max(u_b, 0.0), 1.0) if rule == "gated" else w_fixed
    if rule == "logit":
        return sigmoid(w * logit(p_b) + (1.0 - w) * logit(p_l)), w
    return w * p_b + (1.0 - w) * p_l, w


def fusion_probe_score(p: float, u_b: float) -> float:
    return u_b * 4.0 * p * (1.0 - p)


class Fusion(BanditUCB):
    """Fusion: blends the bandit's fit with the few-shot AI ranker's estimate. While the bandit knows little about the
    quest's interests the AI's estimate counts most; as answers add evidence, the bandit's own fit takes over.

    The 3 safe cards have the highest blended fit; the 2 test cards are the ones where the bandit is unsure and the blend
    is near 50%. Answers move the interest likings exactly as in the bandit (tired, too far or rain teach nothing). If
    the AI is unavailable, the board is the bandit's.
    """

    name = "fusion"
    strategy = "fusion"
    strategy_text = ("Quests to test are where the bandit has little evidence and the blended fit is near 50%; the fit "
                     "blends the bandit with the few-shot AI ranker.")

    def __init__(self) -> None:
        super().__init__()
        s = config.get_settings()
        self.rule, self.w_fixed = s.fusion_rule, s.fusion_w
        self._pb: dict[str, float] = {}
        self._pl: dict[str, float | None] = {}
        self._w: dict[str, float] = {}

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        self._nu = config.NU[hist.trip.adaptability]
        ai = FewShot().score(cands, hist) if cands else {}
        self._p, self._u, self._pb, self._pl, self._w, self._probe_pool = {}, {}, {}, {}, {}, []
        for c in cands:
            q = c.quest_id
            bs = known(c.bubble_ids, hist.bubbles)
            p_b, u_b = fit([b.theta for b in bs]), uncertainty([b.v for b in bs])
            p_l = ai.get(q)
            self._p[q], self._w[q] = fuse(p_b, u_b, p_l, self.rule, self.w_fixed)
            self._u[q], self._pb[q], self._pl[q] = u_b, p_b, p_l
        self.notes = {"ai_scored": len(ai), "rule": self.rule}
        return dict(self._p)

    def probe_score(self, c: Candidate) -> float | None:
        return fusion_probe_score(self._p.get(c.quest_id, 0.5), self._u.get(c.quest_id, 1.0))

    def _row(self, c: Candidate, role: str | None = None) -> dict:
        q = c.quest_id
        pl = self._pl.get(q)
        return {**super()._row(c, role), "p_bandit": round(self._pb.get(q, 0.5), 4),
                "p_ai": None if pl is None else round(pl, 4), "w_bandit": round(self._w.get(q, 1.0), 4)}

    def select(self, cands, scores, hist):
        ai_scored, rule = self.notes.get("ai_scored", 0), self.notes.get("rule", self.rule)
        cards = super().select(cands, scores, hist)
        self.notes.update({"ai_scored": ai_scored, "rule": rule})
        return cards
