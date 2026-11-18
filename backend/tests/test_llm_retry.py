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


def test_invalid_reply_gets_a_repair_retry_on_the_same_model_that_names_the_errors(real):
    c = FakeClient(['{"title": "x"}', GOOD_ARCHETYPE])
    res = LLMService(client=c).call("archetype", VARS)
    assert res.ok and res.attempts == 2 and res.model == "openai/gpt-4o-mini"
    assert [k["model"] for k in c.calls] == ["openai/gpt-4o-mini", "openai/gpt-4o-mini"]
    msgs = c.calls[1]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[1]["content"] == '{"title": "x"}'  # the model sees its own bad reply ...
    assert "bio: Field required" in msgs[2]["content"]  # ... and exactly what was wrong
    rows = read_usage(real / "llm_usage.jsonl")
    assert [(r["attempt"], r["ok"], r.get("retry_reason")) for r in rows] == [(1, False, None), (2, True, "validation")]
    assert "bio: Field required" in rows[0]["error"]  # the log says why, not just "invalid output"
    assert usage_summary(real / "llm_usage.jsonl")["n_calls"] == 2


def test_failed_repair_falls_back_to_the_fallback_model(real):
    c = FakeClient(['{"title": "x"}', "still not json", GOOD_ARCHETYPE])
    res = LLMService(client=c).call("archetype", VARS)
    assert res.ok and res.attempts == 3 and res.model == "openai/gpt-4.1-mini"
    assert [k["model"] for k in c.calls] == ["openai/gpt-4o-mini", "openai/gpt-4o-mini", "openai/gpt-4.1-mini"]
    assert len(c.calls[2]["messages"]) == 1  # the fallback model gets the plain prompt
    rows = read_usage(real / "llm_usage.jsonl")
    assert [r.get("retry_reason") for r in rows] == [None, "validation", "fallback_model"]


def test_an_api_error_skips_the_repair_and_goes_to_the_fallback_model(real):
    c = FakeClient([RuntimeError("timeout"), GOOD_ARCHETYPE])
    res = LLMService(client=c).call("archetype", VARS)
    assert res.ok and res.attempts == 2 and [k["model"] for k in c.calls] == ["openai/gpt-4o-mini", "openai/gpt-4.1-mini"]


def test_all_failures_return_safe_fallback(real):
    c = FakeClient(["not json", RuntimeError("boom"), RuntimeError("boom again")])
    res = LLMService(client=c).call("quest_batch", __import__("tests.helpers", fromlist=["x"]).qb_vars(), {})
    assert not res.ok and res.output.quests == [] and res.attempts == 3 and len(res.errors) == 3


def test_count_bounds_are_enforced_by_validation_not_by_the_schema(real):
    import json as _json

    from app.llm import strict_schema
    from app.llm_schemas import QuestBatch

    sent = _json.dumps(strict_schema(QuestBatch))
    assert "minItems" not in sent and "maxItems" not in sent and "minLength" not in sent
    quest = {"title": "t", "place_query": "Taipei 101", "neighborhood": "Xinyi", "used_bubble_ids": ["b_x"], "role": "exploit",
             "why_this_fits": "w", "indoor": True, "social_level": 1, "cost_tier": "free", "badge_motto": "m",
             "main_mission": "m", "subquests": ["only one"], "field_notes": [], "wildcard_tag": None}
    good = {**quest, "subquests": ["a", "b", "c"],
            "field_notes": [{"type": "LORE", "title": "t", "text": "x"}, {"type": "HINT", "title": "t", "text": "y"}]}
    c = FakeClient([_json.dumps({"quests": [quest]}), _json.dumps({"quests": [good]})])
    res = LLMService(client=c).call("quest_batch", __import__("tests.helpers", fromlist=["x"]).qb_vars(), {})
    assert res.ok and res.attempts == 2
    fix = c.calls[1]["messages"][2]["content"]
    assert "quests.0.subquests" in fix and "quests.0.field_notes" in fix


def test_requests_carry_a_timeout_and_max_tokens_and_the_sdk_does_not_retry(real):
    c = FakeClient([GOOD_ARCHETYPE, _good_batch()])
    LLMService(client=c).call("archetype", VARS)
    LLMService(client=c).call("quest_batch", __import__("tests.helpers", fromlist=["x"]).qb_vars(), {})
    s = config.get_settings()
    assert c.calls[0]["timeout"] == s.llm_timeout_s and c.calls[0]["max_tokens"] == 1500
    assert c.calls[1]["timeout"] == s.llm_timeout_long_s and c.calls[1]["max_tokens"] == 8000
    svc = LLMService()
    assert svc._get_client().max_retries == 0  # no hidden SDK retries: every retry is ours and logged


def _good_batch() -> str:
    q = {"title": "t", "place_query": "Taipei 101", "neighborhood": "Xinyi", "used_bubble_ids": ["b_x"], "role": "exploit",
         "why_this_fits": "w", "indoor": True, "social_level": 1, "cost_tier": "free", "badge_motto": "m",
         "main_mission": "m", "subquests": ["a", "b", "c"],
         "field_notes": [{"type": "LORE", "title": "t", "text": "x"}, {"type": "HINT", "title": "t", "text": "y"}],
         "wildcard_tag": None}
    return json.dumps({"quests": [q]})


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
