"""Few-shot LLM ranker (`fewshot`, task T5; docs/LEARNING_METHODS.md §C, DECISIONS #90, #91).

The LLM is the preference learner (in-context learning). On every board it gets the trip's interests (status,
strength θ, confidence), up to K = 5 past missions retrieved by RELEVANCE to the new candidates first and recency
second, with what the traveller did (accepted / declined, ...), the new candidates, and the shared output JSON schema
(`learners/llm_ranking.py`). It scores each candidate 0-100; p = score / 100. Code picks 3 exploit cards (highest p)
and 2 probes (p closest to 0.5). Nothing is stored: the examples are re-read from `hist.past` on every board, so Undo
and replay just work.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from app import config
from app.llm import LLMConfigError, LLMService, load_template, render
from app.logs import get_logger
from app.models import Bubble, Candidate, Card
from app.selection import select_exploit_probe

from .base import Feedback, History
from .llm_ranking import output_schema_text, parse_scores

HOOK_MAX = 160  # characters of the card's one-line description in a prompt line
LIKED_MIN_Y = 0.5  # a rating of 3/5 or more counts as liked
STATUS_WORDS = {"active": "likes", "suggested": "maybe (suggested, not confirmed)", "avoided": "avoids"}


@dataclass
class Example:
    """One past quest with the traveller's last taste signal on it."""

    cand: Candidate
    y: float
    label: str
    order: int  # position of that signal in hist.past (higher = more recent)

    @property
    def liked(self) -> bool:
        return self.y >= LIKED_MIN_Y


# ---- pure helpers (unit-tested) ---------------------------------------------------------------------
def outcome_label(fb: Feedback) -> str | None:
    """How a feedback reads in the prompt; None = no taste signal (y is null: too far, raining, tired, too social)."""
    if fb.y is None:
        return None
    if fb.kind == "accept":
        return "ACCEPTED"
    if fb.kind == "rate":
        return f"ACCEPTED, then rated {math.floor(1 + 4 * fb.y + 0.5)}/5"
    if fb.kind == "save":
        return "ACCEPTED, then saved to preferences"
    if fb.kind == "decline":
        return "DECLINED (not interested)"
    if fb.kind == "abandon":
        return "ACCEPTED, then ABANDONED (lost interest)"
    return None


def outcomes(past: list[tuple[Candidate, Feedback]]) -> list[Example]:
    """One example per quest: its LAST feedback with a signal. Oldest first."""
    last: dict[str, Example] = {}
    for i, (cand, fb) in enumerate(past):
        label = outcome_label(fb)
        if label is not None:
            last[cand.quest_id] = Example(cand, float(fb.y), label, i)  # type: ignore[arg-type]
    return sorted(last.values(), key=lambda e: e.order)


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def relevance(e: Example, cands: list[Candidate]) -> float:
    """How related a past mission is to THIS board: the best Jaccard overlap of interests with any candidate."""
    mine = set(e.cand.bubble_ids)
    return max((jaccard(mine, set(c.bubble_ids)) for c in cands), default=0.0)


