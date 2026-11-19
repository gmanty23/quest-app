import json

import pytest

from app import config


def test_mock_defaults(mock_env):
    s = config.get_settings()
    assert s.llm_mock and s.geo_mock and not s.has_key
    assert s.data_path == mock_env


def test_spec_constants():
    assert (config.K_FAV, config.K_PROBE) == (3, 2)
    assert (config.BOARD_EXPLOIT, config.BOARD_PROBE, config.BOARD_SIZE) == (3, 2, 5)
    assert config.N_CANDIDATES == config.N_CANDIDATES_EXPLOIT + config.N_CANDIDATES_PROBE + config.N_CANDIDATES_WILDCARD == 10
    assert (config.BOARD_WILDCARD, config.BOARD_SIZE_TOTAL) == (1, 6)  # the skeleton adds 1 wildcard after select
    assert (config.KEEP_FLOOR, config.RESTORE_THETA, config.RETYPED_FLOOR) == (0.40, 0.20, 0.80)
    assert config.TIRED_MAX_KM == 1.0
    assert config.ETA == {"rigid": 0.25, "balanced": 0.35, "flexible": 0.50}


CURATED = ["florence", "hong_kong", "kaohsiung", "kyoto", "seoul", "taichung", "tainan", "taipei", "tokyo"]


def test_curated_city_list():
    assert config.list_cities() == CURATED


@pytest.mark.parametrize("key", CURATED)
def test_every_curated_city_file_is_complete_and_consistent(key):
    """DECISIONS #96: what the pipeline needs from a city, checked for every committed file."""
    from zoneinfo import ZoneInfo
    c = config.load_city(key)
    assert {"city", "country", "timezone", "label", "region", "center", "viewbox", "landmarks"} <= set(c)
    ZoneInfo(c["timezone"])  # a real time zone ("today's events")
    assert c["region"] in {"Taiwan", "East Asia", "Europe"}
    vb, ctr = c["viewbox"], c["center"]
    assert vb["south"] < ctr["lat"] < vb["north"] and vb["west"] < ctr["lng"] < vb["east"]
    assert len(c["landmarks"]) >= 10
    names = [lm["name"].lower() for lm in c["landmarks"]]
    assert len(names) == len(set(names)), key
    for lm in c["landmarks"]:
        assert {"name", "lat", "lng", "neighborhood", "indoor", "aliases"} <= set(lm), lm
        assert vb["south"] <= lm["lat"] <= vb["north"] and vb["west"] <= lm["lng"] <= vb["east"], lm["name"]


def test_city_files_load():
    t = config.load_city("taipei")
    assert len(t["landmarks"]) >= 40
    vb = t["viewbox"]
    for lm in t["landmarks"]:
        assert vb["south"] <= lm["lat"] <= vb["north"], lm["name"]
        assert vb["west"] <= lm["lng"] <= vb["east"], lm["name"]
    names = [lm["name"] for lm in t["landmarks"]]
    assert len(names) == len(set(names))
    json.dumps(t)
