import pytest

from app import config
from app.llm import MISSING_KEY_MESSAGE, LLMConfigError, LLMService


def test_real_mode_without_key_fails_clearly(monkeypatch, mock_env):
    monkeypatch.setenv("LLM_MOCK", "0")
    config.get_settings.cache_clear()
    with pytest.raises(LLMConfigError, match="No OpenRouter key found"):
        LLMService().call("archetype", {"top_bubbles": "x", "stamps": "y"})
    assert "backend/.env" in MISSING_KEY_MESSAGE and "LLM_MOCK=1" in MISSING_KEY_MESSAGE
    assert not (mock_env / "llm_usage.jsonl").exists()  # nothing was sent, nothing logged
