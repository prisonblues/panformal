"""Formats from other packages, registered through the panformal.formats entry points."""

from importlib.metadata import EntryPoint

import pytest

from panformal import convert, formats, model
from panformal.constructs import CONSTRUCTS
from panformal.formats import l4


def install(monkeypatch, *points: EntryPoint) -> None:
    import importlib.metadata

    def fake_entry_points(group: str):
        assert group == formats.PLUGIN_GROUP
        return list(points)

    monkeypatch.setattr(importlib.metadata, "entry_points", fake_entry_points)
    monkeypatch.setattr(formats, "_plugins_loaded", False)
    monkeypatch.setattr(formats, "FORMATS", dict(formats.FORMATS))


PLUGIN = formats.Format(
    name="house",
    description="a format from another package",
    extensions=(".house.json",),
    writer=lambda doc: formats.Written(model.dump(doc), {}),
    output_version="1",
    coverage={name: formats.Support("full") for name in CONSTRUCTS},
)


def point(name: str) -> EntryPoint:
    return EntryPoint(name=name, value=f"test_plugins:{name}", group=formats.PLUGIN_GROUP)


def test_a_plugin_format_is_found_by_name_and_extension(monkeypatch):
    install(monkeypatch, point("PLUGIN"))
    assert formats.get("house") is PLUGIN
    assert formats.for_path("rules.house.json") is PLUGIN
    doc = {"profile_version": "0.1", "primary_source": {"same_as": "urn:x"}, "statements": []}
    assert convert(doc, "house").report.target_format == "house"


def test_a_plugin_cannot_replace_a_built_in_format(monkeypatch):
    install(monkeypatch, point("CLASH"))
    with pytest.raises(ValueError, match="reuses the format name 'l4'"):
        formats.get("house")


def test_a_plugin_must_name_a_format(monkeypatch):
    install(monkeypatch, point("NOT_A_FORMAT"))
    with pytest.raises(TypeError, match="not a panformal Format"):
        formats.get("house")


CLASH = l4.FORMAT
NOT_A_FORMAT = object()