def pick_examples(examples: list[Example], k: int, mode: str, cands: list[Candidate]) -> list[Example]:
    """relevant (default): relevance first, recency second; a mission sharing no interest with any candidate is never
    sent (no arbitrary examples), so a board can get fewer than k, or none (zero-shot).
    recent (ablation baseline): ceil(k/2) latest liked + the rest latest disliked, filling from the other side.
    Returned oldest first."""
    if k <= 0 or not examples:
        return []
    newest = sorted(examples, key=lambda e: -e.order)
    if mode == "relevant":
        scored = [(relevance(e, cands), e) for e in newest]
        ranked = sorted((x for x in scored if x[0] > 0), key=lambda x: -x[0])  # stable: more recent first on ties
        chosen = [e for _, e in ranked[:k]]
    else:
        liked = [e for e in newest if e.liked]
        disliked = [e for e in newest if not e.liked]
        n_liked = min(len(liked), (k + 1) // 2)  # K = 5 -> 3 liked + 2 disliked
        n_disliked = min(len(disliked), k - n_liked)  # disliked fill up when liked are short...
        n_liked = min(len(liked), k - n_disliked)  # ...and liked fill up when disliked are short
        chosen = liked[:n_liked] + disliked[:n_disliked]
    return sorted(chosen, key=lambda e: e.order)


def confidence_words(v: float) -> str:
    """The same scale as Developer Mode's confidence meter (frontend/src/lib/explain.ts confidenceDots/Words)."""
    dots = 0 if not v > 0 else max(0, min(5, math.floor(5 * (1 - 1 / math.sqrt(v)) + 0.5)))
    if dots <= 0:
        return "no evidence yet"
    if dots <= 2:
        return "low"
    return "medium" if dots == 3 else "high"


def interests_block(bubbles: dict[str, Bubble]) -> str:
    """Every bubble of the trip: likes (strongest first), then maybe, then avoids."""
    rank = {"active": 0, "suggested": 1, "avoided": 2}
    rows = sorted((b for b in bubbles.values() if b.status in rank), key=lambda b: (rank[b.status], -b.theta, b.name))
    lines = [f"{b.name} | {STATUS_WORDS[b.status]} | strength {b.theta:+.2f} | confidence: {confidence_words(b.v)}"
             for b in rows]
    return "\n".join(lines) or "(none yet)"


def bubble_name(bubble_id: str, names: dict[str, str]) -> str:
    """A past quest may use a bubble that is no longer in this trip: fall back to its id (b_street_food -> Street Food)."""
    if bubble_id in names:
        return names[bubble_id]
    return bubble_id.removeprefix("b_").replace("_", " ").title()


def line(c: Candidate, names: dict[str, str]) -> str:
    """`"Title" at Place | interests: A, B | indoor, social 2/3, cost mid | short description` (no quest id)."""
    title = c.title.replace('"', "'")
    interests = ", ".join(bubble_name(b, names) for b in c.bubble_ids) or "none"
    setting = f"{'indoor' if c.indoor else 'outdoor'}, social {c.social_level}/3, cost {c.cost_tier}"
    desc = re.sub(r"\s+", " ", c.hook or c.summary or c.angle or "").strip()
    if len(desc) > HOOK_MAX:
        desc = desc[: HOOK_MAX - 1].rstrip() + "…"
    return f'"{title}" at {c.place_query} | interests: {interests} | {setting}' + (f" | {desc}" if desc else "")


def build_prompt(cands: list[Candidate], hist: History, k: int, mode: str) -> tuple[dict, dict, dict[str, str]]:
    """Prompt variables, the mock's context and the alias map (q1.. -> quest_id). Candidates are shuffled with the
    seeded hist.rng (position bias); quest ids never reach the prompt."""
    names = {b.id: b.name for b in hist.bubbles.values()}
    examples = pick_examples(outcomes(hist.past), k, mode, cands)
    order = [cands[i] for i in hist.rng.permutation(len(cands))]
    alias = {f"q{i + 1}": c.quest_id for i, c in enumerate(order)}
    variables = {
        "city": hist.trip.city.replace("_", " ").title(),
        "interests": interests_block(hist.bubbles),
        "examples": "\n".join(f"mission{i} | {line(e.cand, names)} -> {e.label}"
                               for i, e in enumerate(examples, 1)) or "(none yet)",
        "candidates": "\n".join(f"{q} | {line(c, names)}" for q, c in zip(alias, order)),
        "output_schema": output_schema_text(),  # shared with every LLM learner, = the API's response_format
    }
    context = {  # what the offline mock scores from (ids, not text)
        "candidates": [{"id": q, "bubble_ids": list(c.bubble_ids)} for q, c in zip(alias, order)],
        "examples": [{"bubble_ids": list(e.cand.bubble_ids), "liked": e.liked} for e in examples],
        "liked_ids": [b.id for b in hist.bubbles.values() if b.status == "active"],
        "avoided_ids": [b.id for b in hist.bubbles.values() if b.status == "avoided"],
    }
    return variables, context, alias


# ---- the learner ------------------------------------------------------------------------------------------
class FewShot:
    """Few-shot AI ranker: an AI model reads the trip's interests and up to 5 of your past quests with what you did
    (accepted, rated, declined, abandoned), picked because they share interests with the new quests (the most related
    first, then the most recent), then gives each new quest a fit estimate. It learns only from those
    examples, so every answer you give changes the next board; it never changes your interests' strength.

    Probes are the quests whose estimate is closest to 50% (where the model is least sure). Situational answers
    (too far, raining, tired) are not used as examples.
    """

    name = "fewshot"

    def __init__(self, k: int | None = None, mode: str | None = None):
        s = config.get_settings()
        self.k = s.fewshot_k if k is None else k
        self.mode = s.fewshot_examples if mode is None else mode

    def score(self, cands: list[Candidate], hist: History) -> dict[str, float]:
        if not cands:
            return {}
        log = get_logger()
        # TODO(prompt-review): DRAFT template prompts/fewshot_rank.v1.txt
        variables, context, alias = build_prompt(cands, hist, self.k, self.mode)
        ex = context["examples"]
        log.info("fewshot: asking the AI to score %d candidates, with %d past missions (%s; %d liked, %d disliked) and %d interests",
                 len(cands), len(ex), self.mode, sum(e["liked"] for e in ex), sum(not e["liked"] for e in ex), len(hist.bubbles))
        log.debug("fewshot prompt:\n%s", render(load_template("fewshot_rank"), variables))
        try:
            res = LLMService().call("fewshot_rank", variables, context)
        except LLMConfigError as e:  # no key / budget spent: degrade to "no estimates", the board still works
            log.info("fewshot: no AI call possible (%s) -> no estimates", e)
            return {}
        if not res.ok:
            log.info("fewshot: the AI call failed (%s) -> no estimates", "; ".join(res.errors)[:200])
            return {}
        scores = parse_scores(res.output.scores, alias)  # type: ignore[attr-defined]
        log.info("fewshot: %s answered with %d scores (cost $%.5f)%s", res.model, len(res.output.scores),  # type: ignore[attr-defined]
                 res.cost_usd, "" if scores else " -> not usable (too many missing), no estimates")
        return scores

    def select(self, cands: list[Candidate], scores: dict[str, float], hist: History) -> list[Card]:
        def closest_to_half(pool: list[Candidate], rng, n: int) -> list[Candidate]:
            return sorted(pool, key=lambda c: abs(scores.get(c.quest_id, 0.5) - 0.5))  # stable: LLM order on ties

        return select_exploit_probe(cands, scores or None, closest_to_half if scores else None, hist.rng,
                                    hist.board_context())

    def update(self, fb: Feedback, hist: History) -> None:
        return None  # nothing to store: the next board re-reads this answer from hist.past
