"""Live harness check (no LLM call, $0): the settings really are the real-mode ones and usage goes to data/."""
from __future__ import annotations

import pytest

from app import config

from .conftest import REAL_USAGE

pytestmark = pytest.mark.live


def test_live_settings_are_real_and_usage_is_logged_to_the_real_file(mock_env):
    s = config.get_settings()
    assert not s.llm_mock and s.has_key
    assert s.usage_path == REAL_USAGE.resolve()
    assert s.data_path == mock_env  # state stays in a temp dir
