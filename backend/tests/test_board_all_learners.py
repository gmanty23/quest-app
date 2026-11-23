"""Every registered learner still builds a full board from the 12-candidate batch (DECISIONS #105: 5 exploit + 5 probe +
2 wildcard). A regression guard for changes to the candidate counts or the shared board helper."""
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.state import get_store
from learners import LEARNERS


@pytest.mark.parametrize("name", sorted(LEARNERS))
def test_every_learner_builds_a_full_board(name):
    j = TestClient(app).get("/board", params={"learner": name}).json()
    roles = [c["role"] for c in j["board"]]
    assert roles == ["exploit"] * config.BOARD_EXPLOIT + ["probe"] * config.BOARD_PROBE + ["wildcard"], roles
    assert j["meta"]["learner"] == name and j["meta"]["retry"] is None  # no targeted retry was needed

    st = get_store().state
    shown = {c["candidate"]["quest_id"] for c in j["board"]}
    written = [c for c in st.candidates.values() if c.llm_role == "probe"]
    assert len(written) == config.N_CANDIDATES_PROBE  # the learner chose its 2 probes from 5
    probe_cards = [c for c in j["board"] if c["role"] == "probe"]
    assert all(c["candidate"]["quest_id"] in {w.quest_id for w in written} for c in probe_cards)
    assert len(shown) == config.BOARD_SIZE_TOTAL  # no duplicate cards
    for c in j["board"]:
        assert c["p"] is None or 0.0 <= c["p"] <= 1.0
