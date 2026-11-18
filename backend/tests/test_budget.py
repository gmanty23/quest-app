"""Phase 2 P1: the LLM budget guard (LLM_BUDGET_USD against the cumulative cost in llm_usage.jsonl)."""
from __future__ import annotations

import json

import pytest

from app import config, state
from app.llm import LLMBudgetError, LLMService, budget_status, read_usage, spent_usd
from app.pregen import pregenerate
from app.suggest import maybe_suggest
from fastapi.testclient import TestClient

from app.main import app
from tests.helpers import GOOD_ARCHETYPE, FakeClient

VARS = {"top_bubbles": "x", "stamps": "y"}


@pytest.fixture
def real(monkeypatch, mock_env):
    monkeypatch.setenv("LLM_MOCK", "0")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-SECRET123")
    config.get_settings.cache_clear()
    yield mock_env
    config.get_settings.cache_clear()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def client_real(real):
    return TestClient(app)


def spend(data, usd: float, n: int = 1) -> None:
    with open(data / "llm_usage.jsonl", "a") as f:
        for _ in range(n):
            f.write(json.dumps({"call_type": "quest_batch", "prompt_version": "v1", "cost_usd": usd / n}) + "\n")


def test_spent_is_read_from_the_usage_file_and_follows_appends(mock_env):
    path = mock_env / "llm_usage.jsonl"
    assert spent_usd(path) == 0.0
    spend(mock_env, 1.25, n=5)
    assert spent_usd(path) == pytest.approx(1.25)
    spend(mock_env, 0.5)
    assert spent_usd(path) == pytest.approx(1.75)  # incremental read picks up new lines


def test_a_half_written_line_is_counted_once_complete(mock_env):
    path = mock_env / "llm_usage.jsonl"
    path.write_text('{"cost_usd": 1.0}\n{"cost_usd": 2')
    assert spent_usd(path) == pytest.approx(1.0)
    with open(path, "a") as f:
        f.write('.0}\n')
    assert spent_usd(path) == pytest.approx(3.0)


def test_over_budget_refuses_the_call_before_any_request(real):
    spend(real, 5.0)
    c = FakeClient([GOOD_ARCHETYPE])
    with pytest.raises(LLMBudgetError) as e:
        LLMService(client=c).call("archetype", VARS)
    assert c.calls == []  # no request was sent
    assert str(e.value) == "LLM budget of $5.00 reached; raise LLM_BUDGET_USD in backend/.env"


def test_raising_the_budget_lets_calls_through_again(real, monkeypatch):
    spend(real, 5.0)
    monkeypatch.setenv("LLM_BUDGET_USD", "6")
    config.get_settings.cache_clear()
    assert LLMService(client=FakeClient([GOOD_ARCHETYPE])).call("archetype", VARS).ok


def test_the_fallback_attempt_is_also_checked(real, monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "0.001")
    config.get_settings.cache_clear()
    c = FakeClient(['{"title": "x"}', GOOD_ARCHETYPE], cost=0.002)  # the first attempt spends past the budget
    with pytest.raises(LLMBudgetError):
        LLMService(client=c).call("archetype", VARS)
    assert len(c.calls) == 1


def test_mock_calls_are_never_blocked(mock_env):
    spend(mock_env, 100.0)
    assert LLMService().call("archetype", VARS, {}).ok


def test_openrouter_reported_cost_beats_the_price_table(real):
    res = LLMService(client=FakeClient([GOOD_ARCHETYPE], cost=0.0123)).call("archetype", VARS)
    assert res.cost_usd == pytest.approx(0.0123)
    row = read_usage(real / "llm_usage.jsonl")[-1]
    assert row["cost_usd"] == pytest.approx(0.0123) and row["cost_source"] == "openrouter"


def test_price_table_is_used_when_no_cost_is_reported(real):
    LLMService(client=FakeClient([GOOD_ARCHETYPE])).call("archetype", VARS)
    row = read_usage(real / "llm_usage.jsonl")[-1]
    assert row["cost_source"] == "price_table"
    assert row["cost_usd"] == pytest.approx((1000 * 0.15 + 500 * 0.60) / 1e6)


def test_an_unknown_model_is_never_free(real, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "someone/new-model")
    config.get_settings.cache_clear()
    res = LLMService(client=FakeClient([GOOD_ARCHETYPE])).call("archetype", VARS)
    pin, pout = config.UNKNOWN_MODEL_PRICE
    assert res.cost_usd > 0 and res.cost_usd == pytest.approx((1000 * pin + 500 * pout) / 1e6)
    assert read_usage(real / "llm_usage.jsonl")[-1]["cost_source"] == "unknown_model_default"


def test_routes_answer_402_with_the_message(real, client_real):
    spend(real, 5.0)
    r = client_real.post("/archetype")
    assert r.status_code == 402 and "LLM budget of $5.00 reached" in r.json()["detail"]
    r = client_real.get("/board?refresh=true")
    assert r.status_code == 402 and "LLM_BUDGET_USD" in r.json()["detail"]


def test_background_tasks_skip_silently_over_budget(real):
    spend(real, 5.0)
    store = state.get_store()
    assert pregenerate(store) is False and store.pregen is None
    assert maybe_suggest(store) == []


def test_reset_does_not_reset_the_spend(real, client_real):
    spend(real, 1.0)
    client_real.post("/dev/reset")
    assert spent_usd(real / "llm_usage.jsonl") == pytest.approx(1.0)


def test_telemetry_shows_budget_and_spend(mock_env, client):
    spend(mock_env, 1.5)
    t = client.get("/dev/telemetry").json()
    assert t["budget_usd"] == 5.0 and t["spent_usd"] == pytest.approx(1.5) and t["remaining_usd"] == pytest.approx(3.5)
    assert budget_status()["remaining_usd"] == pytest.approx(3.5)


def test_tests_ignore_env_file_overrides():
    s = config.get_settings()
    assert s.llm_mock and s.geo_mock and not s.has_key
    assert s.llm_model == "openai/gpt-4o-mini" and s.llm_fallback_model == "openai/gpt-4.1-mini"
    assert s.llm_budget_usd == 5.0 and s.pregen and s.default_learner == "passthrough"
