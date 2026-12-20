"""Settings (from env / backend/.env) and the shared constants."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BACKEND_DIR / ".env"), extra="ignore")

    openrouter_api_key: str = ""
    llm_model: str = "google/gemini-3.8-flash"  # every call except cards and missions; reasoning low
    llm_fallback_model: str = "openai/gpt-4.1-mini"  # same strict json_schema behaviour as the primary
    llm_budget_usd: float = 10.0  # cumulative spend logged in llm_usage.jsonl; real calls stop at this amount
    llm_usage_path: str = ""  # default <data_dir>/llm_usage.jsonl (the live tests point it at the real data/ file)
    live_min_remaining_usd: float = 0.5  # `pytest -m live` and the smoke script refuse to start below this
    llm_timeout_s: float = 30.0  # per request (classification, answers)
    llm_timeout_long_s: float = 90.0  # per request that writes quests (long JSON output)
    # the two calls the team rated blind: the cards (quest_batch / quest_retry) and the full mission
    # (quest_details). Empty = LLM_MODEL. Every other call (rankers, classification, answers) stays on LLM_MODEL
    llm_card_model: str = "openai/gpt-5.6-terra"
    llm_mission_model: str = "openai/gpt-5.6-terra"  # writes the full mission (quest_details)
    # learner `llm_direct` only (the "ChatGPT-style" direct-prompting baseline of the learner trials)
    llm_direct_model: str = "openai/gpt-5.6-terra"
    # trip stamps: the whole stamp drawn by the image model on Complete (full) or nothing (off)
    stamp_art: Literal["full", "off"] = "full"
    stamp_image_model: str = "google/gemini-3.1-flash-lite-image"  # ~$0.04 per 1024 px image (checked 23 Nov 2026)
    # thinking effort sent to models that think (Gemini 3.x, OpenAI o-series / gpt-5). Thinking is billed as output and
    # counts against max_tokens. "none" sends nothing (the model's own default, medium for Gemini 3.8 Flash)
    llm_reasoning_effort: Literal["low", "medium", "high", "none"] = "low"
    research: str = "wikipedia"  # wikipedia | web (G2: + web search, today's events) | off. Never used in mock mode
    research_parallel: int = Field(default=4, ge=1, le=8)
    research_budget_s: float = 8.0  # max seconds a board waits for its sources
    nominatim_user_agent: str = "quest-companion-class-project/0.1 (+https://github.com/gmanty23/quest-app)"  # also sent to Photon
    geocoder: str = "photon"  # photon (parallel, Nominatim as fallback) | nominatim
    photon_url: str = "https://photon.komoot.io"
    geo_parallel: int = Field(default=1, ge=1, le=8)  # Photon requests at once; bursts of 4 got our IP refused
    geo_fallback_budget_s: float = 15.0  # max seconds of (sequential) Nominatim fallback per batch: ~12 names at 1/s
    city: str = "taipei"
    default_learner: str = "al_entropy"  # learner of new trips (the best bandit of the trials); tests pin passthrough in conftest
    fewshot_k: int = Field(default=5, ge=0, le=16)  # learner `fewshot`: up to K past missions as examples (0 = zero-shot)
    fewshot_examples: Literal["relevant", "recent"] = "relevant"  # relevant: shared interests first, recency second
    fusion_rule: Literal["gated", "linear", "logit"] = "gated"  # learner `fusion` (T7): how bandit and AI fits combine
    fusion_w: float = Field(default=0.5, ge=0.0, le=1.0)  # `fusion` linear / logit: weight of the bandit's fit
    llm_mock: bool = False  # real AI by default; LLM_MOCK=1 = offline fixtures (tests always force it)
    geo_mock: bool = False  # real place lookups by default; GEO_MOCK=1 = the city's landmark list only
    data_dir: str = "../data"
    seed: int = 42
    bubble_suggest_every: int = Field(default=3, ge=1)
    bubble_suggest_min_minutes: float = 10.0
    log_level: str = "INFO"  # backend terminal log ("[quest] ..."): INFO = board steps, DEBUG = + prompts, WARNING = quiet
    pregen: bool = True  # pre-generate the next board in the background after accept/decline/abandon/complete
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    @property
    def usage_path(self) -> Path:
        if not self.llm_usage_path:
            return self.data_path / "llm_usage.jsonl"
        p = Path(self.llm_usage_path)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    @property
    def has_key(self) -> bool:
        return bool(self.openrouter_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()


def custom_cities_dir(data_path: Path | None = None) -> Path:
    """Cities the traveller searched for (app/any_city.py): runtime data, not committed."""
    return (data_path or get_settings().data_path) / "custom_cities"


def load_city(city: str, data_path: Path | None = None) -> dict:
    """The city file (viewbox, centre, landmarks): a curated one (data/cities) or one the traveller added."""
    base = data_path or get_settings().data_path
    path = base / "cities" / f"{city}.json"
    if not path.exists():
        path = custom_cities_dir(base) / f"{city}.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def city_label(city: str) -> str:
    """How the app writes the city: "Taipei", "San Sebastián"."""
    try:
        return load_city(city).get("label") or city.replace("_", " ").title()
    except (OSError, ValueError):
        return city.replace("_", " ").title()


def city_prompt_name(city: str) -> str:
    """How the prompts name the city. Curated: "Taipei". Added by the traveller: "Valencia, Spain", so the AI and the
    Wikipedia searches do not mix it up with another place of the same name."""
    try:
        return load_city(city).get("prompt_name") or city.title()
    except (OSError, ValueError):
        return city.title()


# The language help of a city whose file has no `language` (and of notes written before): Taipei's.
DEFAULT_LANGUAGE = {"name": "Mandarin Chinese written in Traditional Chinese characters", "tag": "zh-Hant", "script_label": "中文",
                    "romanisation": "pinyin", "romanisation_hint": "pinyin with tone marks"}


def city_language(city: dict) -> dict:
    """The city's language for SURVIVAL phrases: name, BCP 47 tag, the label of the script and of its romanisation."""
    return {**DEFAULT_LANGUAGE, **(city.get("language") or {})}


