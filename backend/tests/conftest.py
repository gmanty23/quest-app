"""Test setup: always mock mode, always a temp data dir (never touch the real data/)."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app import config, state

REAL_DATA = config.REPO_DIR / "data"


@pytest.fixture(autouse=True)
def mock_env(monkeypatch, tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    shutil.copytree(REAL_DATA / "cities", data / "cities")
    seed = REAL_DATA / "seed_state.json"
    if seed.exists():
        shutil.copy(seed, data / "seed_state.json")
    monkeypatch.setenv("LLM_MOCK", "1")
    monkeypatch.setenv("GEO_MOCK", "1")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("DATA_DIR", str(data))
    monkeypatch.setenv("CITY", "taipei")
    monkeypatch.setenv("SEED", "42")
    config.get_settings.cache_clear()
    state.reset_store()
    yield data
    state.reset_store()
    config.get_settings.cache_clear()
