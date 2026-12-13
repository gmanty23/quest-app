"""LLM service: OpenRouter via the openai SDK, strict json_schema, Pydantic validation, retry, fallback, usage log.

SKELETON_SPEC §9. With LLM_MOCK=1 (default) no network is used: `MockLLM` answers instead.
Real calls are refused once the logged spend reaches LLM_BUDGET_USD (LLMBudgetError, Phase 2 P1).

# TODO(prompt-review): every prompt below is a DRAFT template in app/prompts/<call>.v1.txt
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from . import config
from .llm_schemas import (
    ArchetypeOut, BubbleExtract, BubbleRelate, BubbleSuggest, DeclinePart, DeclineReason, FieldNoteAnswer, QuestBatch,
    ActorAnswers, CoTRank, DirectQuests, EventsToday, GroundingJudge, HarnessJudge, QuestDetails, RankerScores, ResearchQueries,
    WebFacts,
)

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
MISSING_KEY_MESSAGE = "OpenRouter key not set — use LLM_MOCK=1"


class LLMConfigError(RuntimeError):
    """Raised (not swallowed) when LLM_MOCK=0 and no key is configured."""


class LLMBudgetError(LLMConfigError):
    """Raised before a real call when the cumulative spend in llm_usage.jsonl reached LLM_BUDGET_USD.

    A subclass of LLMConfigError on purpose: every place that already degrades gracefully without a key (background
    suggester, pre-generation, the lexical bubble judge) does the same when the budget is spent; routes answer 402.
    """


def budget_message(budget: float) -> str:
    return f"LLM budget of ${budget:.2f} reached; raise LLM_BUDGET_USD in backend/.env"


@dataclass(frozen=True)
class CallSpec:
    output: type[BaseModel]
    version: str = "v1"
    temperature: float = 0.0  # 0 for classification, 0.7 for generation (spec §9)
    long: bool = False  # long outputs (quest writing): LLM_TIMEOUT_LONG_S and a bigger max_tokens
    max_tokens: int = 1500
    model_setting: str | None = None  # a Settings field naming this call's primary model (default: LLM_MODEL)
    web_results: int = 0  # > 0: OpenRouter's web search plugin (Exa engine) with this many results (DECISIONS #87)


CALLS: dict[str, CallSpec] = {
    # 8000: GPT-5.6-terra used up to 4 354 (2 623 thinking) for 12 cards (#131); only the tokens used are billed
    "quest_batch": CallSpec(QuestBatch, version="v10", temperature=0.7, long=True, max_tokens=8000,
                             model_setting="llm_card_model"),  # 12 cards, 5 probes (#105), tailored (#110), talk (#123)
    # 5000: GPT-5.6-terra thinks ~1 900 tokens before a batch (#131); only the tokens used are billed
    "quest_retry": CallSpec(QuestBatch, version="v10", temperature=0.7, long=True, max_tokens=5000,
                            model_setting="llm_card_model"),
    "quest_details": CallSpec(QuestDetails, version="v6", temperature=0.5, long=True, max_tokens=3500,
                              model_setting="llm_mission_model"),  # on open / accept, grounded in sources (#85, #86)
    "research_queries": CallSpec(ResearchQueries, temperature=0.0, max_tokens=600),  # interest -> Wikipedia searches
    "web_research": CallSpec(WebFacts, temperature=0.0, max_tokens=900, web_results=3),  # G2: live web facts per interest
    "events_today": CallSpec(EventsToday, temperature=0.0, max_tokens=1800, web_results=5),  # G2: today's events
    "bubble_extract": CallSpec(BubbleExtract),
    "decline_reason": CallSpec(DeclineReason),
    "field_note_answer": CallSpec(FieldNoteAnswer, version="v2", temperature=0.7),
    "archetype": CallSpec(ArchetypeOut, temperature=0.7),
    "bubble_suggest": CallSpec(BubbleSuggest, temperature=0.7),
    "bubble_relate": CallSpec(BubbleRelate),  # classification: temperature 0
    "fewshot_rank": CallSpec(RankerScores, version="v2", temperature=0.0, max_tokens=400),  # learner `fewshot` (#90, #91)
    "cot_rank": CallSpec(CoTRank, temperature=0.0, max_tokens=1200),  # learner `chain_of_thoughts` (#92-#94)
    # learners `llm_direct` / `llm_direct_flash`: the direct-prompting ("ChatGPT-style") baseline, the whole answer history
    # in the prompt (#143); 4000: room for a reasoning model's thinking, only the tokens used are billed
    "direct_rank": CallSpec(RankerScores, temperature=0.0, max_tokens=4000, model_setting="llm_direct_model"),
    "method_actor": CallSpec(ActorAnswers, temperature=0.7, max_tokens=1200),  # eval only: L6 LLM traveller (#137)
    # eval only, M4 harness tests (#144): the plain direct-prompting baseline of the card writer (same model as
    # quest_batch) and an independent judge (LLM_MODEL, another model family) that labels every card the same way
    "direct_quests": CallSpec(DirectQuests, temperature=0.7, long=True, max_tokens=8000, model_setting="llm_card_model"),
    "harness_judge": CallSpec(HarnessJudge, version="v2", temperature=0.0, max_tokens=3000),  # v2: app's battery scale
    "harness_grounding": CallSpec(GroundingJudge, temperature=0.0, max_tokens=4000),  # eval only (M4, #145)
}


@dataclass(frozen=True)
class ImageSpec:
    """An image call (DECISIONS #126): text prompt in, one picture out. No json_schema (a picture has none); the image's
    magic bytes are checked instead."""

    version: str = "v1"
    model_setting: str = "stamp_image_model"


IMAGE_CALLS: dict[str, ImageSpec] = {
    "stamp_art_full": ImageSpec(version="v2"),  # the whole stamp in the trip style (#126, #131)
}
MAX_IMAGE_BYTES = 8 * 1024 * 1024


@dataclass
class ImageResult:
    data: bytes
    ext: str  # jpg | png | webp
    model: str
    prompt_version: str
    cost_usd: float = 0.0
    latency_s: float = 0.0
    attempts: int = 1


def image_from_reply(message: Any) -> tuple[bytes, str] | None:
    """The first picture of an OpenRouter image reply (`message.images[i].image_url.url`, a base64 data URL)."""
    import base64

    from .proofs import image_ext

    images = getattr(message, "images", None)
    if images is None:
        images = (getattr(message, "model_extra", None) or {}).get("images")
    for item in images or []:
        url = item.get("image_url", {}).get("url", "") if isinstance(item, dict) else \
            getattr(getattr(item, "image_url", None), "url", "")
        if not url.startswith("data:image/") or ";base64," not in url:
            continue
        try:
            data = base64.b64decode(url.split(";base64,", 1)[1])
        except ValueError:
            continue
        ext = image_ext(data)
        if ext and len(data) <= MAX_IMAGE_BYTES:
            return data, ext
    return None


@dataclass
class LLMResult:
    output: BaseModel
    ok: bool  # False = the safe fallback was used
    call_type: str
    model: str
    prompt_version: str
    cost_usd: float = 0.0
    latency_s: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    attempts: int = 1
    errors: list[str] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)  # web search: the pages the search really returned {url, title, content}


# ---- prompt templates -----------------------------------------------------------------------------
def prompt_path(call_type: str, version: str | None = None) -> Path:
    spec = CALLS.get(call_type) or IMAGE_CALLS[call_type]
    return PROMPTS_DIR / f"{call_type}.{version or spec.version}.txt"


def load_template(call_type: str, version: str | None = None) -> str:
    """Prompt body without the leading '#' header lines."""
    lines = prompt_path(call_type, version).read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines) and lines[i].startswith("#"):
        i += 1
    return "\n".join(lines[i:])


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def placeholders(template: str) -> set[str]:
    return set(_PLACEHOLDER.findall(template))


def render(template: str, variables: dict[str, str]) -> str:
    """Fill {placeholders}. Raises KeyError for a missing variable; unknown extras are ignored."""
    missing = placeholders(template) - set(variables)
    if missing:
        raise KeyError(f"missing prompt variables: {sorted(missing)}")
    return _PLACEHOLDER.sub(lambda m: str(variables[m.group(1)]), template)


# ---- strict JSON schema ---------------------------------------------------------------------------
STRIPPED_KEYWORDS = ("minItems", "maxItems", "minLength", "maxLength", "minimum", "maximum", "pattern", "format")

def strict_schema(model: type[BaseModel]) -> dict:
    """Pydantic schema -> OpenAI 'strict' json_schema: every object closed and fully required, no defaults.

    Length / range bounds (minItems, maxLength, ...) are stripped: providers differ in which ones strict mode accepts,
    so the schema stays minimal and the bounds are enforced by Pydantic after the reply (a violation triggers the
    repair retry, which tells the model exactly what to fix)."""
    schema = model.model_json_schema()

    def fix(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("default", None)
            for k in STRIPPED_KEYWORDS:
                node.pop(k, None)
            node.pop("title", None)  # schema-level title only; field names live under 'properties' (handled below)
            if "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"])
                for sub in node["properties"].values():
                    fix(sub)
            for k, v in node.items():
                if k != "properties":
                    fix(v)
        elif isinstance(node, list):
            for v in node:
                fix(v)

    fix(schema)
    return schema


# ---- safe fallbacks ---------------------------------------------------------------------------------
def fallback_output(call_type: str, context: dict | None) -> BaseModel:
    """What each call returns when the LLM (and its retry) failed. Never raises."""
    ctx = context or {}
    if call_type in ("quest_batch", "quest_retry"):
        return QuestBatch(quests=[])
    if call_type == "research_queries":  # research falls back to "<interest> <city>"
        return ResearchQueries(items=[])
    if call_type == "web_research":
        return WebFacts(facts=[])
    if call_type == "events_today":
        return EventsToday(events=[])
    if call_type == "quest_details":  # never shown: the route answers 503 when ok is False
        return QuestDetails.model_construct(lore="", main_mission="", subquests=[], field_notes=[])
    if call_type == "bubble_extract":
        return BubbleExtract(bubbles=[])
    if call_type == "decline_reason":
        return DeclineReason(parts=[DeclinePart(kind="SITUATIONAL", constraint="soft", avoid_theme=None,
                                                text=str(ctx.get("text", "")))])
    if call_type == "field_note_answer":
        return FieldNoteAnswer(category="HINT", title="No answer right now", extracted_bubble=None,
                               answer="I couldn't answer that right now. Please try again in a moment.")
    if call_type == "archetype":
        cur = ctx.get("current")
        if cur:
            return ArchetypeOut(title=cur["title"], bio=cur["bio"])
        return ArchetypeOut(title="Curious Traveller", bio="You are still exploring. Keep going and your archetype will take shape.")
    if call_type == "bubble_suggest":
        return BubbleSuggest(bubbles=[])
    if call_type in ("fewshot_rank", "direct_rank"):  # no scores: the learner returns {}, the board keeps the LLM's order
        return RankerScores(scores=[])
    if call_type == "cot_rank":
        return CoTRank(evidence=[], traveller_model="", scores=[], card_reasons=[])
    if call_type == "method_actor":  # eval only: no answers = the cards count as unanswered
        return ActorAnswers(answers=[])
    if call_type == "direct_quests":  # eval only: a failed baseline board has no cards (counted as failed)
        return DirectQuests(quests=[])
    if call_type == "harness_judge":  # eval only: unlabelled cards are reported as unjudged, never as passing
        return HarnessJudge(cards=[])
    if call_type == "harness_grounding":  # eval only: unlabelled cards are reported as unjudged
        return GroundingJudge(cards=[])
    if call_type == "bubble_relate":  # deterministic lexical judgement (the same one mock mode uses)
        from .similarity import relate

        return BubbleRelate.model_validate({"items": [v.as_item() for v in relate(ctx.get("tags", []), ctx.get("existing", []))]})
    raise KeyError(call_type)


# ---- usage log ----------------------------------------------------------------------------------------
def cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Cost from the price table. An unknown model is charged the conservative UNKNOWN_MODEL_PRICE, never $0."""
    pin, pout = config.LLM_PRICES.get(model, config.UNKNOWN_MODEL_PRICE)
    return round((prompt_tokens * pin + completion_tokens * pout) / 1_000_000, 8)


def reported_cost(usage: Any) -> float | None:
    """OpenRouter's own cost for the request (`usage.cost`, USD) when the response carries it."""
    if usage is None:
        return None
    c = getattr(usage, "cost", None)
    if c is None:
        extra = getattr(usage, "model_extra", None) or {}
        c = extra.get("cost") if isinstance(extra, dict) else None
    if c is None and isinstance(usage, dict):
        c = usage.get("cost")
    try:
        return None if c is None else max(0.0, float(c))
    except (TypeError, ValueError):
        return None


class _SpendTracker:
    """Cumulative cost_usd of a usage log, read incrementally (only the bytes appended since the last read).

    Re-reading the tail on every check keeps the total right even when another process (the live tests, the smoke
    script) appends to the same file. One tracker per file path, shared by every LLMService in the process.
    """

    def __init__(self, path: Path):
        self.path = path
        self.offset = 0
        self.total = 0.0
        self.lock = threading.Lock()

    def spent(self) -> float:
        with self.lock:
            if not self.path.exists():
                self.offset, self.total = 0, 0.0
                return 0.0
            size = self.path.stat().st_size
            if size < self.offset:  # truncated or replaced: start over
                self.offset, self.total = 0, 0.0
            if size > self.offset:
                with open(self.path, "rb") as f:
                    f.seek(self.offset)
                    chunk = f.read(size - self.offset)
                end = chunk.rfind(b"\n") + 1  # only complete lines; a half-written line is read next time
                for line in chunk[:end].splitlines():
                    if line.strip():
                        try:
                            self.total += float(json.loads(line).get("cost_usd", 0.0) or 0.0)
                        except (ValueError, AttributeError):
                            pass
                self.offset += end
            return round(self.total, 8)


_TRACKERS: dict[Path, _SpendTracker] = {}
_TRACKERS_LOCK = threading.Lock()


def spent_usd(path: Path) -> float:
    """Total cost_usd logged in this usage file (all time; /dev/reset does not clear it)."""
    path = Path(path).resolve()
    with _TRACKERS_LOCK:
        tr = _TRACKERS.setdefault(path, _SpendTracker(path))
    return tr.spent()


def budget_status(settings: config.Settings | None = None) -> dict:
    s = settings or config.get_settings()
    spent = spent_usd(s.usage_path)
    return {"budget_usd": s.llm_budget_usd, "spent_usd": round(spent, 6),
            "remaining_usd": round(max(0.0, s.llm_budget_usd - spent), 6)}


def read_usage(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def usage_summary(path: Path) -> dict:
    rows = read_usage(path)
    by_call: dict[str, dict] = {}
    for r in rows:
        d = by_call.setdefault(r["call_type"], {"calls": 0, "cost_usd": 0.0, "prompt_tokens": 0, "completion_tokens": 0})
        d["calls"] += 1
        d["cost_usd"] += r.get("cost_usd", 0.0)
        d["prompt_tokens"] += r.get("prompt_tokens", 0)
        d["completion_tokens"] += r.get("completion_tokens", 0)
    return {
        "total_cost_usd": round(sum(r.get("cost_usd", 0.0) for r in rows), 6),
        "n_calls": len(rows),
        "by_call": by_call,
        "prompt_versions": sorted({f'{r["call_type"]}.{r["prompt_version"]}' for r in rows}),
    }


def citations_of(message: Any) -> list[dict]:
    """OpenRouter web search: message.annotations[] = {type: url_citation, url_citation: {url, title, content}}."""
    raw = getattr(message, "annotations", None)
    if raw is None:
        extra = getattr(message, "model_extra", None) or {}
        raw = extra.get("annotations") if isinstance(extra, dict) else None
    out = []
    for a in raw or []:
        a = a if isinstance(a, dict) else getattr(a, "model_dump", lambda: {})()
        c = a.get("url_citation") or {}
        if c.get("url"):
            out.append({"url": c["url"], "title": c.get("title") or c["url"], "content": (c.get("content") or "")[:1500]})
    return out


WEB_SEARCH_USD = 0.007  # added when OpenRouter does not report the request's cost itself (Exa, up to 10 results)


def describe_validation(e: ValidationError, limit: int = 8) -> str:
    """Short, model-readable list of what failed: 'quests.2.subquests: List should have at most 5 items; ...'."""
    parts = []
    for err in e.errors()[:limit]:
        loc = ".".join(str(x) for x in err.get("loc", ())) or "(root)"
        parts.append(f"{loc}: {err.get('msg', 'invalid')}")
    more = len(e.errors()) - limit
    return "; ".join(parts) + (f"; and {more} more" if more > 0 else "")


def repair_message(err: str) -> str:
    """The follow-up turn of the repair retry: what was wrong and what to send back."""
    return ("Your JSON reply did not pass validation:\n" + err + "\n"
            "Fix exactly these problems and send the COMPLETE corrected JSON object again (same schema, nothing else).")


REASONING_MODEL_HINTS = ("o1", "o3", "o4", "gpt-5", "thinking", "reason", "deepseek-r1")


def is_reasoning_model(model: str) -> bool:
    m = model.lower()
    return any(h in m for h in REASONING_MODEL_HINTS)


# Gemini 3.x think by default (medium) and accept low | medium | high; "minimal" is rejected by 3.8 Flash (checked 23 Nov 2026)
THINKING_BY_DEFAULT_HINTS = ("google/gemini-3",)


def reasoning_effort_for(model: str, effort: str) -> str | None:
    """The `reasoning.effort` to send for this model, or None to send no reasoning field."""
    if effort == "none":
        return None
    m = model.lower()
    if any(m.startswith(h) for h in THINKING_BY_DEFAULT_HINTS) or is_reasoning_model(m):
        return effort
    return None


def reasoning_tokens_of(usage: Any) -> int | None:
    """Hidden thinking tokens of a reply (usage.completion_tokens_details.reasoning_tokens), when reported."""
    details = getattr(usage, "completion_tokens_details", None)
    if details is None:
        details = (getattr(usage, "model_extra", None) or {}).get("completion_tokens_details")
    if isinstance(details, dict):
        n = details.get("reasoning_tokens")
    else:
        n = getattr(details, "reasoning_tokens", None)
    return int(n) if isinstance(n, (int, float)) else None


# Models that refuse `temperature` (OpenRouter's supported_parameters, checked 23 Nov 2026). With require_parameters on,
# sending it makes OpenRouter answer 404 "No endpoints found", and every call silently falls back to the fallback model.
# The OpenAI gpt-5 reasoning models refuse it too (gpt-5 … gpt-5.6, checked 25 Nov 2026; the -image ones take it).
NO_TEMPERATURE_HINTS = ("anthropic/claude-haiku-5", "anthropic/claude-sonnet-5", "anthropic/claude-opus-5",
                        "anthropic/claude-fable", "openai/gpt-5")


def takes_temperature(model: str) -> bool:
    m = model.lower()
    if m.startswith("openai/gpt-5") and "-image" in m:
        return True
    return not any(m.startswith(h) for h in NO_TEMPERATURE_HINTS)


# ---- the service ---------------------------------------------------------------------------------------
class LLMService:
    """One entry point for every LLM call: `call(call_type, variables, context)`.

    variables: str placeholders for the prompt template. context: raw Python data (used by MockLLM and the
    fallbacks). `client` can be injected for tests (anything with .chat.completions.create).
    """

    def __init__(self, settings: config.Settings | None = None, client: Any = None, usage_path: Path | None = None):
        self.s = settings or config.get_settings()
        self.usage_path = usage_path or self.s.usage_path
        self._client = client

    # -- public
    def call(self, call_type: str, variables: dict[str, str], context: dict | None = None) -> LLMResult:
        spec = CALLS[call_type]
        # TODO(prompt-review): the rendered text comes from a DRAFT template
        prompt = render(load_template(call_type, spec.version), variables)
        if self.s.llm_mock:
            return self._mock_call(call_type, spec, prompt, context or {})
        if not self.s.has_key:
            raise LLMConfigError(MISSING_KEY_MESSAGE)
        self._check_budget()
        return self._real_call(call_type, spec, prompt, context or {})

    def image(self, call_type: str, variables: dict[str, str], mock: Any = None) -> ImageResult | None:
        """One picture from an image model (DECISIONS #126). Mock mode: `mock()` gives the bytes (no network). Real mode:
        budget check before each attempt, one retry, then None (the caller keeps its code-drawn fallback). Every
        attempt is one usage row."""
        spec = IMAGE_CALLS[call_type]
        # TODO(prompt-review): the rendered text comes from a DRAFT template
        prompt = render(load_template(call_type, spec.version), variables)
        if self.s.llm_mock:
            from .proofs import image_ext

            t0 = time.perf_counter()
            data = mock() if mock else b""
            ext = image_ext(data) if data else None
            lat = time.perf_counter() - t0
            self._log(call_type, "mock", spec.version, len(prompt) // 4, 0, 0.0, lat, bool(ext), 1)
            return ImageResult(data, ext, "mock", spec.version, 0.0, lat) if ext else None
        if not self.s.has_key:
            raise LLMConfigError(MISSING_KEY_MESSAGE)
        model = getattr(self.s, spec.model_setting, "") or self.s.llm_model
        for attempt in (1, 2):
            self._check_budget()
            t0 = time.perf_counter()
            pt = ct = 0
            rep: float | None = None
            try:
                resp = self._get_client().chat.completions.create(
                    model=model, messages=[{"role": "user", "content": prompt}], timeout=self.s.llm_timeout_long_s,
                    extra_body={"modalities": ["image", "text"], "image_config": {"aspect_ratio": "1:1"},
                                "usage": {"include": True}})
                usage = getattr(resp, "usage", None)
                pt = int(getattr(usage, "prompt_tokens", 0) or 0)
                ct = int(getattr(usage, "completion_tokens", 0) or 0)
                rep = reported_cost(usage)
                got = image_from_reply(resp.choices[0].message)
                err = None if got else "no image in the reply"
            except Exception as e:  # network / API / timeout / malformed reply
                got, err = None, f"{type(e).__name__}: {self._scrub(str(e))[:300]}"
            lat = time.perf_counter() - t0
            cost = rep if rep is not None else (config.UNKNOWN_IMAGE_PRICE_USD if got or ct else 0.0)
            self._log(call_type, model, spec.version, pt, ct, cost, lat, got is not None, attempt, error=err,
                      cost_source="openrouter" if rep is not None else "image_default",
                      retry_reason="retry" if attempt > 1 else None)
            if got:
                return ImageResult(got[0], got[1], model, spec.version, cost, lat, attempt)
        return None

    def _check_budget(self) -> None:
        """Refuse a real request once the logged spend reached the budget (mock calls are never blocked)."""
        if spent_usd(self.usage_path) >= self.s.llm_budget_usd:
            raise LLMBudgetError(budget_message(self.s.llm_budget_usd))

    # -- mock path (no network)
    def _mock_call(self, call_type: str, spec: CallSpec, prompt: str, context: dict) -> LLMResult:
        from .mock_llm import MockLLM

        t0 = time.perf_counter()
        raw = MockLLM(self.s).generate(call_type, context)
        out = spec.output.model_validate(raw)  # the mock must satisfy the same schema as the real model
        latency = time.perf_counter() - t0
        pt, ct = len(prompt) // 4, len(out.model_dump_json()) // 4
        self._log(call_type, "mock", spec.version, pt, ct, 0.0, latency, True, 1)
        return LLMResult(out, True, call_type, "mock", spec.version, 0.0, latency, pt, ct)

    # -- real path
    def _real_call(self, call_type: str, spec: CallSpec, prompt: str, context: dict) -> LLMResult:
        """Primary model -> (only if its reply was invalid) ONE repair retry on the same model that is told exactly what
        was wrong -> fallback model -> safe fallback. Every attempt is one usage row (with retry_reason / error)."""
        schema = strict_schema(spec.output)
        primary = (getattr(self.s, spec.model_setting, "") if spec.model_setting else "") or self.s.llm_model
        fallback = self.s.llm_fallback_model
        errors: list[str] = []
        total_cost = total_latency = 0.0
        attempt = 0
        plan: list[tuple[str, str | None]] = [(primary, None)]  # (model, retry_reason)
        repair: list[dict] | None = None
        while plan:
            model, retry_reason = plan.pop(0)
            attempt += 1
            if attempt > 1:
                self._check_budget()  # an earlier attempt may have used the last of the budget
            messages = [{"role": "user", "content": prompt}] + (repair if retry_reason == "validation" and repair else [])
            t0 = time.perf_counter()
            pt = ct = 0
            rt: int | None = None
            rep: float | None = None
            text = ""
            cites: list[dict] = []
            invalid = False
            try:
                resp = self._get_client().chat.completions.create(**self._request(model, messages, call_type, schema, spec))
                usage = getattr(resp, "usage", None)
                pt = int(getattr(usage, "prompt_tokens", 0) or 0)
                ct = int(getattr(usage, "completion_tokens", 0) or 0)
                rt = reasoning_tokens_of(usage)
                rep = reported_cost(usage)
                text = resp.choices[0].message.content or ""
                cites = citations_of(resp.choices[0].message)
                out = spec.output.model_validate(json.loads(text))
            except json.JSONDecodeError as e:
                invalid, err = True, f"JSONDecodeError: {e.msg} at char {e.pos}"
            except ValidationError as e:
                invalid, err = True, "ValidationError: " + describe_validation(e)
            except (KeyError, IndexError, AttributeError, TypeError) as e:  # a reply without the expected shape
                err = f"{type(e).__name__}: malformed reply"
            except Exception as e:  # network / API / timeout errors
                err = f"{type(e).__name__}: {self._scrub(str(e))[:300]}"
            else:
                lat = time.perf_counter() - t0
                c = rep if rep is not None else cost_usd(model, pt, ct) + (WEB_SEARCH_USD if spec.web_results else 0.0)
                self._log(call_type, model, spec.version, pt, ct, c, lat, True, attempt,
                          cost_source=self._source(model, rep), retry_reason=retry_reason, reasoning_tokens=rt)
                return LLMResult(out, True, call_type, model, spec.version, total_cost + c, total_latency + lat,
                                 pt, ct, attempt, errors, cites)
            lat = time.perf_counter() - t0
            c = rep if rep is not None else cost_usd(model, pt, ct)
            total_cost += c
            total_latency += lat
            errors.append(err)
            self._log(call_type, model, spec.version, pt, ct, c, lat, False, attempt, error=err,
                      cost_source=self._source(model, rep), retry_reason=retry_reason, reasoning_tokens=rt)
            if retry_reason is None:  # first attempt failed: decide what comes next
                if invalid and text:
                    repair = [{"role": "assistant", "content": text[:12000]},
                              {"role": "user", "content": repair_message(err)}]
                    plan.append((primary, "validation"))
                if fallback and fallback != primary:
                    plan.append((fallback, "fallback_model"))
        return LLMResult(fallback_output(call_type, context), False, call_type, fallback or primary, spec.version,
                         total_cost, total_latency, 0, 0, attempt, errors)

    def _request(self, model: str, messages: list[dict], call_type: str, schema: dict, spec: CallSpec) -> dict:
        extra: dict = {"provider": {"require_parameters": True}, "usage": {"include": True}}  # usage.cost in the reply
        if spec.web_results:  # live web search; Exa pinned for a predictable price ($0.007 per search, checked 19 Nov 2026)
            extra["plugins"] = [{"id": "web", "engine": "exa", "max_results": spec.web_results}]
        effort = reasoning_effort_for(model, self.s.llm_reasoning_effort)
        if effort:
            extra["reasoning"] = {"effort": effort}
        req = {
            "model": model,
            "messages": messages,
            "max_tokens": spec.max_tokens,
            "timeout": self.s.llm_timeout_long_s if spec.long else self.s.llm_timeout_s,
            "response_format": {"type": "json_schema", "json_schema": {"name": call_type, "strict": True, "schema": schema}},
            "extra_body": extra,
        }
        if takes_temperature(model):
            req["temperature"] = spec.temperature
        return req

    def _get_client(self) -> Any:
        if self._client is None:
            from openai import OpenAI

            # max_retries=0: the SDK must not retry silently; _real_call owns every retry (and logs it)
            self._client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=self.s.openrouter_api_key,
                                  max_retries=0, timeout=self.s.llm_timeout_long_s)
        return self._client

    def _scrub(self, text: str) -> str:
        key = self.s.openrouter_api_key.strip()
        return text.replace(key, "***") if key else text

    @staticmethod
    def _source(model: str, reported: float | None) -> str:
        if reported is not None:
            return "openrouter"
        return "price_table" if model in config.LLM_PRICES else "unknown_model_default"

    def _log(self, call_type: str, model: str, version: str, pt: int, ct: int, cost: float, latency: float,
             ok: bool, attempt: int, error: str | None = None, cost_source: str | None = None,
             retry_reason: str | None = None, reasoning_tokens: int | None = None) -> None:
        row = {
            "t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "call_type": call_type, "model": model,
            "prompt_version": version, "prompt_tokens": pt, "completion_tokens": ct, "cost_usd": cost,
            "latency_s": round(latency, 4), "ok": ok, "attempt": attempt,
        }
        if reasoning_tokens is not None:
            row["reasoning_tokens"] = reasoning_tokens  # hidden thinking, already counted in completion_tokens
        if cost_source:
            row["cost_source"] = cost_source
        if retry_reason:
            row["retry_reason"] = retry_reason  # validation (repair on the same model) | fallback_model  # openrouter | price_table | unknown_model_default
        if error:
            row["error"] = self._scrub(error)[:600]
        self.usage_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.usage_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