def city_guide(city: dict) -> str:
    """The city's `guide` (stable local knowledge, one line per fact) as the prompts' <city_guide>."""
    lines = city.get("guide") or []
    return "\n".join(f"- {x}" for x in lines) if lines else "(no local notes for this city)"


def list_cities(data_path: Path | None = None) -> list[str]:
    """Curated cities first, then the ones the traveller added."""
    base = data_path or get_settings().data_path
    curated = sorted(p.stem for p in (base / "cities").glob("*.json"))
    return curated + sorted(p.stem for p in custom_cities_dir(base).glob("*.json") if p.stem not in curated)


# ---- App constants -------------------------------------------------
INIT_THETA_USER = 0.80
INIT_THETA_AI = 0.00
KEEP_FLOOR = 0.40
RESTORE_THETA = 0.20
RETYPED_FLOOR = 0.80
K_FAV = 3
K_PROBE = 2
N_CANDIDATES = 12  # quest_batch.v8: 5 exploit + 5 probe + 2 wildcard (was 10 = 5 + 3 + 2)
N_CANDIDATES_EXPLOIT = 5
N_CANDIDATES_PROBE = 5  # a real choice for the probe strategies (T4)
N_CANDIDATES_WILDCARD = 2
BOARD_EXPLOIT = 3
BOARD_PROBE = 2
BOARD_SIZE = BOARD_EXPLOIT + BOARD_PROBE  # what a learner picks (the Learner contract, unchanged)
BOARD_WILDCARD = 1  # added by the app after learner.select, the same for every learner
BOARD_SIZE_TOTAL = BOARD_SIZE + BOARD_WILDCARD  # cards on screen
MAX_BUBBLES_PER_QUEST = 3  # "better too many than too few": exploit 1-3 favourites; probe 1 probe + 0-2 favourites
MAX_BOARD_RETRIES = 1
TIRED_MAX_KM = 1.0
# "How far will you go?": radius per level; None = the city's own search box, no km limit (today's behaviour)
MOBILITY_KM: dict[str, float | None] = {"neighbourhood": 2.0, "nearby": 5.0, "city": None, "region": 40.0}

# ---- Learner constants (shared by the learners) ----------------------
ETA = {"rigid": 0.25, "balanced": 0.35, "flexible": 0.50}
NU = {"rigid": 0.25, "balanced": 0.45, "flexible": 0.70}
LAMBDA = 0.02
AL_THOMPSON_S = 1.0  # Thompson probe strategy (T4): theta sample = theta + s*z/sqrt(v); tune 0.5-1.5 on one persona, then freeze
THETA_CLIP = 2.0
PROMOTE_AT = 0.15
AVOID_THETA = -0.5
USER_AVOID_THETA = -1.0  # theta of an interest the user said to avoid (typed)
AVOID_D = 2

# ---- LLM price table (USD per 1M tokens: prompt, completion). Checked 18 Nov 2026 on OpenRouter's model list ---
# Used only when OpenRouter does not report the request's cost itself (usage.cost).
LLM_PRICES = {
    "openai/gpt-4o-mini": (0.15, 0.60),
    "openai/gpt-4.1-mini": (0.40, 1.60),
    "openai/gpt-4.1": (2.00, 8.00),
    "anthropic/claude-haiku-5.5": (0.10, 0.50),
    "anthropic/claude-sonnet-5.5": (2.00, 10.00),  # checked 23 Nov 2026 (model A/B, docs/LIVE_MODELS_REPORT.md)
    "google/gemini-3.8-flash": (0.83, 4.12),
    "anthropic/claude-opus-5.5": (4.00, 20.00),  # checked 25 Nov 2026 (mission A/B, scripts/mission_ab.py)
    "openai/gpt-5.6-terra": (2.00, 12.00),  # checked 25 Nov 2026 (mission A/B); no temperature
}
# An image whose cost OpenRouter does not report is charged this (conservative; gemini-3.1-flash-lite-image ~ $0.04)
UNKNOWN_IMAGE_PRICE_USD = 0.10
UNKNOWN_MODEL_PRICE = (5.00, 15.00)  # a model missing from the table is charged this (conservative), never $0
