"""Chain-of-thought ranker (`chain_of_thoughts`, shown as "chain of thoughts"): task T6, LEARNING_METHODS §D,
DECISIONS #92-#94.

Same inputs as the few-shot ranker (`fewshot.build_prompt`: interests with status/strength/confidence, up to 5
relevance-first past missions, shuffled candidates), but the reply (`CoTRank`) makes the model reason before it scores:
evidence -> a short model of the traveller -> scores -> one reason per card. One call per board, temperature 0
(the self-consistency variant was dropped by the owner, #93). p = score / 100; probes = closest to 0.5.
Nothing is stored between boards (`update` is inherited: a no-op). The reasoning of the last board is exposed as the
optional `notes` attribute, which the board shows in Developer Mode.
"""
from __future__ import annotations

import re

from app.llm import LLMConfigError, LLMService, load_template, render
from app.llm_schemas import CoTRank
from app.logs import get_logger
from app.models import Candidate, Card

from .base import History
from .fewshot import FewShot, build_prompt
from .llm_ranking import output_schema_text, parse_scores

REASON_MAX = 120  # characters of the model's reason appended to a card's line
EVIDENCE_MAX = 5


# ---- pure helpers (unit-tested) ---------------------------------------------------------------------
def clip(text: str, n: int) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def parse_reasons(items: list, alias: dict[str, str]) -> dict[str, str]:
    """card_reasons -> {quest_id: reason}: unknown ids ignored, first of duplicates kept, cut to REASON_MAX."""
    out: dict[str, str] = {}
    for it in items:
        qid = alias.get(str(it.id).strip().lower())
        text = clip(it.reason, REASON_MAX)
        if qid is not None and qid not in out and text:
            out[qid] = text
    return out


def notes_from(out: CoTRank) -> dict:
    """What Developer Mode shows under "How the learner reasoned"."""
    return {"traveller_model": clip(out.traveller_model, 400),
            "evidence": [clip(e, 200) for e in out.evidence if e.strip()][:EVIDENCE_MAX]}


# ---- the learner ------------------------------------------------------------------------------------------
class CoT(FewShot):
    """Chain-of-thought AI ranker: like the few-shot ranker, an AI model reads the trip's interests and up to 5 related
    past quests with what you did, but it must first write down what it notices about your taste and a short picture
    of you, and only then give each new quest a fit estimate and a one-line reason that appears on the card.

    Probes are the quests whose estimate is closest to 50%. Its reasoning for the last board is shown in Developer
    Mode (Last board).
    """

    name = "chain_of_thoughts"

    def __init__(self, k: int | None = None, mode: str | None = None):
        super().__init__(k, mode)
        self.notes: dict = {}  # read by the board after `score` (optional learner attribute, DECISIONS #92)
        self.reasons: dict[str, str] = {}

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        self.notes, self.reasons = {}, {}
        if not cands:
            return {}
        log = get_logger()
        # TODO(prompt-review): DRAFT template prompts/cot_rank.v1.txt
        variables, context, alias = build_prompt(cands, hist, self.k, self.mode)
        variables["output_schema"] = output_schema_text(CoTRank)
        ex = context["examples"]
        log.info("%s: asking the AI to reason about %d candidates, with %d past missions (%s; %d liked, %d disliked)",
                 self.name, len(cands), len(ex), self.mode, sum(e["liked"] for e in ex), sum(not e["liked"] for e in ex))
        log.debug("%s prompt:\n%s", self.name, render(load_template("cot_rank"), variables))
        try:
            res = LLMService().call("cot_rank", variables, context)
        except LLMConfigError as e:  # no key / budget spent: no estimates, the board still works
            log.info("%s: no AI call possible (%s) -> no estimates", self.name, e)
            return {}
        if not res.ok:
            log.info("%s: the AI call failed (%s) -> no estimates", self.name, "; ".join(res.errors)[:200])
            return {}
        out: CoTRank = res.output  # type: ignore[assignment]
        scores = parse_scores(out.scores, alias)
        if not scores:
            log.info("%s: answer not usable (too many candidates without a score) -> no estimates", self.name)
            return {}
        self.reasons = parse_reasons(out.card_reasons, alias)
        self.notes = notes_from(out)
        log.info("%s: %s answered (cost $%.5f); traveller model: %s", self.name, res.model, res.cost_usd,
                 self.notes["traveller_model"] or "(empty)")
        for e in self.notes["evidence"]:
            log.info("%s:   evidence: %s", self.name, e)
        return scores

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        """The few-shot selection (exploit = highest p, probes = closest to 0.5), then the model's reason is appended
        to each card's code-built line (the role text stays first)."""
        return [self._explain(c) for c in super().select(cands, scores, hist)]

    def _explain(self, card: Card) -> Card:
        reason = self.reasons.get(card.candidate.quest_id)
        return card.model_copy(update={"why": f"{card.why} — {reason}"}) if reason else card
