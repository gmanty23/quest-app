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
    "PREGEN": "1",
    "BUBBLE_SUGGEST_EVERY": "3",
    "BUBBLE_SUGGEST_MIN_MINUTES": "10",
    "NOMINATIM_USER_AGENT": "quest-app-tests/0.1",
    "GEOCODER": "photon",
    "PHOTON_URL": "https://photon.invalid",  # never reached: GEO_MOCK=1 in tests
    "GEO_PARALLEL": "4",
    "GEO_FALLBACK_BUDGET_S": "6",
    "RESEARCH": "off",  # live sources only in real mode; tests use fake transports
    "LLM_MISSION_MODEL": "openai/gpt-4.1",
}


@pytest.fixture(autouse=True)
def mock_env(monkeypatch, tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    shutil.copytree(REAL_DATA / "cities", data / "cities")
    seed = REAL_DATA / "seed_state.json"
    if seed.exists():
        shutil.copy(seed, data / "seed_state.json")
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
