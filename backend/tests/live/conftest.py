"""Live tests: REAL OpenRouter calls that cost money. Opt-in only: `cd backend && pytest -m live -s`.

Every module here sets `pytestmark = pytest.mark.live`, so the default run (`addopts = -m "not live"`) skips them.

What this conftest does:
- overrides the root `mock_env` fixture: the mock pins are removed, so settings come from the environment and
  backend/.env as in the real app (the test code never opens .env itself; pydantic-settings does, as the app does);
- keeps a temporary data dir (a copy of the cities and the seed) so the real data/ state is never touched, BUT logs
  usage to the real data/llm_usage.jsonl so live spend counts against LLM_BUDGET_USD like any other spend;
- skips when LLM_MOCK is on or no key is set, and refuses to start when the remaining budget is below
  LIVE_MIN_REMAINING_USD;
- prints the run's total cost at the end of the session.
"""
from __future__ import annotations

import json
import shutil

import pytest

from app import config, state
from app.llm import budget_status

from ..conftest import PINNED_ENV, REAL_DATA, TEST_SEED

REAL_USAGE = REAL_DATA / "llm_usage.jsonl"


def _usage_size() -> int:
    return REAL_USAGE.stat().st_size if REAL_USAGE.exists() else 0


@pytest.fixture(scope="session", autouse=True)
def live_cost_report(request):
    start = _usage_size()
    yield
    rows = []
    if REAL_USAGE.exists():
        with open(REAL_USAGE, "rb") as f:
            f.seek(start)
            rows = [json.loads(line) for line in f.read().splitlines() if line.strip()]
    cost = sum(r.get("cost_usd", 0.0) for r in rows)
    by_call: dict[str, list[float]] = {}
    for r in rows:
        by_call.setdefault(r["call_type"], []).append(r.get("cost_usd", 0.0))
    tr = request.config.pluginmanager.get_plugin("terminalreporter")
    if tr is not None and rows:
        tr.write_line("")
        tr.write_line(f"LIVE RUN COST: ${cost:.5f} over {len(rows)} LLM requests")
        for k, v in sorted(by_call.items()):
            tr.write_line(f"  {k}: {len(v)} requests, ${sum(v):.5f}")


@pytest.fixture(autouse=True)
def mock_env(monkeypatch, tmp_path):  # overrides tests/conftest.py::mock_env for live tests
    data = tmp_path / "data"
    data.mkdir()
    shutil.copytree(REAL_DATA / "cities", data / "cities")
    shutil.copy(TEST_SEED, data / "seed_state.json")  # a trip with interests, so boards can be written
    monkeypatch.setattr(state, "SEED_FALLBACK", TEST_SEED)
    for k in PINNED_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DATA_DIR", str(data))
    monkeypatch.setenv("LLM_USAGE_PATH", str(REAL_USAGE))
    config.get_settings.cache_clear()
    state.reset_store()
    s = config.get_settings()
    if s.llm_mock or not s.has_key:
        pytest.skip("live tests need LLM_MOCK=0 and OPENROUTER_API_KEY in backend/.env")
    b = budget_status(s)
    if b["remaining_usd"] < s.live_min_remaining_usd:
        pytest.skip(f"remaining LLM budget ${b['remaining_usd']:.2f} is below LIVE_MIN_REMAINING_USD "
                    f"(${s.live_min_remaining_usd:.2f}); raise LLM_BUDGET_USD in backend/.env")
    yield data
    state.reset_store()
    config.get_settings.cache_clear()
