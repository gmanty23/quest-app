import re
from pathlib import Path

import pytest

from app import llm
from app.llm import CALLS, load_template, placeholders, prompt_path, render
from tests.helpers import qb_vars

REPO = Path(__file__).resolve().parents[2]
HEADER1 = "# STATUS: DRAFT — TEMPLATE TO REVIEW (TODO(prompt-review))"


@pytest.mark.parametrize("call", sorted(CALLS))
def test_prompt_file_is_a_draft_template(call):
    lines = prompt_path(call).read_text(encoding="utf-8").splitlines()
    assert lines[0] == HEADER1
    assert lines[1].startswith(f"# call: {call} | version: {CALLS[call].version} | owner:") and "last reviewed: never" in lines[1]
    body = load_template(call)
    assert not body.startswith("#") and "<task>" in body or "<role>" in body


@pytest.mark.parametrize("call", sorted(CALLS))
def test_only_placeholders_use_braces(call):
    body = load_template(call)
    assert len(re.findall(r"[{}]", body)) == 2 * len(re.findall(r"\{\w+\}", body))


def test_render_fills_and_rejects_missing():
    out = render(load_template("quest_batch"), qb_vars())
    assert "{" not in out and "Night Markets" in out and "Taipei" in out
    with pytest.raises(KeyError):
        render(load_template("quest_batch"), {"city": "x"})


def test_every_prompt_is_indexed_in_prompts_md():
    index = (REPO / "docs" / "PROMPTS.md").read_text(encoding="utf-8")
    files = sorted(p.name for p in (Path(llm.__file__).parent / "prompts").glob("*.txt"))
    assert set(prompt_path(c).name for c in CALLS) <= set(files)  # every current version exists
    for f in files:  # superseded versions stay on disk (evaluation runs stay comparable) and stay indexed
        assert f"`{f}`" in index, f
    assert "draft" in index


def test_code_that_builds_prompts_carries_todo():
    assert "TODO(prompt-review)" in Path(llm.__file__).read_text(encoding="utf-8")
