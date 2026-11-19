"""Shared by every LLM-based learner (fewshot now; cot / fusion later; DECISIONS #91).

- `output_schema_text(model)`: the JSON schema the reply must follow, printed into the prompt as `{output_schema}`.
  It is generated from the SAME Pydantic model that the API call enforces as `response_format` (`app.llm_schemas`),
  so the prompt and the check never disagree. Default model: `RankerScores` (one 0-100 score per candidate id).
- `parse_scores(items, alias)`: the reply -> `{quest_id: p}` fit estimates, with the same safety rules for every learner.
"""
from __future__ import annotations

import copy
import json

from pydantic import BaseModel

from app.llm import strict_schema
from app.llm_schemas import RankerScores

MAX_MISSING_SHARE = 0.5  # more candidates than this without a score -> the reply is not trusted (no estimates)


def _inline_refs(node, defs: dict):
    """Replace {"$ref": "#/$defs/X"} by a copy of X, so the prompt shows one self-contained schema."""
    if isinstance(node, dict):
        if "$ref" in node:
            return _inline_refs(copy.deepcopy(defs[node["$ref"].split("/")[-1]]), defs)
        return {k: _inline_refs(v, defs) for k, v in node.items() if k != "$defs"}
    if isinstance(node, list):
        return [_inline_refs(v, defs) for v in node]
    return node


def output_schema_text(model: type[BaseModel] = RankerScores) -> str:
    """The strict JSON schema of `model` (exactly what response_format sends), refs inlined, as indented JSON."""
    schema = strict_schema(model)
    return json.dumps(_inline_refs(schema, schema.get("$defs", {})), indent=2, ensure_ascii=False)


def parse_scores(items: list, alias: dict[str, str]) -> dict[str, float]:
    """Reply items (each with .id and .score) -> {quest_id: p in [0, 1]}. `alias` maps the prompt ids (q1, ...) to
    quest ids. Unknown ids are ignored, the first of duplicates is kept, scores are clamped to 0-100, a missing id gets
    0.5 ("no evidence"); if more than half are missing the reply is not trusted and {} (no estimates) is returned."""
    got: dict[str, float] = {}
    for it in items:
        qid = alias.get(str(it.id).strip().lower())
        if qid is None or qid in got:
            continue
        got[qid] = max(0, min(100, int(it.score))) / 100
    missing = [q for q in alias.values() if q not in got]
    if not alias or len(missing) > MAX_MISSING_SHARE * len(alias):
        return {}
    return {**got, **{q: 0.5 for q in missing}}
