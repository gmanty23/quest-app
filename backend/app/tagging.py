"""Every exploit / probe quest carries interests: "better too many than too few" (Phase 2 fixes, DECISIONS #81).

The model is asked to list every interest a quest touches (up to 3), but it sometimes sends none. This deterministic
step reads the quest's own text (title, hook, place, neighbourhood) and attaches the prompt-pool interests it matches,
keeping the model's ids first, so a quest is rarely dropped for a missing id and its feedback reaches every interest it
is really about. Role rules stay honest:
- exploit: favourites only (1-3);
- probe: exactly ONE probe interest (if the model gave none, the best-matching one) plus favourites;
- wildcard: no existing interest (it tests a new one).
Pure lexical matching (`similarity.tokens`, the same normaliser as the bubble judge); no LLM call, no randomness.
"""
from __future__ import annotations

from . import config
from .models import Bubble, Candidate
from .similarity import tokens

MATCH_SHARE = 0.5  # share of an interest's content words that must appear in the quest's text
# Words that describe a mood or a time, not what a place is (DECISIONS #108): a hook saying "quiet" or "tranquil" made
# temples and museums "Quiet Cafés", "a perfect day" matched "Museum Days". Ignored unless the interest has nothing else.
TAG_IGNORE = frozenset(tokens("quiet tranquil peaceful serene calm scenic local hidden secret day days time trip experience "
                              "adventure adventures lover lovers"))


def quest_tokens(c: Candidate) -> frozenset[str]:
    return tokens(" ".join([c.title, c.hook, c.place_query, c.neighborhood, c.osm_name or ""]))


def match_score(b: Bubble, qt: frozenset[str]) -> float:
    """Best share of the interest's words (name or any alias) found in the quest's text."""
    best = 0.0
    for name in [b.name, *b.aliases]:
        bt = tokens(name)
        bt = (bt - TAG_IGNORE) or bt
        if bt:
            best = max(best, len(bt & qt) / len(bt))
    return best


def fill_bubbles(c: Candidate, fav_ids: set[str], probe_ids: set[str], bubbles: dict[str, Bubble]) -> tuple[list[str], list[str]]:
    """(ids, added): the quest's interests after matching its text, and which of them code added."""
    if c.llm_role == "wildcard":
        return [], []
    cap = config.MAX_BUBBLES_PER_QUEST
    qt = quest_tokens(c)

    def ranked(pool: set[str]) -> list[str]:
        scored = [(match_score(bubbles[i], qt), i) for i in pool if i in bubbles]
        return [i for s, i in sorted(scored, key=lambda x: (-x[0], x[1])) if s >= MATCH_SHARE]

    given = list(dict.fromkeys(c.bubble_ids))
    if c.llm_role == "exploit":
        ids = [i for i in given if i in fav_ids]
        ids += [i for i in ranked(fav_ids) if i not in ids]
    else:  # probe: exactly one probe interest, then favourites
        probe = next((i for i in given if i in probe_ids), None) or next(iter(ranked(probe_ids)), None)
        if probe is None:
            return [i for i in given if i in fav_ids][:cap], []  # nothing to test: the verifier drops it with a reason
        ids = [probe] + [i for i in given if i in fav_ids]
        ids += [i for i in ranked(fav_ids) if i not in ids]
    ids = ids[:cap]  # ids outside the prompt pool (invented or misspelled by the model) are not kept
    return ids, [i for i in ids if i not in given]
