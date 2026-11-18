"""The smoke script's flow, offline (mock mode, --mock-ok): it must work before anyone spends money on it."""
from __future__ import annotations

import importlib.util
import os

from app import config, state
from tests.conftest import REAL_DATA


def load():
    spec = importlib.util.spec_from_file_location("live_smoke", config.BACKEND_DIR / "scripts" / "live_smoke.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_smoke_flow_runs_in_mock_mode_and_reports(capsys, monkeypatch, mock_env):
    real_usage = REAL_DATA / "llm_usage.jsonl"
    size = real_usage.stat().st_size if real_usage.exists() else 0
    mod = load()
    state.reset_store()
    config.get_settings.cache_clear()
    assert mod.main(["--boards", "3", "--mock-ok"]) == 0
    out = capsys.readouterr().out
    assert "board 2 (pre-generated)" in out and "served on Refresh" in out
    assert "## Boards" in out and "## Calls by type" in out and "quest_details" in out
    assert "with NO AI call" in out
    assert (real_usage.stat().st_size if real_usage.exists() else 0) == size  # the real log is untouched in tests
    assert "sk-or" not in out


def test_it_refuses_without_real_mode(capsys, mock_env):
    mod = load()
    config.get_settings.cache_clear()
    assert mod.main(["--no-write"]) == 2
    assert "Refusing" in capsys.readouterr().out
