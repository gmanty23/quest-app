"""Test setup: always mock mode, always a temp data dir (never touch the real data/).

Every setting that backend/.env could change is pinned here, so a developer's .env (real key, LLM_MOCK=0, another
model, PREGEN=0, ...) can never change what the default test run does. Live tests (tests/live/, `pytest -m live`)
override this fixture.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app import config, state

REAL_DATA = config.REPO_DIR / "data"
# Tests start from a trip with 9 interests; the committed data/seed_state.json is a blank trip (DECISIONS #89).
TEST_SEED = Path(__file__).resolve().parent / "fixtures" / "seed_state.json"


PINNED_ENV = {
    "LLM_MOCK": "1",
    "GEO_MOCK": "1",
    "OPENROUTER_API_KEY": "",
    "CITY": "taipei",
    "SEED": "42",
    "LLM_MODEL": "openai/gpt-4o-mini",
    "LLM_FALLBACK_MODEL": "openai/gpt-4.1-mini",
    "LLM_BUDGET_USD": "5.0",
    "LLM_USAGE_PATH": "",
    "LIVE_MIN_REMAINING_USD": "0.5",
    "DEFAULT_LEARNER": "passthrough",
    "FEWSHOT_K": "5",
    "FEWSHOT_EXAMPLES": "relevant",
    "FUSION_RULE": "gated",
    "FUSION_W": "0.5",
    "PREGEN": "1",
    "LOG_LEVEL": "WARNING",  # keep test output quiet
    "BUBBLE_SUGGEST_EVERY": "3",
    "BUBBLE_SUGGEST_MIN_MINUTES": "10",
    "NOMINATIM_USER_AGENT": "quest-app-tests/0.1",
    "GEOCODER": "photon",
    "PHOTON_URL": "https://photon.invalid",  # never reached: GEO_MOCK=1 in tests
    "GEO_PARALLEL": "4",
    "GEO_FALLBACK_BUDGET_S": "6",
    "RESEARCH": "off",  # live sources only in real mode; tests use fake transports
    "LLM_MISSION_MODEL": "openai/gpt-4.1",
    "LLM_CARD_MODEL": "",  # empty = LLM_MODEL, so tests that set LLM_MODEL steer the cards too
    "STAMP_ART": "full",
    "STAMP_IMAGE_MODEL": "google/gemini-3.1-flash-lite-image",
}


@pytest.fixture(autouse=True)
def mock_env(monkeypatch, tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    shutil.copytree(REAL_DATA / "cities", data / "cities")
    shutil.copy(TEST_SEED, data / "seed_state.json")
    monkeypatch.setattr(state, "SEED_FALLBACK", TEST_SEED)
    for k, v in PINNED_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("DATA_DIR", str(data))
    config.get_settings.cache_clear()
    state.reset_store()
    from app import verifier
    verifier._PHOTON_DOWN_UNTIL.clear()  # the geocoder's circuit breaker is process-wide: never leak it between tests
    yield data
    state.reset_store()
    config.get_settings.cache_clear()
