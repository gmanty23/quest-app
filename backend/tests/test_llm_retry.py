import json

import pytest

from app import config
from app.llm import LLMService, read_usage, usage_summary
from tests.helpers import GOOD_ARCHETYPE, FakeClient


@pytest.fixture
def real(monkeypatch, mock_env):
    monkeypatch.setenv("LLM_MOCK", "0")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-SECRET123")
    config.get_settings.cache_clear()
    yield mock_env
    config.get_settings.cache_clear()


VARS = {"top_bubbles": "x", "stamps": "y"}


def test_valid_first_try(real):
    c = FakeClient([GOOD_ARCHETYPE])
    res = LLMService(client=c).call("archetype", VARS)
    assert res.ok and res.attempts == 1 and res.output.title == "Night Market Nomad"
    assert res.model == "openai/gpt-4o-mini" and res.prompt_tokens == 1000
    assert res.cost_usd == pytest.approx((1000 * 0.15 + 500 * 0.60) / 1e6)
    kw = c.calls[0]
    assert kw["temperature"] == 0.7 and kw["extra_body"] == {"provider": {"require_parameters": True}, "usage": {"include": True}}
    rf = kw["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    assert rf["json_schema"]["schema"]["additionalProperties"] is False
    rows = read_usage(real / "llm_usage.jsonl")
    assert len(rows) == 1 and rows[0]["ok"] and rows[0]["attempt"] == 1


def test_invalid_then_valid_uses_fallback_model(real):
    c = FakeClient(['{"title": "x"}', GOOD_ARCHETYPE])
    res = LLMService(client=c).call("archetype", VARS)
    assert res.ok and res.attempts == 2 and res.model == "openai/gpt-4.1-mini"
    assert [k["model"] for k in c.calls] == ["openai/gpt-4o-mini", "openai/gpt-4.1-mini"]
    rows = read_usage(real / "llm_usage.jsonl")
    assert [(r["attempt"], r["ok"]) for r in rows] == [(1, False), (2, True)]  # one usage line per attempt
    assert usage_summary(real / "llm_usage.jsonl")["n_calls"] == 2


def test_two_failures_return_safe_fallback(real):
    c = FakeClient(["not json", RuntimeError("boom")])
    res = LLMService(client=c).call("quest_batch", __import__("tests.helpers", fromlist=["x"]).qb_vars(), {})
    assert not res.ok and res.output.quests == [] and res.attempts == 2 and len(res.errors) == 2


def test_fallbacks_per_call(real):
    for call, vars_, check in [
        ("decline_reason", {"quest_title": "t", "quest_place": "p", "quest_bubbles": "b", "text": "ouch"},
         lambda o: o.parts[0].kind == "SITUATIONAL" and o.parts[0].text == "ouch"),
        ("archetype", VARS, lambda o: o.title == "Curious Traveller"),
        ("bubble_extract", {"source": "s", "existing": "e", "message": "m"}, lambda o: o.bubbles == []),
    ]:
        c = FakeClient(["x", "y"])
        ctx = {"text": "ouch"}
        res = LLMService(client=c).call(call, vars_, ctx)
        assert not res.ok and check(res.output)
    res = LLMService(client=FakeClient(["x", "y"])).call("archetype", VARS, {"current": {"title": "Old", "bio": "Bio."}})
    assert res.output.title == "Old"  # keep the current archetype


def test_key_never_logged(real):
    c = FakeClient([RuntimeError("401 bad key sk-or-SECRET123"), RuntimeError("again sk-or-SECRET123")])
    res = LLMService(client=c).call("archetype", VARS)
    text = (real / "llm_usage.jsonl").read_text()
    assert "SECRET123" not in text and "SECRET123" not in " ".join(res.errors) and "***" in text


def test_reasoning_models_get_low_effort(real, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai/o4-mini")
    config.get_settings.cache_clear()
    c = FakeClient([GOOD_ARCHETYPE])
    LLMService(client=c).call("archetype", VARS)
    assert c.calls[0]["extra_body"]["reasoning"] == {"effort": "low"}
