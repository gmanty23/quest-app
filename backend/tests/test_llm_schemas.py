import pytest

from app.llm import CALLS, strict_schema


def walk(node, path=""):
    if isinstance(node, dict):
        yield path, node
        for k, v in node.items():
            if k == "properties":
                for name, sub in v.items():
                    yield from walk(sub, f"{path}/{name}")
            else:
                yield from walk(v, f"{path}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, f"{path}[{i}]")


@pytest.mark.parametrize("call", sorted(CALLS))
def test_strict_schema_is_closed_and_required(call):
    schema = strict_schema(CALLS[call].output)
    n_obj = 0
    for path, node in walk(schema):
        assert "default" not in node, path
        if "properties" in node:
            n_obj += 1
            assert node["additionalProperties"] is False, path
            assert node["required"] == list(node["properties"]), path
    assert n_obj >= 1


def test_field_named_title_survives():
    # 'title' is both a schema keyword and a field name: only the keyword must be dropped
    schema = strict_schema(CALLS["archetype"].output)
    assert "title" in schema["properties"] and "bio" in schema["properties"]
