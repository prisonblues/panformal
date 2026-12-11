"""The `json` format: the profile's content as JSON, and why it cannot drift from it."""

import re

import pytest
from conftest import FIXTURES, ROOT, fixture_names

from panformal import FORMATS, convert, model, read, vocab


@pytest.mark.parametrize("name", fixture_names())
def test_profile_to_json_to_profile_is_exact(name):
    lrml = (FIXTURES / name / "reading.lrml").read_text("utf-8")
    json_text = convert(read(lrml, "legalruleml"), "json").text
    assert convert(read(json_text, "json"), "legalruleml").text == lrml


@pytest.mark.parametrize("name", fixture_names())
def test_json_to_profile_to_json_is_exact(name):
    json_text = (FIXTURES / name / "expected" / "json" / "output.panformal.json").read_text("utf-8")
    lrml = convert(read(json_text, "json"), "legalruleml").text
    assert convert(read(lrml, "legalruleml"), "json").text == json_text


def test_json_is_versioned_by_the_profile_version():
    assert model.SCHEMA["properties"]["profile_version"]["const"] == vocab.PROFILE_VERSION
    assert model.SCHEMA["$id"] == vocab.JSON_SCHEMA_ID
    assert FORMATS["json"].extensions == (".panformal.json",)


def test_json_carries_every_construct():
    assert {s.level for s in FORMATS["json"].coverage.values()} == {"full"}


def _schema_keys(node: object) -> set[str]:
    keys: set[str] = set()
    if isinstance(node, dict):
        keys |= set(node.get("properties", {}))
        for child in node.values():
            keys |= _schema_keys(child)
    elif isinstance(node, list):
        for child in node:
            keys |= _schema_keys(child)
    return keys


def _mapped_keys() -> set[str]:
    """The JSON keys in the first column of PROFILE.md's mapping table."""
    text = (ROOT / "docs" / "PROFILE.md").read_text("utf-8")
    section = re.split(r"^## \d+\. The JSON form$", text, flags=re.M)[1].split("\n## ", 1)[0]
    return set(re.findall(r"^\| `([^`|]+)` \|", section, re.M))


def test_every_json_key_is_in_the_profile_mapping_table():
    assert _schema_keys(model.SCHEMA) - _mapped_keys() == set()
    assert _mapped_keys() - _schema_keys(model.SCHEMA) == set()
