"""Direct-prompting baseline (`llm_direct`, `llm_direct_flash`; Milestone 4 learner trials, DECISIONS #143).

The "ChatGPT-style" baseline a skeptic would use (Lecture 10, strong baselines): no learning method at all, just a strong
model given EVERYTHING the traveller said, as a chat assistant would see it. On every board it gets the interests typed at
the start (likes / maybe / avoids, no strengths), the WHOLE history of earlier quests with each answer in order (every
answer, situational declines included, labelled as such; no retrieval cap, unlike `fewshot`'s K = 5 relevant examples),
and the new candidates; it scores each 0-100 (p = score / 100). Code picks 3 exploit cards (highest p) and 2 probes (p
closest to 0.5), as `fewshot`. Nothing is stored: the history is re-read from `hist.past` on every board.

    llm_direct        LLM_DIRECT_MODEL (default openai/gpt-5.6-terra, the app's strongest writer)
    llm_direct_flash  LLM_MODEL (google/gemini-3.8-flash, the model `fewshot` uses): separates "whole history"
                      from "stronger model" when compared with `fewshot`
"""
from __future__ import annotations

from app import config
from app.llm import LLMConfigError, LLMService, load_template, render
from app.logs import get_logger
from app.models import Bubble, Candidate, Card
from app.selection import select_exploit_probe

from .base import Feedback, History
from .fewshot import LIKED_MIN_Y, line, outcome_label
from .llm_ranking import output_schema_text, parse_scores

STATUS_WORDS = {"active": "likes", "suggested": "maybe", "avoided": "avoids"}
SITUATIONAL_LABEL = "DECLINED for a situational reason (tired, raining or too far), not about taste"


def answer_label(fb: Feedback) -> str | None:
    """How an answer reads in the conversation: the taste labels of `fewshot`, plus the situational declines."""
    label = outcome_label(fb)
    if label is None and fb.kind == "decline":
        return SITUATIONAL_LABEL
    return label


def stated_interests(bubbles: dict[str, Bubble]) -> str:
    """The interests as the traveller gave them: name and likes / maybe / avoids (no learned strength)."""
    rank = {"active": 0, "suggested": 1, "avoided": 2}
    rows = sorted((b for b in bubbles.values() if b.status in rank), key=lambda b: (rank[b.status], b.name))
    return "\n".join(f"{b.name} | {STATUS_WORDS[b.status]}" for b in rows) or "(none)"


def build_prompt(cands: list[Candidate], hist: History) -> tuple[dict, dict, dict[str, str]]:
    """Prompt variables, the mock's context and the alias map (q1.. -> quest_id). Candidates shuffled with the seeded rng."""
    names = {b.id: b.name for b in hist.bubbles.values()}
    turns = [(c, fb, answer_label(fb)) for c, fb in hist.past]
    turns = [t for t in turns if t[2] is not None]
    order = [cands[i] for i in hist.rng.permutation(len(cands))]
    alias = {f"q{i + 1}": c.quest_id for i, c in enumerate(order)}
    variables = {
        "city": hist.trip.city.replace("_", " ").title(),
        "interests": stated_interests(hist.bubbles),
        "history": "\n".join(f"quest{i} | {line(c, names)} -> {lab}" for i, (c, _, lab) in enumerate(turns, 1)) or "(none yet)",
        "candidates": "\n".join(f"{q} | {line(c, names)}" for q, c in zip(alias, order)),
        "output_schema": output_schema_text(),
    }
    context = {  # the offline mock scores from ids: the fewshot rule over the whole history (taste answers only)
        "candidates": [{"id": q, "bubble_ids": list(c.bubble_ids)} for q, c in zip(alias, order)],
        "examples": [{"bubble_ids": list(c.bubble_ids), "liked": fb.y >= LIKED_MIN_Y} for c, fb, _ in turns if fb.y is not None],
        "liked_ids": [b.id for b in hist.bubbles.values() if b.status == "active"],
        "avoided_ids": [b.id for b in hist.bubbles.values() if b.status == "avoided"],
    }
    return variables, context, alias


class DirectLLM:
    """Direct prompting ("ChatGPT-style" baseline): a strong AI model reads everything you told it, the interests you
    typed and every earlier quest with your answer, and gives each new quest a fit estimate. No learning method: nothing
    is stored and your interests' strengths never change. Probes are the quests closest to 50%."""

    name = "llm_direct"
    use_app_model = False  # True: LLM_MODEL (the flash variant) instead of LLM_DIRECT_MODEL

    def _service(self) -> LLMService:
        s = config.get_settings()
        if self.use_app_model:
            s = s.model_copy(update={"llm_direct_model": s.llm_model})
        return LLMService(settings=s)

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        if not cands:
            return {}
        log = get_logger()
        # TODO(prompt-review): DRAFT template prompts/direct_rank.v1.txt
        variables, context, alias = build_prompt(cands, hist)
        log.debug("%s prompt:\n%s", self.name, render(load_template("direct_rank"), variables))
        try:
            res = self._service().call("direct_rank", variables, context)
        except LLMConfigError as e:
            log.info("%s: no AI call possible (%s) -> no estimates", self.name, e)
            return {}
        if not res.ok:
            log.info("%s: the AI call failed (%s) -> no estimates", self.name, "; ".join(res.errors)[:200])
            return {}
        return parse_scores(res.output.scores, alias)  # type: ignore[attr-defined]

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        def closest_to_half(pool: list[Candidate], rng, n: int) -> list[Candidate]:
            return sorted(pool, key=lambda c: abs(scores.get(c.quest_id, 0.5) - 0.5))

        return select_exploit_probe(cands, scores or None, closest_to_half if scores else None, hist.rng,
                                    hist.board_context())

    def update(self, fb: Feedback, hist: History) -> None:
        return None


class DirectLLMFlash(DirectLLM):
    """Direct prompting with the app's everyday model (the one the few-shot ranker uses): the same whole-history prompt
    as `llm_direct`, a cheaper model."""

    name = "llm_direct_flash"
    use_app_model = True
